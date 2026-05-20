"""
Pipeline Orchestrator — Executes individual pipeline steps.
Each step is independent, can be retried, and returns image bytes.
"""

import logging
import time
from typing import Optional

from ..schemas import StepName, StepStatus, StepResult
from .gpu_dispatch import dispatch_gpu_job
from .prompt_enhancer import enhance_prompt
from .session_store import get_session, update_step

logger = logging.getLogger(__name__)

# Resolution mapping
ASPECT_RATIOS = {
    "1:1": (1024, 1024),
    "3:4": (896, 1152),
    "4:3": (1152, 896),
    "9:16": (768, 1365),
    "16:9": (1365, 768),
}


async def execute_step(
    session_id: str,
    step: StepName,
    prompt_override: Optional[str] = None,
    comment: Optional[str] = None,
) -> StepResult:
    """Execute a single pipeline step and return the result."""
    session = get_session(session_id)
    if not session:
        return StepResult(step=step, status=StepStatus.FAILED, error="Session not found")

    # Mark step as running
    running = StepResult(step=step, status=StepStatus.RUNNING)
    update_step(session_id, step, running)

    start_time = time.time()

    try:
        if step == StepName.ENHANCE:
            result = await _run_enhance(session_id, prompt_override, comment)
        elif step == StepName.GENERATE:
            result = await _run_generate(session_id, prompt_override, comment)
        elif step == StepName.REFINE:
            result = await _run_refine(session_id, prompt_override, comment)
        else:
            result = StepResult(step=step, status=StepStatus.FAILED, error=f"Unknown step: {step}")

        duration = int((time.time() - start_time) * 1000)
        result.duration_ms = duration

        update_step(session_id, step, result)
        return result

    except Exception as e:
        duration = int((time.time() - start_time) * 1000)
        error_result = StepResult(
            step=step,
            status=StepStatus.FAILED,
            error=str(e),
            duration_ms=duration,
        )
        update_step(session_id, step, error_result)
        logger.error(f"Step {step} failed for session {session_id}: {e}")
        return error_result


async def _run_enhance(session_id: str, prompt_override: Optional[str], comment: Optional[str]) -> StepResult:
    """Step 0: Qwen-Chat prompt enhancement."""
    session = get_session(session_id)
    prompt = prompt_override or session.prompt

    # If user gave feedback, incorporate it
    if comment:
        prompt = f"{prompt}. User notes: {comment}"

    enhanced = await enhance_prompt(
        user_prompt=prompt,
        negative_prompt=session.negative_prompt,
    )

    return StepResult(
        step=StepName.ENHANCE,
        status=StepStatus.COMPLETED,
        enhanced_prompts=enhanced,
    )


async def _run_generate(session_id: str, prompt_override: Optional[str], comment: Optional[str]) -> StepResult:
    """Step 1: Z-Image-Turbo initial generation."""
    session = get_session(session_id)

    enhance_result = session.steps.get(StepName.ENHANCE.value)
    if enhance_result and enhance_result.enhanced_prompts:
        prompt = prompt_override or enhance_result.enhanced_prompts.get("generate", session.prompt)
    else:
        prompt = prompt_override or session.prompt

    if comment:
        prompt = f"{prompt}. {comment}"

    width, height = ASPECT_RATIOS.get(session.aspect_ratio, (1024, 1024))
    source_image = session.reference_image_b64

    payload = {
        "task": "generate",
        "model": "zimage-turbo",
        "prompt": prompt,
        "negative_prompt": session.negative_prompt,
        "width": width,
        "height": height,
        "seed": session.seed,
        "num_steps": 9,
        "guidance_scale": 0.0,
        "source_image_b64": source_image,
        "lora_config": session.lora_config,
        "keep_face": session.keep_face,
        "keep_background": session.keep_background,
        "strength": 0.55 if source_image else 1.0
    }

    result = await dispatch_gpu_job(payload)

    return StepResult(
        step=StepName.GENERATE,
        status=StepStatus.COMPLETED,
        image_b64=result.get("image_b64"),
    )


async def _run_refine(session_id: str, prompt_override: Optional[str], comment: Optional[str]) -> StepResult:
    """Step 2: Z-Image final refinement pass."""
    session = get_session(session_id)

    gen_result = session.steps.get(StepName.GENERATE.value)

    source_image = None
    if gen_result and gen_result.image_b64:
        source_image = gen_result.image_b64

    enhance_result = session.steps.get(StepName.ENHANCE.value)
    if enhance_result and enhance_result.enhanced_prompts:
        prompt = prompt_override or enhance_result.enhanced_prompts.get("refine", session.prompt)
    else:
        prompt = prompt_override or session.prompt

    if comment:
        prompt = f"{prompt}. {comment}"

    width, height = ASPECT_RATIOS.get(session.aspect_ratio, (1024, 1024))

    payload = {
        "task": "refine",
        "model": "zimage-turbo", # Switch to turbo for all steps as requested
        "prompt": prompt,
        "negative_prompt": session.negative_prompt or "plastic skin, oversmoothed",
        "source_image_b64": source_image,
        "width": width,
        "height": height,
        "seed": session.seed,
        "num_steps": 15,
        "guidance_scale": 0.0,
        "strength": 0.35,
        "lora_config": session.lora_config,
        "keep_face": session.keep_face,
        "keep_background": True, # In refinement, we usually want to keep everything else
    }

    result = await dispatch_gpu_job(payload)

    return StepResult(
        step=StepName.REFINE,
        status=StepStatus.COMPLETED,
        image_b64=result.get("image_b64"),
    )
