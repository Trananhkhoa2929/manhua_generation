"""
RunPod Worker — Z-Image (Refinement)
Final step: Takes base image from Turbo, applies high-quality refinement 
using the Z-Image base model for texture, skin detail, and lighting.
"""

import base64
import io
import logging
import os

import torch

logger = logging.getLogger(__name__)

_pipe = None

def load_model():
    global _pipe
    if _pipe is not None:
        return _pipe

    from diffusers import ZImageImg2ImgPipeline

    possible_paths = [
        os.environ.get("ZIMAGE_REFINE_MODEL_PATH", ""),
        os.environ.get("ZIMAGE_MODEL_PATH", ""),
        "/runpod-volume/models/Z-Image",
        "/workspace/models/Z-Image",
        "/workspace/runpod-volume/models/Z-Image",
        "./runpod-volume/models/Z-Image",
    ]

    model_path = None
    for path in possible_paths:
        if path and os.path.isdir(path):
            model_path = os.path.abspath(path)
            break

    if not model_path:
        raise RuntimeError(f"Could not find Z-Image base model directory in any of: {possible_paths}")

    logger.info("Loading Z-Image-Refine (Base) from %s", model_path)
    _pipe = ZImageImg2ImgPipeline.from_pretrained(
        model_path,
        torch_dtype=torch.bfloat16,
        low_cpu_mem_usage=False,
    )
    _pipe.enable_model_cpu_offload()

    try:
        _pipe.transformer.set_attention_backend("flash")
        logger.info("Flash Attention enabled for Z-Image-Refine")
    except Exception:
        logger.info("Using default attention backend")

    return _pipe


def handler(event):
    input_data = event.get("input", {})
    
    source_b64 = input_data.get("source_image_b64")
    if not source_b64:
        return {"error": "Refine step requires a source image from the previous step"}

    prompt = input_data.get("prompt", "")
    seed = input_data.get("seed", -1)
    # Refine usually needs more steps for quality (20-30)
    num_steps = input_data.get("num_steps", 20)
    # Higher guidance for non-turbo model
    guidance_scale = input_data.get("guidance_scale", 5.0)
    # Denoise strength: 0.3-0.4 for texture injection without changing content
    denoise_strength = input_data.get("denoise_strength", 0.35)

    pipe = load_model()

    from PIL import Image
    source = Image.open(io.BytesIO(base64.b64decode(source_b64))).convert("RGB")
    width = input_data.get("width", source.width)
    height = input_data.get("height", source.height)
    source = source.resize((width, height))

    generator = torch.Generator("cuda").manual_seed(seed) if seed >= 0 else None

    with torch.inference_mode():
        result = pipe(
            prompt=prompt,
            image=source,
            num_inference_steps=num_steps,
            guidance_scale=guidance_scale,
            strength=denoise_strength,
            generator=generator,
        )

    buf = io.BytesIO()
    result.images[0].save(buf, format="PNG", quality=98)
    return {"image_b64": base64.b64encode(buf.getvalue()).decode()}


if __name__ == "__main__":
    import runpod
    runpod.serverless.start({"handler": handler})
