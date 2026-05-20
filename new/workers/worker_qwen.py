"""
RunPod Worker — Qwen-Chat Prompt Enhancement
Uses Qwen2.5-Chat (or similar) to rewrite user prompts
into model-optimized descriptions for Z-Image Turbo and Z-Image refinement.
"""

import os
import json
import logging

logger = logging.getLogger(__name__)

_model = None
_tokenizer = None


def load_model():
    global _model, _tokenizer
    if _model is not None:
        return _model, _tokenizer

    from transformers import AutoModelForCausalLM, AutoTokenizer
    import torch

    # Các đường dẫn có thể xảy ra trên RunPod
    possible_paths = [
        os.environ.get("QWEN_MODEL_PATH", ""),
        "/runpod-volume/models/Qwen2.5-7B-Instruct",
        "/workspace/models/Qwen2.5-7B-Instruct",
        "/workspace/runpod-volume/models/Qwen2.5-7B-Instruct",
        "./runpod-volume/models/Qwen2.5-7B-Instruct"
    ]

    model_path = None
    for p in possible_paths:
        if p and os.path.isdir(p):
            model_path = os.path.abspath(p)
            break
    
    if not model_path:
        # DEBUG: Liệt kê mọi thứ để tìm model
        import subprocess
        try:
            root_ls = os.listdir("/")
            workspace_ls = os.listdir("/workspace") if os.path.exists("/workspace") else []
            debug_msg = f"Root dirs: {root_ls} | Workspace dirs: {workspace_ls}"
        except Exception as e:
            debug_msg = f"Failed to list dirs: {e}"
            
        raise RuntimeError(f"Could not find model! {debug_msg} | Looked in: {possible_paths}")

    logger.info(f"✅ Found model at: {model_path}")
    _tokenizer = AutoTokenizer.from_pretrained(model_path, trust_remote_code=True)
    _model = AutoModelForCausalLM.from_pretrained(
        model_path,
        torch_dtype=torch.bfloat16,
        device_map="auto",
        trust_remote_code=True,
    )
    logger.info("Qwen model loaded")
    return _model, _tokenizer


def handler(event):
    """RunPod serverless handler for prompt enhancement."""
    input_data = event.get("input", {})

    system_instruction = input_data.get("system_instruction", "You are a photography prompt engineer.")
    user_message = input_data.get("user_message", input_data.get("prompt", ""))

    model, tokenizer = load_model()

    messages = [
        {"role": "system", "content": system_instruction},
        {"role": "user", "content": user_message},
    ]

    text = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    inputs = tokenizer(text, return_tensors="pt").to(model.device)

    with __import__("torch").no_grad():
        outputs = model.generate(
            **inputs,
            max_new_tokens=1024,
            temperature=0.7,
            top_p=0.9,
            do_sample=True,
        )

    response_text = tokenizer.decode(outputs[0][inputs["input_ids"].shape[-1]:], skip_special_tokens=True)

    # Try to parse JSON from response
    try:
        # Find JSON in response
        json_start = response_text.find("{")
        json_end = response_text.rfind("}") + 1
        if json_start >= 0 and json_end > json_start:
            enhanced = json.loads(response_text[json_start:json_end])
        else:
            enhanced = _fallback_parse(response_text, input_data.get("prompt", ""))
    except json.JSONDecodeError:
        enhanced = _fallback_parse(response_text, input_data.get("prompt", ""))

    return {"enhanced_prompts": enhanced}


def _fallback_parse(response: str, original_prompt: str) -> dict:
    """If LLM didn't return valid JSON, create structured prompts from text."""
    clean = response.strip()
    return {
        "generate": f"{original_prompt}, {clean[:200]}, cinematic lighting, realistic materials, hyper-realistic",
        "refine": f"{original_prompt}, micro-texture detail, visible pores, realistic light shaping, 4K resolution",
    }


if __name__ == "__main__":
    import runpod
    runpod.serverless.start({"handler": handler})
