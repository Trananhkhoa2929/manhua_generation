"""
GPU Dispatch — Sends inference jobs to RunPod using pure Python (diffusers).
NO ComfyUI. Workers receive raw parameters and return image bytes.
"""

import httpx
import asyncio
import uuid
import base64
import logging
import time
from typing import Optional

from ..settings import settings

logger = logging.getLogger(__name__)


class GPUDispatchError(Exception):
    pass


def _headers() -> dict[str, str]:
    return {
        "Authorization": f"Bearer {settings.runpod_api_key}",
        "Content-Type": "application/json",
    }


async def dispatch_gpu_job(payload: dict, endpoint_override: str | None = None) -> dict:
    """
    Submit a job to RunPod and wait for completion.
    Returns the output dict with image_b64 or enhanced prompts.
    """
    if settings.runpod_mock_mode:
        return await _mock_gpu_job(payload)

    # Auto-resolve endpoint: explicit override > per-model > default
    model_name = payload.get("model", "")
    endpoint_id = endpoint_override or settings.get_endpoint_id(model_name)
    run_url = f"{settings.runpod_base_url}/{endpoint_id}/run"

    timeout = httpx.Timeout(settings.runpod_timeout)
    async with httpx.AsyncClient(timeout=timeout) as client:
        resp = await client.post(run_url, headers=_headers(), json={"input": payload})
        resp.raise_for_status()
        data = resp.json()

    job_id = data.get("id")
    if not job_id:
        raise GPUDispatchError("RunPod did not return job_id")

    # Poll for completion
    return await _poll_job(job_id, endpoint_id)


async def _poll_job(job_id: str, endpoint_id: str) -> dict:
    status_url = f"{settings.runpod_base_url}/{endpoint_id}/status/{job_id}"
    timeout = httpx.Timeout(settings.runpod_timeout)
    elapsed = 0.0

    while elapsed < settings.runpod_max_wait:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.get(status_url, headers=_headers())
            resp.raise_for_status()
            data = resp.json()

        status = str(data.get("status", "")).upper()

        if status in {"COMPLETED", "SUCCESS"}:
            output = data.get("output", {})
            return output

        if status == "FAILED":
            error = data.get("error") or data.get("message") or "GPU job failed"
            raise GPUDispatchError(str(error))

        await asyncio.sleep(settings.runpod_poll_interval)
        elapsed += settings.runpod_poll_interval

    raise GPUDispatchError(f"GPU job timed out after {settings.runpod_max_wait}s")


async def _mock_gpu_job(payload: dict) -> dict:
    """
    Mock GPU execution for dev/testing.
    Returns a placeholder gradient image as base64.
    """
    task = payload.get("task", "generate")
    logger.info(f"[MOCK GPU] task={task}, prompt={payload.get('prompt', '')[:80]}...")

    # Simulate GPU processing time
    await asyncio.sleep(1.5)

    if task == "enhance":
        # Mock prompt enhancement
        original = payload.get("prompt", "a beautiful photo")
        return {
            "enhanced_prompts": {
                "generate": f"{original}, cinematic lighting, subject clarity, realistic materials, RAW photo, 85mm lens, f/1.4",
                "refine": f"{original}, realistic skin texture, pore detail, fabric texture, natural light falloff, 4K resolution detail",
            }
        }

    # Generate a gradient test image for visual steps
    image_b64 = _generate_mock_image(task, payload.get("prompt", ""))
    return {"image_b64": image_b64}


def _generate_mock_image(task: str, prompt: str) -> str:
    """Create a mock gradient image with task label."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        # Fallback: return a tiny 1x1 PNG
        import struct, zlib
        pixel = b'\x00\xff\x00\x00'  # green
        raw = b'\x00' + pixel
        png_data = b'\x89PNG\r\n\x1a\n'
        ihdr = struct.pack('>IIBBBBB', 1, 1, 8, 2, 0, 0, 0)
        png_data += _png_chunk(b'IHDR', ihdr)
        png_data += _png_chunk(b'IDAT', zlib.compress(raw))
        png_data += _png_chunk(b'IEND', b'')
        return base64.b64encode(png_data).decode()

    # Generate a beautiful gradient image
    width, height = 1024, 1024
    img = Image.new('RGB', (width, height))
    draw = ImageDraw.Draw(img)

    # Color schemes per task
    colors = {
        "generate": ((30, 30, 80), (100, 50, 180)),   # Deep blue to purple
        "edit": ((80, 20, 40), (200, 80, 60)),          # Dark red to warm
        "refine": ((20, 60, 40), (40, 180, 120)),       # Dark green to emerald
    }
    c1, c2 = colors.get(task, ((40, 40, 60), (120, 80, 200)))

    for y in range(height):
        t = y / height
        r = int(c1[0] + (c2[0] - c1[0]) * t)
        g = int(c1[1] + (c2[1] - c1[1]) * t)
        b = int(c1[2] + (c2[2] - c1[2]) * t)
        draw.line([(0, y), (width, y)], fill=(r, g, b))

    # Add text overlay
    label = f"[MOCK] Step: {task.upper()}"
    try:
        font = ImageFont.truetype("arial.ttf", 36)
    except OSError:
        font = ImageFont.load_default()

    bbox = draw.textbbox((0, 0), label, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    draw.text(((width - tw) // 2, (height - th) // 2), label, fill=(255, 255, 255, 200), font=font)

    # Prompt text (smaller)
    prompt_short = prompt[:100] + ("..." if len(prompt) > 100 else "")
    try:
        small_font = ImageFont.truetype("arial.ttf", 20)
    except OSError:
        small_font = ImageFont.load_default()
    draw.text((40, height - 80), prompt_short, fill=(200, 200, 200), font=small_font)

    import io
    buf = io.BytesIO()
    img.save(buf, format='PNG')
    return base64.b64encode(buf.getvalue()).decode()


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    import struct, zlib
    chunk = chunk_type + data
    return struct.pack('>I', len(data)) + chunk + struct.pack('>I', zlib.crc32(chunk) & 0xFFFFFFFF)
