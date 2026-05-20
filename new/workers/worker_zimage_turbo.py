"""
RunPod Worker — Unified Z-Image-Turbo
One Worker to rule them all: Txt2Img, Img2Img, and Inpaint.
Supports dynamic LoRA loading for uncensored artistic content.
"""

import base64
import io
import logging
import os
import glob
import torch
from PIL import Image, ImageDraw

logger = logging.getLogger(__name__)

# Global cache for pipelines
_pipes = {
    "txt2img": None,
    "inpaint": None
}

def load_pipelines():
    """Load both pipelines once and apply CPU offloading."""
    global _pipes
    if _pipes["txt2img"] is not None:
        return _pipes

    from diffusers import ZImagePipeline, ZImageInpaintPipeline

    model_path = os.environ.get("ZIMAGE_TURBO_MODEL_PATH", "/runpod-volume/models/Z-Image-Turbo")
    
    logger.info(f"Loading Z-Image-Turbo Pipelines from {model_path}...")
    
    # 1. Load Txt2Img
    _pipes["txt2img"] = ZImagePipeline.from_pretrained(
        model_path, torch_dtype=torch.bfloat16
    )
    _pipes["txt2img"].enable_model_cpu_offload()

    # 2. Load Inpaint
    _pipes["inpaint"] = ZImageInpaintPipeline.from_pretrained(
        model_path, torch_dtype=torch.bfloat16
    )
    _pipes["inpaint"].enable_model_cpu_offload()

    # Load available LoRAs into the pipelines
    _load_all_loras()

    return _pipes

def _load_all_loras():
    """Scan and load all LoRAs from the nsfw folder into both pipelines."""
    lora_dir = os.environ.get("LORA_DIR", "/runpod-volume/loras/nsfw")
    lora_files = glob.glob(os.path.join(lora_dir, "*.safetensors"))
    
    for lora_path in lora_files:
        adapter_name = os.path.basename(lora_path).replace(".safetensors", "")
        logger.info(f"Adding LoRA adapter: {adapter_name}")
        try:
            _pipes["txt2img"].load_lora_weights(lora_path, adapter_name=adapter_name)
            _pipes["inpaint"].load_lora_weights(lora_path, adapter_name=adapter_name)
        except Exception as e:
            logger.warning(f"Failed to load LoRA {adapter_name}: {e}")

def handler(event):
    input_data = event.get("input", {})
    pipes = load_pipelines()
    
    task = input_data.get("task", "generate")
    source_b64 = input_data.get("source_image_b64")
    lora_config = input_data.get("lora_config", {}) # e.g. {"pussy_lora": 0.8, "nipples": 0.5}
    
    # Resolve which pipeline to use
    use_inpaint = source_b64 is not None
    pipe = pipes["inpaint"] if use_inpaint else pipes["txt2img"]

    # 1. Setup LoRA weights dynamically
    _apply_lora_weights(pipe, lora_config)

    # 2. Prepare inputs
    prompt = input_data.get("prompt", "")
    width = input_data.get("width", 1024)
    height = input_data.get("height", 1024)
    seed = input_data.get("seed", -1)
    generator = torch.Generator("cuda").manual_seed(seed) if seed >= 0 else None

    # 3. Execution
    if use_inpaint:
        return _handle_inpaint(input_data, pipe, generator)
    else:
        return _handle_txt2img(input_data, pipe, generator)

def _apply_lora_weights(pipe, lora_config):
    """Set adapter weights based on user selection."""
    if not lora_config:
        pipe.set_adapters([]) # Disable all if none requested
        return

    adapters = list(lora_config.keys())
    weights = [float(v) for v in lora_config.values()]
    
    try:
        pipe.set_adapters(adapters, adapter_weights=weights)
        logger.info(f"Activated LoRAs: {adapters} with weights {weights}")
    except Exception as e:
        logger.warning(f"Could not apply all LoRAs (some might be missing): {e}")

def _handle_txt2img(input_data, pipe, generator):
    result = pipe(
        prompt=input_data.get("prompt", ""),
        width=input_data.get("width", 1024),
        height=input_data.get("height", 1024),
        num_inference_steps=input_data.get("num_steps", 9),
        guidance_scale=input_data.get("guidance_scale", 0.0),
        generator=generator
    )
    return _encode_result(result.images[0])

def _handle_inpaint(input_data, pipe, generator):
    source_b64 = input_data.get("source_image_b64")
    init_image = Image.open(io.BytesIO(base64.b64decode(source_b64))).convert("RGB")
    
    # Auto-masking logic based on UI ticks
    keep_face = input_data.get("keep_face", True)
    # If keep_face is True, we mask the body (White = change), and keep the face (Black = protect)
    
    w, h = init_image.size
    # Ensure dimensions are multiples of 16
    new_w = (w // 16) * 16
    new_h = (h // 16) * 16
    init_image = init_image.resize((new_w, new_h))

    # Create Mask
    mask = Image.new("L", (new_w, new_h), 0)
    draw = ImageDraw.Draw(mask)
    
    if keep_face:
        # Protect top 25% (Face area), Change bottom 75%
        draw.rectangle([0, int(new_h * 0.25), new_w, new_h], fill=255)
    else:
        # Change everything (standard Img2Img behavior)
        draw.rectangle([0, 0, new_w, new_h], fill=255)

    result = pipe(
        prompt=input_data.get("prompt", ""),
        image=init_image,
        mask_image=mask,
        strength=input_data.get("strength", 0.6),
        width=new_w,
        height=new_h,
        num_inference_steps=input_data.get("num_steps", 15),
        guidance_scale=0.0,
        generator=generator
    )
    return _encode_result(result.images[0])

def _encode_result(image):
    buf = io.BytesIO()
    image.save(buf, format="PNG", quality=98)
    return {"image_b64": base64.b64encode(buf.getvalue()).decode()}

if __name__ == "__main__":
    import runpod
    runpod.serverless.start({"handler": handler})
