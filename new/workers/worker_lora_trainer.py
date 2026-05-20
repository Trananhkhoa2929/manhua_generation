"""
RunPod Worker — LoRA Trainer for Character Consistency

Trains character-specific LoRA adapters using reference images.
Uses kohya_ss / ai-toolkit under the hood.

Intended to run on RTX 4090 (24GB VRAM).
Training time: ~20-40 min per character (1500 steps, 10-20 images).
"""

import base64
import io
import json
import logging
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

logger = logging.getLogger(__name__)


def handler(event):
    """
    RunPod serverless handler for LoRA training.

    Expected input:
    {
        "task": "train_lora",
        "char_id": "char_01",
        "char_name": "Minh",
        "trigger_word": "char_minh",
        "reference_images_b64": ["base64...", ...],
        "output_path": "/runpod-volume/loras/characters/proj_xxx/char_minh.safetensors",
        "config": {
            "base_model": "stabilityai/stable-diffusion-xl-base-1.0",
            "resolution": 1024,
            "num_train_steps": 1500,
            "learning_rate": 1e-4,
            "lora_rank": 16,
            ...
        }
    }
    """
    input_data = event.get("input", {})
    task = input_data.get("task", "train_lora")

    if task == "train_lora":
        return _handle_train_lora(input_data)
    elif task == "check_lora":
        return _handle_check_lora(input_data)
    else:
        return {"error": f"Unknown task: {task}"}


def _handle_train_lora(input_data: dict) -> dict:
    """Train a character LoRA from reference images."""
    char_id = input_data.get("char_id", "unknown")
    char_name = input_data.get("char_name", "Character")
    trigger_word = input_data.get("trigger_word", f"char_{char_id}")
    images_b64 = input_data.get("reference_images_b64", [])
    output_path = input_data.get("output_path", f"/runpod-volume/loras/characters/{trigger_word}.safetensors")
    config = input_data.get("config", {})

    if not images_b64:
        return {"error": "No reference images provided"}

    # Create temporary training directory
    work_dir = tempfile.mkdtemp(prefix=f"lora_{char_id}_")
    image_dir = os.path.join(work_dir, "images", f"1_{trigger_word}")
    os.makedirs(image_dir, exist_ok=True)

    try:
        # 1. Save reference images to disk
        logger.info(f"Saving {len(images_b64)} reference images for {char_name}...")
        for i, img_b64 in enumerate(images_b64):
            img_bytes = base64.b64decode(img_b64)
            img_path = os.path.join(image_dir, f"{trigger_word}_{i:03d}.png")
            with open(img_path, "wb") as f:
                f.write(img_bytes)

            # Create caption file (trigger word + character description)
            caption_path = os.path.join(image_dir, f"{trigger_word}_{i:03d}.txt")
            with open(caption_path, "w") as f:
                f.write(trigger_word)

        # 2. Generate training config (TOML for kohya_ss)
        train_config = _build_train_config(
            work_dir=work_dir,
            image_dir=os.path.join(work_dir, "images"),
            output_path=output_path,
            trigger_word=trigger_word,
            config=config,
        )

        config_path = os.path.join(work_dir, "train_config.toml")
        with open(config_path, "w") as f:
            _write_toml(f, train_config)

        # 3. Run training
        logger.info(f"Starting LoRA training for {char_name} (trigger: {trigger_word})...")

        # Ensure output directory exists
        os.makedirs(os.path.dirname(output_path), exist_ok=True)

        # Run kohya_ss sdxl_train_network.py
        train_script = _find_train_script()
        cmd = [
            "python", train_script,
            "--config_file", config_path,
        ]

        logger.info(f"Running: {' '.join(cmd)}")
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=3600,  # 1 hour max
        )

        if result.returncode != 0:
            logger.error(f"Training failed: {result.stderr[-1000:]}")
            return {
                "error": f"Training failed with exit code {result.returncode}",
                "stderr": result.stderr[-500:],
            }

        # 4. Verify output exists
        if not os.path.exists(output_path):
            # Check for output in work_dir
            possible = list(Path(work_dir).rglob("*.safetensors"))
            if possible:
                shutil.copy2(str(possible[-1]), output_path)
                logger.info(f"Copied trained LoRA to {output_path}")
            else:
                return {"error": "Training completed but no .safetensors file found"}

        file_size = os.path.getsize(output_path)
        logger.info(f"LoRA training complete! Output: {output_path} ({file_size} bytes)")

        return {
            "status": "completed",
            "lora_path": output_path,
            "trigger_word": trigger_word,
            "file_size_bytes": file_size,
            "char_id": char_id,
        }

    except subprocess.TimeoutExpired:
        return {"error": "Training timed out (> 1 hour)"}
    except Exception as e:
        logger.exception(f"Training error for {char_name}")
        return {"error": str(e)}
    finally:
        # Cleanup temp dir (but keep output)
        try:
            shutil.rmtree(work_dir, ignore_errors=True)
        except Exception:
            pass


def _handle_check_lora(input_data: dict) -> dict:
    """Check if a LoRA file exists on the volume."""
    lora_path = input_data.get("lora_path", "")
    if os.path.exists(lora_path):
        return {
            "exists": True,
            "path": lora_path,
            "size_bytes": os.path.getsize(lora_path),
        }
    return {"exists": False, "path": lora_path}


def _find_train_script() -> str:
    """Find the kohya_ss training script."""
    possible_paths = [
        "/workspace/kohya_ss/sdxl_train_network.py",
        "/workspace/sd-scripts/sdxl_train_network.py",
        "/opt/kohya_ss/sdxl_train_network.py",
        # ai-toolkit alternative
        "/workspace/ai-toolkit/run.py",
    ]
    for p in possible_paths:
        if os.path.exists(p):
            return p

    # Fallback: try to find it
    import shutil as sh
    kohya = sh.which("sdxl_train_network.py")
    if kohya:
        return kohya

    raise FileNotFoundError(
        f"Could not find training script. Looked in: {possible_paths}"
    )


def _build_train_config(
    work_dir: str,
    image_dir: str,
    output_path: str,
    trigger_word: str,
    config: dict,
) -> dict:
    """Build kohya_ss training configuration."""
    base_model = config.get("base_model", "stabilityai/stable-diffusion-xl-base-1.0")

    # Check for local model path
    local_model = "/runpod-volume/models/stable-diffusion-xl-base-1.0"
    if os.path.exists(local_model):
        base_model = local_model

    return {
        "pretrained_model_name_or_path": base_model,
        "train_data_dir": image_dir,
        "output_dir": os.path.dirname(output_path),
        "output_name": os.path.basename(output_path).replace(".safetensors", ""),
        "save_model_as": "safetensors",
        "resolution": config.get("resolution", 1024),
        "train_batch_size": config.get("train_batch_size", 1),
        "max_train_steps": config.get("num_train_steps", 1500),
        "learning_rate": config.get("learning_rate", 1e-4),
        "network_module": "networks.lora",
        "network_dim": config.get("lora_rank", 16),
        "network_alpha": config.get("lora_alpha", 16),
        "seed": config.get("seed", 42),
        "mixed_precision": config.get("mixed_precision", "bf16"),
        "save_every_n_steps": config.get("save_every_n_steps", 500),
        "caption_extension": config.get("caption_extension", ".txt"),
        "optimizer_type": config.get("optimizer", "AdamW8bit"),
        "lr_scheduler": config.get("lr_scheduler", "cosine"),
        "cache_latents": True,
        "cache_latents_to_disk": True,
        "no_half_vae": True,
        "xformers": True,
        "bucket_no_upscale": True,
        "min_bucket_reso": 256,
        "max_bucket_reso": 2048,
    }


def _write_toml(f, data: dict, section: str = ""):
    """Write a flat dict as TOML format."""
    for key, value in data.items():
        if isinstance(value, bool):
            f.write(f"{key} = {'true' if value else 'false'}\n")
        elif isinstance(value, (int, float)):
            f.write(f"{key} = {value}\n")
        elif isinstance(value, str):
            f.write(f'{key} = "{value}"\n')


if __name__ == "__main__":
    import runpod
    runpod.serverless.start({"handler": handler})
