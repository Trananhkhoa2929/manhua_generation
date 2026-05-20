"""
Character Bible Service — Manages character consistency across manga panels.

Handles three tiers of character consistency:
1. Style LoRA (global art style lock)
2. Character LoRA (per-character face/feature lock)
3. IP-Adapter FaceID (reference-image based, no training needed)
"""

import base64
import io
import json
import logging
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from .gpu_dispatch import dispatch_gpu_job, GPUDispatchError
from .manga_store import get_project, get_characters
from ..settings import settings
from ..database import KVStore
from ..schemas_manga import (
    CharacterProfile,
    CharacterCreateRequest,
    StylePreset,
    MangaStyle,
    LoRAStatus,
)

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────
# Style Presets (Pre-built LoRAs)
# ─────────────────────────────────────────────

# These are pre-trained style LoRAs that ship with the system.
# In production, these would be actual .safetensors files on the RunPod volume.
STYLE_PRESETS: dict[str, StylePreset] = {
    "manhua_vivid": StylePreset(
        id="style_manhua_vivid",
        name="Manhua Vivid",
        style=MangaStyle.MANHUA,
        lora_path="/runpod-volume/loras/styles/manhua_vivid.safetensors",
        trigger_word="manhua_vivid_style",
        description="Vibrant colors, sharp ink outlines, detailed shading. Chinese manhua art style.",
    ),
    "manga_classic": StylePreset(
        id="style_manga_classic",
        name="Manga Classic B&W",
        style=MangaStyle.MANGA,
        lora_path="/runpod-volume/loras/styles/manga_classic_bw.safetensors",
        trigger_word="manga_bw_style",
        description="Classic black & white manga with screentone shading and high contrast.",
    ),
    "webtoon_soft": StylePreset(
        id="style_webtoon_soft",
        name="Webtoon Soft Color",
        style=MangaStyle.WEBTOON,
        lora_path="/runpod-volume/loras/styles/webtoon_soft.safetensors",
        trigger_word="webtoon_color_style",
        description="Full color with soft cel-shading, clean lineart. Korean webtoon style.",
    ),
}


# ─────────────────────────────────────────────
# LoRA Training Configuration
# ─────────────────────────────────────────────

# Default training config for character LoRAs
DEFAULT_LORA_TRAIN_CONFIG = {
    "base_model": "stabilityai/stable-diffusion-xl-base-1.0",
    "resolution": 1024,
    "train_batch_size": 1,
    "num_train_steps": 1500,
    "learning_rate": 1e-4,
    "lora_rank": 16,
    "lora_alpha": 16,
    "seed": 42,
    "mixed_precision": "bf16",
    "save_every_n_steps": 500,
    "caption_extension": ".txt",
    "optimizer": "adamw8bit",
    "lr_scheduler": "cosine",
    "output_dir": "/runpod-volume/loras/characters",
}


# ─────────────────────────────────────────────
# Reference Image Management
# ─────────────────────────────────────────────

# Persistent store for reference images (stored as list of base64 strings)
_reference_images = KVStore("reference_images")
# In-memory training job tracker (replaced with KVStore)
_training_jobs = KVStore("training_jobs")


def save_reference_images(char_id: str, images_b64: list[str]) -> int:
    """Save reference images for a character. Returns count saved."""
    images = []
    for img_b64 in images_b64:
        try:
            img_bytes = base64.b64decode(img_b64)
            # Validate it's a real image
            from PIL import Image
            img = Image.open(io.BytesIO(img_bytes))
            img.verify()
            images.append(img_bytes)
        except Exception as e:
            logger.warning(f"Skipping invalid reference image for {char_id}: {e}")
            continue

    # Store as base64 strings for JSON serialization
    _reference_images[char_id] = [base64.b64encode(img).decode() for img in images]
    logger.info(f"Saved {len(images)} reference images for character {char_id}")
    return len(images)


def get_reference_images(char_id: str) -> list[bytes]:
    """Get stored reference images for a character."""
    b64_list = _reference_images.get(char_id) or []
    return [base64.b64decode(b64) for b64 in b64_list]


def get_reference_image_b64(char_id: str, index: int = 0) -> Optional[str]:
    """Get a single reference image as base64 for IP-Adapter use."""
    images = _reference_images.get(char_id) or []
    if not images or index >= len(images):
        return None
    return images[index]


# ─────────────────────────────────────────────
# Style Preset Management
# ─────────────────────────────────────────────

def list_style_presets(style_filter: Optional[MangaStyle] = None) -> list[StylePreset]:
    """List available style presets, optionally filtered by style."""
    presets = list(STYLE_PRESETS.values())
    if style_filter:
        presets = [p for p in presets if p.style == style_filter]
    return presets


def get_style_preset(preset_id: str) -> Optional[StylePreset]:
    """Get a style preset by ID."""
    return STYLE_PRESETS.get(preset_id)


def get_style_for_manga(style: MangaStyle) -> Optional[StylePreset]:
    """Get the default style preset for a manga style."""
    style_map = {
        MangaStyle.MANHUA: "manhua_vivid",
        MangaStyle.MANGA: "manga_classic",
        MangaStyle.WEBTOON: "webtoon_soft",
    }
    return STYLE_PRESETS.get(style_map.get(style, ""))


# ─────────────────────────────────────────────
# LoRA Training Job Management
# ─────────────────────────────────────────────

# (Moved up)
# _training_jobs = KVStore("training_jobs")


async def start_lora_training(
    char_id: str,
    project_id: str,
    char_name: str,
    trigger_word: str,
    train_config: Optional[dict] = None,
) -> dict:
    """
    Start a LoRA training job for a character.

    This dispatches training to a RunPod GPU worker that runs
    kohya_ss / ai-toolkit for LoRA training.

    Returns job info dict.
    """
    config = {**DEFAULT_LORA_TRAIN_CONFIG}
    if train_config:
        config.update(train_config)

    job_id = f"train_{uuid.uuid4().hex[:8]}"

    # Prepare training dataset from reference images
    ref_images = get_reference_images(char_id)
    if not ref_images:
        raise ValueError(f"No reference images found for character {char_id}. Upload images first.")

    # Encode reference images for transfer to worker
    images_b64 = [base64.b64encode(img).decode() for img in ref_images]

    # Output path for the trained LoRA
    lora_filename = f"{trigger_word}.safetensors"
    lora_output_path = f"{config['output_dir']}/{project_id}/{lora_filename}"

    payload = {
        "task": "train_lora",
        "model": "lora-trainer",
        "job_id": job_id,
        "char_id": char_id,
        "char_name": char_name,
        "trigger_word": trigger_word,
        "reference_images_b64": images_b64,
        "output_path": lora_output_path,
        "config": config,
    }

    job_info = {
        "job_id": job_id,
        "char_id": char_id,
        "project_id": project_id,
        "trigger_word": trigger_word,
        "lora_output_path": lora_output_path,
        "status": "queued",
        "progress": 0,
        "started_at": datetime.now(timezone.utc).isoformat(),
        "completed_at": None,
        "error": None,
    }
    _training_jobs[job_id] = job_info

    logger.info(
        f"Starting LoRA training: job={job_id}, char={char_name}, "
        f"images={len(ref_images)}, steps={config['num_train_steps']}"
    )

    # Dispatch to RunPod (async — training takes 20-40 min)
    try:
        # For now, if mock mode or no lora-trainer endpoint, simulate
        if settings.runpod_mock_mode or not _has_lora_trainer_endpoint():
            logger.info(f"[MOCK] LoRA training simulated for {char_name}")
            job_info["status"] = "completed"
            job_info["progress"] = 100
            job_info["lora_output_path"] = f"/mock/loras/{trigger_word}.safetensors"
            job_info["completed_at"] = datetime.now(timezone.utc).isoformat()
        else:
            result = await dispatch_gpu_job(payload, endpoint_override=settings.lora_trainer_endpoint_id)
            job_info["status"] = "completed"
            job_info["progress"] = 100
            job_info["completed_at"] = datetime.now(timezone.utc).isoformat()
            if "lora_path" in result:
                job_info["lora_output_path"] = result["lora_path"]
    except Exception as e:
        logger.error(f"LoRA training dispatch failed: {e}")
        job_info["status"] = "failed"
        job_info["error"] = str(e)
        job_info["completed_at"] = datetime.now(timezone.utc).isoformat()

    _training_jobs[job_id] = job_info
    return job_info


def get_training_job(job_id: str) -> Optional[dict]:
    """Get training job status."""
    return _training_jobs.get(job_id)


def list_training_jobs(project_id: Optional[str] = None) -> list[dict]:
    """List all training jobs, optionally filtered by project."""
    jobs = list(_training_jobs.values())
    if project_id:
        jobs = [j for j in jobs if j.get("project_id") == project_id]
    return jobs


def _has_lora_trainer_endpoint() -> bool:
    """Check if a LoRA trainer endpoint is configured."""
    return bool(getattr(settings, "lora_trainer_endpoint_id", ""))


# ─────────────────────────────────────────────
# Character Consistency Builder
# ─────────────────────────────────────────────

def build_character_prompt_injection(
    char_id: str,
    project_id: str,
    base_prompt: str,
) -> dict:
    """
    Build prompt injection data for a character to ensure consistency.

    Returns dict with:
    - prompt: modified prompt with trigger words
    - lora_config: LoRA adapter names and weights
    - ip_adapter_image_b64: reference image for IP-Adapter (if available)
    - style_trigger: style LoRA trigger word
    """
    project = get_project(project_id)
    if not project:
        return {"prompt": base_prompt, "lora_config": {}, "ip_adapter_image_b64": None}

    # Find the character
    char_profile = None
    for c in project.characters:
        if c.id == char_id:
            char_profile = c
            break

    result = {
        "prompt": base_prompt,
        "lora_config": {},
        "ip_adapter_image_b64": None,
        "style_trigger": None,
    }

    # 1. Style LoRA
    style_preset = get_style_for_manga(project.style)
    if style_preset:
        result["style_trigger"] = style_preset.trigger_word
        result["lora_config"][style_preset.trigger_word] = 0.8

        # Inject style trigger into prompt
        if style_preset.trigger_word not in base_prompt:
            result["prompt"] = f"{style_preset.trigger_word}, {base_prompt}"

    # 2. Character LoRA
    if char_profile and char_profile.lora_status == LoRAStatus.READY and char_profile.trigger_word:
        result["lora_config"][char_profile.trigger_word] = 0.9

        # Inject character trigger into prompt
        if char_profile.trigger_word not in result["prompt"]:
            result["prompt"] = f"{char_profile.trigger_word}, {result['prompt']}"

    # 3. IP-Adapter reference image
    ref_b64 = get_reference_image_b64(char_id)
    if ref_b64:
        result["ip_adapter_image_b64"] = ref_b64

    return result


def build_panel_generation_config(
    panel_prompt: str,
    characters_in_frame: list[dict],
    project_id: str,
    style: MangaStyle,
) -> dict:
    """
    Build complete generation config for a single panel.

    Merges style LoRA, character LoRAs, and IP-Adapter references
    for all characters in the frame.

    Returns dict ready to send to the generation worker.
    """
    combined_lora_config = {}
    ip_adapter_images = []
    prompt_parts = [panel_prompt]

    # Style LoRA
    style_preset = get_style_for_manga(style)
    if style_preset:
        combined_lora_config[style_preset.trigger_word] = 0.8
        if style_preset.trigger_word not in panel_prompt:
            prompt_parts.insert(0, style_preset.trigger_word)

    # Per-character LoRAs and IP-Adapter images
    project = get_project(project_id)
    if project:
        for cif in characters_in_frame:
            char_id = cif.get("id", "")
            for char in project.characters:
                if char.id == char_id:
                    # Add character LoRA
                    if char.lora_status == LoRAStatus.READY and char.trigger_word:
                        combined_lora_config[char.trigger_word] = 0.85
                        if char.trigger_word not in panel_prompt:
                            prompt_parts.insert(1, char.trigger_word)

                    # Add IP-Adapter reference
                    ref_b64 = get_reference_image_b64(char_id)
                    if ref_b64:
                        ip_adapter_images.append({
                            "char_id": char_id,
                            "image_b64": ref_b64,
                            "position": cif.get("position", "center"),
                        })
                    break

    return {
        "prompt": ", ".join(prompt_parts),
        "lora_config": combined_lora_config,
        "ip_adapter_images": ip_adapter_images,
        "style_preset_id": style_preset.id if style_preset else None,
    }
