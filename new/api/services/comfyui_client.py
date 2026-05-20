"""
ComfyUI Client — Mock + Real worker dispatch.

In mock mode: generates placeholder panel images on disk using Pillow.
In real mode: dispatches workflows to a ComfyUI RunPod worker via HTTP.

The key contract: `download_outputs()` always returns a list of URL paths
pointing to servable files under `/outputs/panels/`.
"""

import asyncio
import logging
import math
import os
import uuid
import random
from pathlib import Path
from typing import Optional

from PIL import Image, ImageDraw, ImageFont

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────
# Output directory
# ─────────────────────────────────────────────
PANELS_DIR = Path(__file__).resolve().parent.parent / "outputs" / "panels"
PANELS_DIR.mkdir(parents=True, exist_ok=True)

# Mock storage for prompt status
_mock_prompts: dict[str, dict] = {}


# ─────────────────────────────────────────────
# Font helper (shared with compositor)
# ─────────────────────────────────────────────
_font_cache: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}


def _get_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    key = ("bold" if bold else "regular", size)
    if key in _font_cache:
        return _font_cache[key]
    candidates = [
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/arial.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            try:
                font = ImageFont.truetype(path, size)
                _font_cache[key] = font
                return font
            except Exception:
                continue
    font = ImageFont.load_default()
    _font_cache[key] = font
    return font


# ─────────────────────────────────────────────
# Mock panel image generator
# ─────────────────────────────────────────────
def _generate_mock_panel(workflow: dict, prompt_id: str) -> str:
    """Generate a placeholder panel image and save to disk. Returns servable URL."""
    width = workflow.get("width", 512)
    height = workflow.get("height", 768)
    prompt = workflow.get("prompt", "")
    seed = workflow.get("seed", 0)

    # Deterministic color from seed
    r = 50 + (seed * 37) % 130
    g = 50 + (seed * 73) % 130
    b = 50 + (seed * 113) % 130
    bg = (r, g, b)

    img = Image.new("RGB", (width, height), bg)
    draw = ImageDraw.Draw(img)

    # Diagonal lines
    for i in range(-max(width, height), max(width, height), 48):
        draw.line([(i, 0), (i + height, height)],
                  fill=(r + 20, g + 20, b + 20), width=1)

    # Gradient overlay at bottom
    for y in range(height - 80, height):
        alpha = int(200 * (y - (height - 80)) / 80)
        draw.line([(0, y), (width, y)], fill=(0, 0, 0))

    # Prompt text at bottom
    font_sm = _get_font(13)
    short = prompt[:90] + "..." if len(prompt) > 90 else prompt
    draw.text((8, height - 22), short, fill=(200, 200, 200), font=font_sm)

    # Seed badge top-right
    font_badge = _get_font(11)
    seed_text = f"seed: {seed}"
    bbox = font_badge.getbbox(seed_text)
    sw = bbox[2] - bbox[0]
    draw.rectangle([(width - sw - 16, 4), (width - 4, 22)], fill=(0, 0, 0, 160))
    draw.text((width - sw - 12, 6), seed_text, fill=(180, 180, 180), font=font_badge)

    # Center label
    font_lg = _get_font(24, bold=True)
    label = f"MOCK {width}×{height}"
    lbox = font_lg.getbbox(label)
    lw, lh = lbox[2] - lbox[0], lbox[3] - lbox[1]
    cx, cy = width // 2 - lw // 2, height // 2 - lh // 2
    draw.rectangle([(cx - 10, cy - 6), (cx + lw + 10, cy + lh + 6)], fill=(0, 0, 0))
    draw.text((cx, cy), label, fill=(255, 255, 255), font=font_lg)

    # Save
    filename = f"{prompt_id}.png"
    filepath = PANELS_DIR / filename
    img.save(str(filepath))
    logger.info(f"Mock panel saved: {filepath}")

    return f"/outputs/panels/{filename}"


# ─────────────────────────────────────────────
# Public API
# ─────────────────────────────────────────────

import httpx
import base64
from ..settings import settings

async def queue_workflow(workflow: dict) -> dict:
    """Queue a workflow for execution."""
    if settings.runpod_mock_mode:
        prompt_id = f"prompt_{uuid.uuid4().hex[:8]}"
        logger.info(f"[MOCK] Queuing workflow {prompt_id}")

        _mock_prompts[prompt_id] = {
            "status": "rendering",
            "workflow": workflow,
            "progress": 0.0,
        }
        asyncio.create_task(_simulate_render(prompt_id))
        return {"prompt_id": prompt_id}

    # Real mode
    endpoint_id = settings.get_endpoint_id("comfyui")
    if not endpoint_id:
        logger.warning(f"No ComfyUI endpoint configured. Falling back to mock mode for prompt.")
        # Re-use mock logic
        prompt_id = f"prompt_{uuid.uuid4().hex[:8]}"
        _mock_prompts[prompt_id] = {
            "status": "rendering",
            "workflow": workflow,
            "progress": 0.0,
        }
        asyncio.create_task(_simulate_render(prompt_id))
        return {"prompt_id": prompt_id}

    url = f"{settings.runpod_base_url}/{endpoint_id}/run"
    headers = {
        "Authorization": f"Bearer {settings.runpod_api_key}",
        "Content-Type": "application/json"
    }
    
    logger.info(f"Dispatching ComfyUI workflow to RunPod: {endpoint_id}")
    async with httpx.AsyncClient() as client:
        resp = await client.post(url, headers=headers, json={"input": {"workflow": workflow}})
        resp.raise_for_status()
        data = resp.json()
        return {"prompt_id": data["id"]}


async def _simulate_render(prompt_id: str):
    """Simulate the rendering process — generates a real image on disk."""
    await asyncio.sleep(random.uniform(0.3, 0.8))  # simulate GPU time

    prompt_data = _mock_prompts.get(prompt_id)
    if not prompt_data:
        return

    workflow = prompt_data["workflow"]

    try:
        output_url = _generate_mock_panel(workflow, prompt_id)
        prompt_data["output_url"] = output_url
        prompt_data["status"] = "done"
        prompt_data["progress"] = 1.0
        logger.info(f"[MOCK] Render completed for {prompt_id}")
    except Exception as e:
        prompt_data["status"] = "failed"
        prompt_data["error"] = str(e)
        logger.error(f"[MOCK] Render failed for {prompt_id}: {e}")


async def get_status(prompt_id: str) -> dict:
    """Get the status of a prompt."""
    if prompt_id in _mock_prompts:
        prompt = _mock_prompts.get(prompt_id)
        return {
            "status": prompt["status"],
            "progress": prompt["progress"],
        }
        
    # Real mode
    endpoint_id = settings.get_endpoint_id("comfyui")
    url = f"{settings.runpod_base_url}/{endpoint_id}/status/{prompt_id}"
    headers = {"Authorization": f"Bearer {settings.runpod_api_key}"}
    
    async with httpx.AsyncClient() as client:
        resp = await client.get(url, headers=headers)
        resp.raise_for_status()
        data = resp.json()
        
        status = str(data.get("status", "")).upper()
        if status in {"IN_QUEUE", "IN_PROGRESS"}:
            return {"status": "rendering", "progress": 0.5}
        elif status in {"COMPLETED", "SUCCESS"}:
            return {"status": "done", "progress": 1.0}
        else:
            return {"status": "failed", "error": data.get("error", "Unknown error")}


async def download_outputs(prompt_id: str) -> list[str]:
    """Return the output image URLs for a completed prompt."""
    if prompt_id in _mock_prompts:
        prompt = _mock_prompts.get(prompt_id)
        if not prompt or prompt["status"] != "done":
            return []
        output_url = prompt.get("output_url")
        return [output_url] if output_url else []
        
    # Real mode
    endpoint_id = settings.get_endpoint_id("comfyui")
    url = f"{settings.runpod_base_url}/{endpoint_id}/status/{prompt_id}"
    headers = {"Authorization": f"Bearer {settings.runpod_api_key}"}
    
    async with httpx.AsyncClient() as client:
        resp = await client.get(url, headers=headers)
        resp.raise_for_status()
        data = resp.json()
        
        if str(data.get("status", "")).upper() not in {"COMPLETED", "SUCCESS"}:
            return []
            
        output = data.get("output", {})
        # Depending on ComfyUI worker, outputs might be under output['images'] or output['message']
        images_b64 = output.get("images", [])
        if not images_b64 and isinstance(output.get("message"), list):
             images_b64 = output["message"]
             
        urls = []
        for idx, img_b64 in enumerate(images_b64):
            try:
                # Some workers return dicts instead of raw base64 string
                if isinstance(img_b64, dict):
                    img_b64 = img_b64.get("image", "")
                
                # Check for data URI prefix
                if img_b64.startswith("data:image"):
                    img_b64 = img_b64.split(",")[1]
                    
                img_data = base64.b64decode(img_b64)
                filename = f"{prompt_id}_{idx}.png"
                filepath = PANELS_DIR / filename
                with open(filepath, "wb") as f:
                    f.write(img_data)
                urls.append(f"/outputs/panels/{filename}")
            except Exception as e:
                logger.error(f"Failed to decode and save output image for {prompt_id}: {e}")
                
        return urls
