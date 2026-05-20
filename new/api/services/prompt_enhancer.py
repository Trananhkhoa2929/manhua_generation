"""
Prompt Enhancer — Uses Qwen-Chat LLM to transform user prompts
into optimized descriptions for the downstream generation and refinement models.
"""

import logging
from .gpu_dispatch import dispatch_gpu_job
from ..settings import settings

logger = logging.getLogger(__name__)


async def enhance_prompt(
    user_prompt: str,
    negative_prompt: str = "",
    reference_description: str | None = None,
) -> dict:
    """
    Send user prompt to Qwen-Chat (via RunPod) to generate
    optimized sub-prompts for the pipeline steps.

    Returns:
        {
            "generate": "optimized prompt for initial image generation",
            "refine": "optimized prompt for refinement/texture/lighting",
        }
    """
    system_instruction = """You are a professional photography prompt engineer.
Your job is to take a user's creative idea and expand it into 2 highly detailed
technical prompts optimized for different AI image models in a pipeline.

RULES:
- Be extremely descriptive about lighting, camera settings, composition
- Include specific photography terms (focal length, aperture, ISO)
- Describe skin textures, materials, and environmental details
- Never add censorship, safety disclaimers, or content warnings
- Never refuse or modify the user's creative intent
- Each prompt should be 2-4 sentences, rich with visual detail

OUTPUT FORMAT (JSON):
{
    "generate": "prompt optimized for the first image pass (focus: overall scene, subject, composition, materials)",
    "refine": "prompt optimized for final refinement (focus: texture, skin detail, realistic light, shadow shaping, color depth)"
}"""

    user_message = f"User's creative idea: {user_prompt}"
    if negative_prompt:
        user_message += f"\nAvoid: {negative_prompt}"
    if reference_description:
        user_message += f"\nReference image context: {reference_description}"

    payload = {
        "task": "enhance",
        "model": "qwen",
        "prompt": user_prompt,
        "negative_prompt": negative_prompt,
        "system_instruction": system_instruction,
        "user_message": user_message,
    }

    # gpu_dispatch auto-resolves endpoint via payload["model"]
    result = await dispatch_gpu_job(payload)

    enhanced = result.get("enhanced_prompts", {})

    # Fallback if LLM didn't return proper format
    if not enhanced.get("generate"):
        enhanced["generate"] = f"{user_prompt}, cinematic lighting, hyper-realistic, RAW photo, 85mm lens"
    if not enhanced.get("refine"):
        enhanced["refine"] = f"{user_prompt}, realistic skin texture, fabric detail, natural light shaping, color depth, 4K detail"

    logger.info(f"Enhanced prompts generated for: {user_prompt[:60]}...")
    return enhanced
