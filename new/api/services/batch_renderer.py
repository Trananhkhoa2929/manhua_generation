"""
Batch Renderer Service — Phase 4
Orchestrates the rendering of an entire chapter of manga panels.
"""

import asyncio
import logging
import uuid
import random
from datetime import datetime, timezone
from typing import Optional

from .manga_store import get_project, get_panel_script
from .layout_engine import build_chapter_storyboard
from .character_bible import build_panel_generation_config
from .comfyui_client import queue_workflow, get_status, download_outputs
from ..database import KVStore

from ..schemas_manga import (
    RenderJob,
    RenderedPanel,
    RenderStatus,
    RenderJobStatusEnum,
    RenderQuality
)

logger = logging.getLogger(__name__)

# Persistent KV store for render jobs
_render_jobs = KVStore("render_jobs", RenderJob)

# Priority queue for rendering tasks (job_id, panel_id, priority)
# Lower number = higher priority
_render_queue = asyncio.PriorityQueue()

# Background task for processing the queue
_queue_processor_task = None


def _recover_interrupted_jobs() -> None:
    """Mark persisted in-flight jobs as failed after an API restart.

    The render queue itself is process-local, so jobs that were queued or
    rendering before restart cannot continue automatically from SQLite alone.
    Marking unfinished panels as failed keeps them visible and retryable
    instead of leaving them stuck in rendering forever.
    """
    for job in _render_jobs.values():
        if job.status not in (RenderJobStatusEnum.QUEUED, RenderJobStatusEnum.RENDERING):
            continue

        completed = 0
        failed = 0
        for panel in job.panels:
            if panel.status == RenderStatus.DONE and panel.image_url:
                completed += 1
                continue
            panel.status = RenderStatus.FAILED
            panel.error = panel.error or "Render interrupted by API restart; retry this panel."
            failed += 1

        job.completed_panels = completed
        job.failed_panels = failed
        job.completed_at = datetime.now(timezone.utc).isoformat()
        job.status = (
            RenderJobStatusEnum.COMPLETED
            if completed == job.total_panels and failed == 0
            else RenderJobStatusEnum.FAILED
        )
        _render_jobs[job.job_id] = job
        logger.warning(
            "Recovered interrupted render job %s as %s (%s done, %s failed)",
            job.job_id,
            job.status,
            completed,
            failed,
        )


_recover_interrupted_jobs()


async def start_chapter_render(
    project_id: str,
    chapter_id: str,
    quality: RenderQuality = RenderQuality.STANDARD,
    use_controlnet: bool = True,
    use_ip_adapter: bool = True,
    auto_fix: bool = True
) -> RenderJob:
    """Start rendering all panels in a chapter."""
    project = get_project(project_id)
    if not project:
        raise ValueError(f"Project {project_id} not found")

    script = get_panel_script(chapter_id)
    if not script:
        raise ValueError(f"Chapter {chapter_id} not found")

    job_id = f"job_{uuid.uuid4().hex[:8]}"
    now = datetime.now(timezone.utc).isoformat()

    # Create empty panels list
    panels = []
    for panel in script.panels:
        panels.append(RenderedPanel(
            panel_id=panel.panel_id,
            status=RenderStatus.QUEUED,
            attempt_id=uuid.uuid4().hex
        ))

    job = RenderJob(
        job_id=job_id,
        project_id=project_id,
        chapter_id=chapter_id,
        total_panels=len(panels),
        completed_panels=0,
        failed_panels=0,
        panels=panels,
        status=RenderJobStatusEnum.QUEUED,
        created_at=now,
        quality=quality,
        use_controlnet=use_controlnet,
        use_ip_adapter=use_ip_adapter,
        auto_fix=auto_fix
    )
    _render_jobs[job_id] = job

    # Build storyboard to get ControlNet info
    storyboard = build_chapter_storyboard(script)

    # Queue each panel
    for panel in panels:
        # Priority 10 for normal chapter render
        await _render_queue.put((10, job_id, panel.panel_id, panel.attempt_id, storyboard))

    # Start processor if not running
    _ensure_queue_processor_running()
    
    job.status = RenderJobStatusEnum.RENDERING
    _render_jobs[job_id] = job
    logger.info(f"Started chapter render job: {job_id} ({len(panels)} panels)")
    return job


def get_render_job(job_id: str) -> Optional[RenderJob]:
    """Get status of a render job."""
    return _render_jobs.get(job_id)


def list_render_jobs(project_id: Optional[str] = None) -> list[RenderJob]:
    """List all render jobs."""
    jobs = list(_render_jobs.values())
    if project_id:
        jobs = [j for j in jobs if j.project_id == project_id]
    return jobs


async def retry_failed_panels(job_id: str) -> RenderJob:
    """Retry failed panels in a job."""
    job = _render_jobs.get(job_id)
    if not job:
        raise ValueError(f"Job {job_id} not found")

    script = get_panel_script(job.chapter_id)
    storyboard = build_chapter_storyboard(script)

    requeued_count = 0
    for panel in job.panels:
        if panel.status == RenderStatus.FAILED:
            panel.status = RenderStatus.QUEUED
            panel.retries += 1
            panel.error = None
            panel.attempt_id = uuid.uuid4().hex
            # Priority 5 for retries
            await _render_queue.put((5, job_id, panel.panel_id, panel.attempt_id, storyboard))
            requeued_count += 1
            job.failed_panels -= 1

    if requeued_count > 0:
        job.status = RenderJobStatusEnum.RENDERING
        job.completed_at = None

    _render_jobs[job_id] = job
    _ensure_queue_processor_running()
    return job


async def rerender_panel(job_id: str, panel_id: int) -> RenderedPanel:
    """Rerender a specific panel."""
    job = _render_jobs.get(job_id)
    if not job:
        raise ValueError(f"Job {job_id} not found")

    panel = next((p for p in job.panels if p.panel_id == panel_id), None)
    if not panel:
        raise ValueError(f"Panel {panel_id} not found in job")

    script = get_panel_script(job.chapter_id)
    storyboard = build_chapter_storyboard(script)

    # Adjust counts
    if panel.status == RenderStatus.DONE:
        job.completed_panels -= 1
    elif panel.status == RenderStatus.FAILED:
        job.failed_panels -= 1

    panel.status = RenderStatus.QUEUED
    panel.retries += 1
    panel.error = None
    panel.image_url = None
    panel.attempt_id = uuid.uuid4().hex

    # Priority 1 for direct rerender
    await _render_queue.put((1, job_id, panel.panel_id, panel.attempt_id, storyboard))
    
    job.status = RenderJobStatusEnum.RENDERING
    job.completed_at = None
    _render_jobs[job_id] = job
    _ensure_queue_processor_running()
    
    return panel


def _ensure_queue_processor_running():
    global _queue_processor_task
    if _queue_processor_task is None or _queue_processor_task.done():
        _queue_processor_task = asyncio.create_task(_process_render_queue())


async def _process_render_queue():
    """Background task to process the render queue sequentially."""
    logger.info("Render queue processor started")
    while True:
        priority, job_id, panel_id, attempt_id, storyboard = await _render_queue.get()
        try:
            await _render_single_panel(job_id, panel_id, attempt_id, storyboard)
        except Exception as e:
            logger.error(f"Error processing panel {panel_id} for job {job_id}: {e}")
            _mark_panel_failed(job_id, panel_id, str(e), attempt_id)
        finally:
            _render_queue.task_done()


async def _render_single_panel(job_id: str, panel_id: int, attempt_id: str, storyboard: dict):
    job = _render_jobs.get(job_id)
    if not job:
        return

    panel_status = next((p for p in job.panels if p.panel_id == panel_id), None)
    if not panel_status or panel_status.attempt_id != attempt_id:
        return

    project = get_project(job.project_id)
    script = get_panel_script(job.chapter_id)
    script_panel = next((p for p in script.panels if p.panel_id == panel_id), None)
    sb_panel = next((p for p in storyboard["panel_configs"] if p["panel_id"] == panel_id), None)

    if not script_panel or not sb_panel:
        _mark_panel_failed(job_id, panel_id, "Panel info not found", attempt_id)
        return

    panel_status.status = RenderStatus.RENDERING
    logger.info(f"Rendering panel {panel_id} for job {job_id}")

    # Build generation config
    gen_config = build_panel_generation_config(
        panel_prompt=script_panel.sd_prompt,
        characters_in_frame=[c.model_dump() for c in script_panel.characters_in_frame],
        project_id=job.project_id,
        style=project.style,
    )

    # Build mock workflow JSON
    workflow = {
        "model": "sdxl",
        "prompt": gen_config["prompt"],
        "negative": script_panel.sd_negative,
        "loras": gen_config["lora_config"],
        "controlnets": sb_panel["controlnets"] if job.use_controlnet else [],
        "ip_adapter": gen_config["ip_adapter_images"] if job.use_ip_adapter else [],
        "width": sb_panel["dimensions"]["width"],
        "height": sb_panel["dimensions"]["height"],
        "seed": random.randint(1, 2**32 - 1)
    }

    # Queue to ComfyUI
    try:
        res = await queue_workflow(workflow)
        prompt_id = res["prompt_id"]
    except Exception as e:
        _mark_panel_failed(job_id, panel_id, f"Failed to queue workflow: {e}", attempt_id)
        return

    # Poll status with timeout
    import time
    start_time = time.time()
    while True:
        if time.time() - start_time > 300: # 5 mins timeout
            _mark_panel_failed(job_id, panel_id, "ComfyUI polling timeout", attempt_id)
            return
            
        status_res = await get_status(prompt_id)
        if status_res["status"] == "done":
            break
        elif status_res["status"] == "failed":
            _mark_panel_failed(job_id, panel_id, "ComfyUI processing failed", attempt_id)
            return
        await asyncio.sleep(1)

    # Download output
    outputs = await download_outputs(prompt_id)
    if not outputs:
        _mark_panel_failed(job_id, panel_id, "No output images returned", attempt_id)
        return

    # Double check attempt_id before finalizing
    if panel_status.attempt_id != attempt_id:
        return

    # Update status
    panel_status.status = RenderStatus.DONE
    panel_status.image_url = outputs[0]
    panel_status.seed = workflow["seed"]
    panel_status.quality_score = 0.95  # Mock score
    
    # Phase 4 to Phase 5 Metadata
    panel_status.width = workflow["width"]
    panel_status.height = workflow["height"]
    panel_status.page = script_panel.page
    panel_status.layout_hint = script_panel.layout_hint
    
    job.completed_panels += 1
    _check_job_completion(job)
    _render_jobs[job_id] = job


def _mark_panel_failed(job_id: str, panel_id: int, error: str, attempt_id: str = None):
    job = _render_jobs.get(job_id)
    if not job:
        return
    panel = next((p for p in job.panels if p.panel_id == panel_id), None)
    if panel:
        if attempt_id and panel.attempt_id != attempt_id:
            return # Ignore stale failure
        panel.status = RenderStatus.FAILED
        panel.error = error
        job.failed_panels += 1
        _check_job_completion(job)
        _render_jobs[job_id] = job


def _check_job_completion(job: RenderJob):
    if job.completed_panels + job.failed_panels == job.total_panels:
        job.completed_at = datetime.now(timezone.utc).isoformat()
        if job.failed_panels > 0:
            job.status = RenderJobStatusEnum.FAILED
        else:
            job.status = RenderJobStatusEnum.COMPLETED
        logger.info(f"Job {job.job_id} finished. Status: {job.status}")

async def inpaint_panel(job_id: str, panel_id: int, mask_b64: str, prompt: str, strength: float) -> RenderedPanel:
    """Mock inpaint — loads the real panel image, applies a tint overlay, saves a new version."""
    job = _render_jobs.get(job_id)
    if not job:
        raise ValueError(f"Job {job_id} not found")
        
    panel = next((p for p in job.panels if p.panel_id == panel_id), None)
    if not panel:
        raise ValueError(f"Panel {panel_id} not found")
        
    if panel.status != RenderStatus.DONE or not panel.image_url:
        raise ValueError("Panel must be completely rendered before inpainting")
    
    from pathlib import Path
    from PIL import Image, ImageDraw, ImageFont
    
    # Load existing panel image
    api_root = Path(__file__).resolve().parent.parent
    panels_dir = api_root / "outputs" / "panels"
    panels_dir.mkdir(parents=True, exist_ok=True)
    
    img = None
    url = panel.image_url
    if url.startswith("/outputs/"):
        local = api_root / url.lstrip("/")
        if local.is_file():
            img = Image.open(str(local)).convert("RGB")
    
    if img is None:
        img = Image.new("RGB", (panel.width or 512, panel.height or 768), (100, 100, 120))
    
    # Apply mock inpaint effect: slight blue tint + "INPAINTED" stamp
    overlay = Image.new("RGB", img.size, (30, 30, 80))
    img = Image.blend(img, overlay, 0.15)
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 16)
    except Exception:
        font = ImageFont.load_default()
    draw.rectangle([(4, 4), (130, 26)], fill=(0, 80, 160))
    draw.text((8, 6), "INPAINTED", fill=(255, 255, 255), font=font)
    
    # Save new version
    new_name = f"panel_{job_id}_{panel_id}_inpaint_v{panel.version + 1}.png"
    new_path = panels_dir / new_name
    img.save(str(new_path))
    
    panel.image_url = f"/outputs/panels/{new_name}"
    panel.version += 1
    _render_jobs[job_id] = job
    return panel


async def upscale_panel(job_id: str, panel_id: int, scale_factor: float) -> RenderedPanel:
    """Mock upscale — loads the real panel image, scales it up, saves a new version."""
    job = _render_jobs.get(job_id)
    if not job:
        raise ValueError(f"Job {job_id} not found")
        
    panel = next((p for p in job.panels if p.panel_id == panel_id), None)
    if not panel:
        raise ValueError(f"Panel {panel_id} not found")

    if panel.status != RenderStatus.DONE or not panel.image_url:
        raise ValueError("Panel must be completely rendered before upscaling")
    
    from pathlib import Path
    from PIL import Image, ImageDraw, ImageFont
    
    # Load existing panel image
    api_root = Path(__file__).resolve().parent.parent
    panels_dir = api_root / "outputs" / "panels"
    panels_dir.mkdir(parents=True, exist_ok=True)
    
    img = None
    url = panel.image_url
    if url.startswith("/outputs/"):
        local = api_root / url.lstrip("/")
        if local.is_file():
            img = Image.open(str(local)).convert("RGB")
    
    if img is None:
        img = Image.new("RGB", (panel.width or 512, panel.height or 768), (100, 100, 120))
    
    # Apply mock upscale: resize + "UPSCALED" stamp
    new_w = int(img.width * scale_factor)
    new_h = int(img.height * scale_factor)
    img = img.resize((new_w, new_h), Image.LANCZOS)
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("C:/Windows/Fonts/arialbd.ttf", 16)
    except Exception:
        font = ImageFont.load_default()
    draw.rectangle([(4, 4), (160, 26)], fill=(0, 130, 60))
    draw.text((8, 6), f"UPSCALED {scale_factor}x", fill=(255, 255, 255), font=font)
    
    # Save new version
    new_name = f"panel_{job_id}_{panel_id}_upscale_v{panel.version + 1}.png"
    new_path = panels_dir / new_name
    img.save(str(new_path))
    
    panel.image_url = f"/outputs/panels/{new_name}"
    panel.width = new_w
    panel.height = new_h
    panel.version += 1
    _render_jobs[job_id] = job
    return panel
