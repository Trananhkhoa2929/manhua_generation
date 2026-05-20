"""
Manga Router — Endpoints for all phases of the Light Novel → Manga pipeline.
Phase 1: Text-to-Panel Script
Phase 2: Character Bible & Style Lock
Phase 3: Layout & Storyboarding (ControlNet)
Phase 4: Batch Render
"""

from typing import Optional
from fastapi import APIRouter, HTTPException
from ..schemas_manga import (
    ScriptGenerateRequest,
    ScriptGenerateResponse,
    MangaProjectCreateRequest,
    MangaProject,
    CharacterCreateRequest,
    CharacterProfile,
    PanelScript,
    CharacterEntity,
    CharacterInFrame,
    # Phase 2 schemas
    StylePreset,
    MangaStyle,
    LoRAStatus,
    ReferenceUploadRequest,
    TrainLoRARequest,
    ConsistencyPreviewRequest,
    PanelConfigBuildRequest,
    # Phase 4 schemas
    RenderChapterRequest,
    RenderChapterResponse,
    RenderJob,
    RenderedPanel,
    InpaintPanelRequest,
    UpscalePanelRequest,
    # Phase 5 schemas
    ComposeChapterRequest,
    ComposeJob,
    ComposedPage,
)
from ..services.script_engine import generate_panel_script
from ..services.manga_store import (
    create_project,
    get_project,
    list_projects,
    add_character_to_project,
    save_project,
    get_characters,
    save_panel_script,
    get_panel_script,
    list_chapter_scripts,
)
from ..services.character_bible import (
    save_reference_images,
    start_lora_training,
    get_training_job,
    list_training_jobs,
    list_style_presets,
    get_style_preset,
    build_character_prompt_injection,
    build_panel_generation_config,
)
from ..services.layout_engine import (
    build_chapter_storyboard,
    build_storyboard_config,
    compute_page_layout,
    list_pose_templates,
    get_pose_template,
    cache_background,
    get_cached_background,
    clear_background_cache,
    POSE_TEMPLATES,
)
from ..services.batch_renderer import (
    start_chapter_render,
    get_render_job,
    list_render_jobs,
    retry_failed_panels,
    rerender_panel,
    inpaint_panel,
    upscale_panel,
)
from ..services.compositor import (
    start_compose_job,
    get_compose_job,
    list_compose_jobs,
    regenerate_compose_job
)

router = APIRouter()


# ─────────────────────────────────────────────
# Project Management
# ─────────────────────────────────────────────

@router.post("/projects", response_model=MangaProject)
async def create_manga_project(req: MangaProjectCreateRequest):
    """Create a new manga project."""
    project = create_project(req)
    return project


@router.get("/projects", response_model=list[MangaProject])
async def list_manga_projects():
    """List all manga projects."""
    return list_projects()


@router.get("/projects/{project_id}", response_model=MangaProject)
async def get_manga_project(project_id: str):
    """Get a manga project by ID."""
    project = get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    return project


# ─────────────────────────────────────────────
# Character Management
# ─────────────────────────────────────────────

@router.post("/projects/{project_id}/characters", response_model=CharacterProfile)
async def add_character(project_id: str, req: CharacterCreateRequest):
    """Add a character to a project."""
    project = get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    # Override project_id from path
    req.project_id = project_id

    try:
        profile = add_character_to_project(project_id, req)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

    return profile


@router.get("/projects/{project_id}/characters", response_model=list[CharacterProfile])
async def list_characters(project_id: str):
    """List all characters in a project."""
    project = get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    return get_characters(project_id)


# ─────────────────────────────────────────────
# Script Generation (Phase 1 Core)
# ─────────────────────────────────────────────

@router.post("/projects/{project_id}/script", response_model=ScriptGenerateResponse)
async def generate_script(project_id: str, req: ScriptGenerateRequest):
    """
    Generate a panel script from Light Novel text.

    This is the core Phase 1 endpoint. It sends the text to Qwen LLM
    which decomposes it into structured panels with camera angles,
    character positions, dialogue, and SD-ready prompts.
    """
    project = get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    # Merge existing project characters with any provided in request
    existing_chars = req.existing_characters or []
    project_chars = [
        CharacterEntity(
            id=c.id,
            name=c.name,
            description=c.description,
            trigger_word=c.trigger_word,
        )
        for c in project.characters
    ]
    all_chars = project_chars + existing_chars

    try:
        script, raw_output = await generate_panel_script(
            text=req.text,
            style=req.style or project.style,
            panels_per_page=req.panels_per_page,
            max_panels=req.max_panels,
            language=req.language,
            existing_characters=all_chars,
            project_id=project_id,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Script generation failed: {str(e)}")

    # Save to store
    save_panel_script(script.chapter_id, script, project_id)

    return ScriptGenerateResponse(
        project_id=project_id,
        chapter_id=script.chapter_id,
        panel_script=script,
        raw_llm_output=raw_output,
    )


# ─────────────────────────────────────────────
# Chapter/Script retrieval
# ─────────────────────────────────────────────

@router.get("/projects/{project_id}/chapters", response_model=list[PanelScript])
async def list_chapters(project_id: str):
    """List all panel scripts for a project."""
    project = get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    return list_chapter_scripts(project_id)


@router.get("/chapters/{chapter_id}", response_model=PanelScript)
async def get_chapter(chapter_id: str):
    """Get a specific panel script by chapter ID."""
    script = get_panel_script(chapter_id)
    if not script:
        raise HTTPException(status_code=404, detail="Chapter not found")
    return script


# ─────────────────────────────────────────────
# Phase 2: Character Bible & Style Lock
# ─────────────────────────────────────────────

@router.post("/projects/{project_id}/characters/{char_id}/references")
async def upload_reference_images(project_id: str, char_id: str, req: ReferenceUploadRequest):
    """
    Upload reference images for a character (for IP-Adapter and LoRA training).
    Recommended: 10-20 images with different angles and expressions.
    """
    project = get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    # Verify character exists
    char = None
    for c in project.characters:
        if c.id == char_id:
            char = c
            break
    if not char:
        raise HTTPException(status_code=404, detail="Character not found")

    count = save_reference_images(char_id, req.images_b64)
    if count == 0:
        raise HTTPException(status_code=400, detail="No valid images provided")

    # Update character reference count
    char.reference_image_count = count
    save_project(project)

    return {
        "char_id": char_id,
        "images_saved": count,
        "message": f"Saved {count} reference images for {char.name}",
    }


@router.post("/projects/{project_id}/characters/{char_id}/train")
async def train_character_lora(project_id: str, char_id: str, req: TrainLoRARequest = None):
    """
    Start LoRA training for a character.
    Requires reference images to be uploaded first.
    Training takes ~20-40 minutes on RTX 4090.
    """
    if req is None:
        req = TrainLoRARequest()

    project = get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    char = None
    for c in project.characters:
        if c.id == char_id:
            char = c
            break
    if not char:
        raise HTTPException(status_code=404, detail="Character not found")

    try:
        job_info = await start_lora_training(
            char_id=char_id,
            project_id=project_id,
            char_name=char.name,
            trigger_word=char.trigger_word,
            train_config=req.config if req.config else None,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    # Update character LoRA status
    if job_info.get("status") == "completed":
        char.lora_status = LoRAStatus.READY
        char.lora_path = job_info.get("lora_output_path")
    elif job_info.get("status") == "failed":
        char.lora_status = LoRAStatus.FAILED
        char.lora_path = None
    else:
        char.lora_status = LoRAStatus.TRAINING
    save_project(project)

    return job_info


@router.get("/projects/{project_id}/training-jobs")
async def list_project_training_jobs(project_id: str):
    """List all LoRA training jobs for a project."""
    project = get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    return list_training_jobs(project_id)


@router.get("/training-jobs/{job_id}")
async def get_training_job_status(job_id: str):
    """Get status of a specific LoRA training job."""
    job = get_training_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Training job not found")
    return job


@router.get("/styles", response_model=list[StylePreset])
async def list_styles(style: Optional[str] = None):
    """List available style presets (pre-trained style LoRAs)."""
    style_filter = None
    if style:
        try:
            style_filter = MangaStyle(style)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Invalid style: {style}")
    return list_style_presets(style_filter)


@router.get("/styles/{preset_id}", response_model=StylePreset)
async def get_style(preset_id: str):
    """Get a specific style preset."""
    preset = get_style_preset(preset_id)
    if not preset:
        raise HTTPException(status_code=404, detail="Style preset not found")
    return preset


@router.post("/projects/{project_id}/characters/{char_id}/preview")
async def preview_character_consistency(project_id: str, char_id: str, req: ConsistencyPreviewRequest):
    """
    Preview character consistency by generating a test prompt with all
    LoRA and IP-Adapter injections applied. Does NOT generate an image —
    returns the modified prompt and config that would be sent to the renderer.
    """
    project = get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    injection = build_character_prompt_injection(
        char_id=char_id,
        project_id=project_id,
        base_prompt=req.test_prompt,
    )

    return {
        "char_id": char_id,
        "original_prompt": req.test_prompt,
        "injected_prompt": injection["prompt"],
        "lora_config": injection["lora_config"],
        "has_ip_adapter_ref": injection["ip_adapter_image_b64"] is not None,
        "style_trigger": injection.get("style_trigger"),
    }


@router.post("/projects/{project_id}/panels/{panel_id}/build-config")
async def build_panel_config(project_id: str, panel_id: int, req: PanelConfigBuildRequest):
    """
    Build the full generation config for a panel, merging style LoRA,
    character LoRAs, and IP-Adapter references for all characters in frame.
    """
    project = get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    config = build_panel_generation_config(
        panel_prompt=req.prompt,
        characters_in_frame=[c.model_dump() for c in req.characters_in_frame],
        project_id=project_id,
        style=project.style,
    )

    return {
        "panel_id": panel_id,
        "generation_config": config,
    }


# ─────────────────────────────────────────────
# Phase 3: Layout & Storyboarding (ControlNet)
# ─────────────────────────────────────────────

@router.post("/projects/{project_id}/chapters/{chapter_id}/storyboard")
async def generate_storyboard(project_id: str, chapter_id: str, layout_type: str = "webtoon"):
    """
    Generate a complete storyboard for a chapter.
    Returns page layouts, ControlNet configs, pose templates, and regional prompts.
    """
    project = get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    script = get_panel_script(chapter_id)
    if not script:
        raise HTTPException(status_code=404, detail="Chapter not found")

    if layout_type not in ("webtoon", "manga_2col", "manga_4panel"):
        raise HTTPException(status_code=400, detail=f"Invalid layout: {layout_type}")

    storyboard = build_chapter_storyboard(script, layout_type)
    return storyboard


@router.get("/poses")
async def list_poses(characters: Optional[int] = None, camera: Optional[str] = None):
    """List available pose templates. Filter by character count or camera angle."""
    return list_pose_templates(characters=characters, camera=camera)


@router.get("/poses/{template_id}")
async def get_pose(template_id: str):
    """Get a specific pose template."""
    pose = get_pose_template(template_id)
    if not pose:
        raise HTTPException(status_code=404, detail="Pose template not found")
    return pose


@router.post("/projects/{project_id}/backgrounds/{location_id}/cache")
async def cache_bg(project_id: str, location_id: str, depth_b64: str = None, canny_b64: str = None):
    """
    Cache depth/canny maps for a location to keep backgrounds
    consistent across panels in the same scene.
    """
    project = get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")

    if not depth_b64 and not canny_b64:
        raise HTTPException(status_code=400, detail="Provide at least depth_b64 or canny_b64")

    cache_background(location_id, depth_b64=depth_b64, canny_b64=canny_b64)
    return {"location_id": location_id, "cached": True}


@router.get("/projects/{project_id}/backgrounds/{location_id}/cache")
async def get_bg_cache(project_id: str, location_id: str):
    """Check if background maps are cached for a location."""
    bg = get_cached_background(location_id)
    return {
        "location_id": location_id,
        "has_depth": bool(bg and bg.get("depth_b64")),
        "has_canny": bool(bg and bg.get("canny_b64")),
    }


@router.delete("/projects/{project_id}/backgrounds/cache")
async def clear_bg_cache(project_id: str, location_id: Optional[str] = None):
    """Clear background cache for a specific location or all."""
    clear_background_cache(location_id)
    return {"cleared": True, "location_id": location_id or "all"}


# ─────────────────────────────────────────────
# Phase 4: Batch Render
# ─────────────────────────────────────────────

@router.post("/projects/{project_id}/chapters/{chapter_id}/render", response_model=RenderChapterResponse)
async def render_chapter(project_id: str, chapter_id: str, req: RenderChapterRequest):
    """Start rendering all panels in a chapter."""
    project = get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
        
    if chapter_id not in project.chapters:
        raise HTTPException(status_code=400, detail="Chapter does not belong to this project")
        
    script = get_panel_script(chapter_id)
    if not script:
        raise HTTPException(status_code=404, detail="Chapter script not found")

    try:
        job = await start_chapter_render(
            project_id=project_id,
            chapter_id=chapter_id,
            quality=req.quality,
            use_controlnet=req.use_controlnet,
            use_ip_adapter=req.use_ip_adapter,
            auto_fix=req.auto_fix
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
        
    return RenderChapterResponse(
        job_id=job.job_id,
        project_id=job.project_id,
        chapter_id=chapter_id,
        message="Chapter render job started"
    )

@router.get("/render-jobs", response_model=list[RenderJob])
async def get_all_render_jobs(project_id: Optional[str] = None):
    """List all render jobs, optionally filtered by project_id."""
    return list_render_jobs(project_id)

@router.get("/render-jobs/{job_id}", response_model=RenderJob)
async def get_render_job_status(job_id: str):
    """Get the status of a specific render job."""
    job = get_render_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Render job not found")
    return job

@router.post("/render-jobs/{job_id}/retry-failed", response_model=RenderJob)
async def retry_failed_render_panels(job_id: str):
    """Retry all failed panels in a render job."""
    try:
        job = await retry_failed_panels(job_id)
        return job
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.post("/render-jobs/{job_id}/panels/{panel_id}/rerender", response_model=RenderedPanel)
async def rerender_specific_panel(job_id: str, panel_id: int):
    """Rerender a specific panel in a job."""
    try:
        panel = await rerender_panel(job_id, panel_id)
        return panel
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/render-jobs/{job_id}/panels", response_model=list[RenderedPanel])
async def get_render_job_panels(job_id: str):
    """Get all panels for a specific render job."""
    job = get_render_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Render job not found")
    return job.panels

@router.post("/render-jobs/{job_id}/panels/{panel_id}/inpaint", response_model=RenderedPanel)
async def inpaint_specific_panel(job_id: str, panel_id: int, req: InpaintPanelRequest):
    """Inpaint a specific region of a panel."""
    try:
        panel = await inpaint_panel(job_id, panel_id, req.mask_b64, req.fix_prompt, req.strength)
        return panel
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.post("/render-jobs/{job_id}/panels/{panel_id}/upscale", response_model=RenderedPanel)
async def upscale_specific_panel(job_id: str, panel_id: int, req: UpscalePanelRequest):
    """Upscale a specific panel."""
    try:
        panel = await upscale_panel(job_id, panel_id, req.scale_factor)
        return panel
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

# ─────────────────────────────────────────────
# Phase 5: Compositing & Lettering
# ─────────────────────────────────────────────

@router.post("/projects/{project_id}/chapters/{chapter_id}/compose", response_model=ComposeJob)
async def compose_chapter(project_id: str, chapter_id: str, req: ComposeChapterRequest):
    """Start compositing panels into manga pages."""
    try:
        job = start_compose_job(project_id, chapter_id, req)
        return job
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/compose-jobs", response_model=list[ComposeJob])
async def get_all_compose_jobs(project_id: Optional[str] = None):
    """List all compose jobs, optionally filtered by project_id."""
    return list_compose_jobs(project_id)

@router.get("/compose-jobs/{job_id}", response_model=ComposeJob)
async def get_compose_job_status(job_id: str):
    """Get the status of a specific compose job."""
    job = get_compose_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Compose job not found")
    return job

@router.get("/compose-jobs/{job_id}/pages", response_model=list[ComposedPage])
async def get_compose_job_pages(job_id: str):
    """Get the composed pages for a specific job."""
    job = get_compose_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Compose job not found")
    return job.pages

@router.post("/compose-jobs/{job_id}/regenerate", response_model=ComposeJob)
async def regenerate_compose(job_id: str):
    """Regenerate a composed chapter (e.g. after changing text/bubbles)."""
    try:
        job = regenerate_compose_job(job_id)
        return job
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
