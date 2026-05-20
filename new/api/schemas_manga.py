"""
Manga Pipeline Schemas — Data models for Light Novel → Manga conversion.
Covers: Script Engine, Character Bible, Render Jobs, and Compositing.
"""

from pydantic import BaseModel, Field, field_validator
from typing import Optional
from enum import Enum
from datetime import datetime


# ─────────────────────────────────────────────
# Enums
# ─────────────────────────────────────────────

class MangaStyle(str, Enum):
    MANHUA = "manhua"       # Color, sharp lines, Chinese style
    MANGA = "manga"         # B&W, Japanese style
    WEBTOON = "webtoon"     # Full color, vertical scroll

class CameraAngle(str, Enum):
    CLOSE_UP = "close_up"
    MEDIUM_SHOT = "medium_shot"
    WIDE_SHOT = "wide_shot"
    BIRD_EYE = "bird_eye"
    LOW_ANGLE = "low_angle"
    OVER_SHOULDER = "over_shoulder"
    DUTCH_ANGLE = "dutch_angle"

class DialogueType(str, Enum):
    SPEECH = "speech"
    THOUGHT = "thought"
    SHOUT = "shout"
    WHISPER = "whisper"
    CAPTION = "caption"
    NARRATOR = "narrator"
    SFX = "sfx"

class PanelLayout(str, Enum):
    WIDE = "wide"           # Full width
    HALF = "half"           # Half width
    THIRD = "third"         # One-third width
    TALL = "tall"           # Full width, tall
    SMALL = "small"         # Quarter panel

class ProjectStatus(str, Enum):
    CREATED = "created"
    SCRIPTING = "scripting"
    CHARACTERS_SETUP = "characters_setup"
    RENDERING = "rendering"
    COMPOSITING = "compositing"
    COMPLETED = "completed"

class RenderQuality(str, Enum):
    DRAFT = "draft"
    STANDARD = "standard"
    HIGH = "high"
    ULTRA = "ultra"

class RenderStatus(str, Enum):
    QUEUED = "queued"
    RENDERING = "rendering"
    QUALITY_CHECK = "quality_check"
    FIXING = "fixing"
    UPSCALING = "upscaling"
    DONE = "done"
    FAILED = "failed"
    CANCELLED = "cancelled"

class RenderJobStatusEnum(str, Enum):
    QUEUED = "queued"
    RENDERING = "rendering"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"

class LoRAStatus(str, Enum):
    PENDING = "pending"
    TRAINING = "training"
    READY = "ready"
    FAILED = "failed"


# ─────────────────────────────────────────────
# Phase 1: Panel Script Entities
# ─────────────────────────────────────────────

class CharacterEntity(BaseModel):
    """A character extracted from the Light Novel text."""
    id: str = Field(..., description="Unique character ID, e.g. char_01")
    name: str
    description: str = Field(..., description="Visual description: hair, eyes, clothes, build")
    trigger_word: Optional[str] = Field(default=None, description="LoRA trigger word if trained")


class LocationEntity(BaseModel):
    """A location/setting extracted from the text."""
    id: str = Field(..., description="Unique location ID, e.g. loc_01")
    name: str
    description: str = Field(..., description="Visual description of the location")


class SceneInfo(BaseModel):
    """Scene context for a panel."""
    location: str = Field(..., description="Location ID reference")
    time_of_day: str = Field(default="day", description="day, evening, night, dawn, dusk")
    weather: str = Field(default="clear", description="clear, rain, snow, fog, storm")
    mood: str = Field(default="neutral", description="tense, peaceful, chaotic, romantic, dark")


class CameraInfo(BaseModel):
    """Camera/framing info for a panel."""
    angle: CameraAngle = CameraAngle.MEDIUM_SHOT
    perspective: str = Field(default="eye_level", description="eye_level, low, high, worm")


class CharacterInFrame(BaseModel):
    """A character's appearance in a specific panel."""
    id: str = Field(..., description="Character ID reference")
    action: str = Field(default="standing", description="What the character is doing")
    expression: str = Field(default="neutral", description="Facial expression")
    position: str = Field(default="center", description="left, center, right, background")


class DialogueLine(BaseModel):
    """A line of dialogue or narration in a panel."""
    speaker: str = Field(..., description="Character ID or 'narrator'")
    text: str
    type: DialogueType = DialogueType.SPEECH


class Panel(BaseModel):
    """A single manga panel with full description."""
    panel_id: int
    page: int = Field(default=1)
    layout_hint: PanelLayout = PanelLayout.HALF
    scene: SceneInfo
    camera: CameraInfo = Field(default_factory=CameraInfo)
    characters_in_frame: list[CharacterInFrame] = Field(default_factory=list)
    dialogue: list[DialogueLine] = Field(default_factory=list)
    sd_prompt: str = Field(default="", description="Generated Stable Diffusion prompt")
    sd_negative: str = Field(default="", description="Negative prompt")
    sfx: list[str] = Field(default_factory=list, description="Sound effects to overlay")


class PanelScript(BaseModel):
    """Complete panel script for a chapter — the core output of Phase 1."""
    chapter_id: str
    title: str
    entities: dict = Field(default_factory=lambda: {"characters": [], "locations": []})
    panels: list[Panel] = Field(default_factory=list)
    style: MangaStyle = MangaStyle.MANHUA
    total_pages: int = Field(default=1)


# ─────────────────────────────────────────────
# Phase 1: API Request / Response
# ─────────────────────────────────────────────

class ScriptGenerateRequest(BaseModel):
    """Request to generate a panel script from Light Novel text."""
    text: str = Field(..., min_length=10, max_length=50000, description="Light Novel chapter text")
    style: MangaStyle = Field(default=MangaStyle.MANHUA)
    panels_per_page: int = Field(default=6, ge=2, le=12)
    max_panels: int = Field(default=30, ge=4, le=100)
    language: str = Field(default="vi", description="Language for dialogue: vi, en, ja, zh")
    # Optional: pre-defined character list for consistency
    existing_characters: list[CharacterEntity] = Field(default_factory=list)


class ScriptGenerateResponse(BaseModel):
    """Response with the generated panel script."""
    project_id: str
    chapter_id: str
    panel_script: PanelScript
    raw_llm_output: Optional[str] = Field(default=None, description="Raw LLM response for debugging")


# ─────────────────────────────────────────────
# Phase 2: Character Bible
# ─────────────────────────────────────────────

class CharacterCreateRequest(BaseModel):
    """Request to register a character for LoRA training."""
    project_id: str
    name: str = Field(..., min_length=1)
    description: str
    reference_images_b64: list[str] = Field(
        default_factory=list,
        description="Base64-encoded reference images (10-20 recommended)"
    )
    trigger_word: Optional[str] = Field(default=None, description="Auto-generated if not provided")


class CharacterProfile(BaseModel):
    """A character profile with LoRA training status."""
    id: str
    project_id: str
    name: str
    description: str
    trigger_word: str
    lora_status: LoRAStatus = LoRAStatus.PENDING
    lora_path: Optional[str] = None
    reference_image_count: int = 0
    created_at: str


class StylePreset(BaseModel):
    """A style LoRA preset."""
    id: str
    name: str
    style: MangaStyle
    lora_path: str
    trigger_word: str
    description: str


class ReferenceUploadRequest(BaseModel):
    """Request to upload reference images for a character."""
    images_b64: list[str] = Field(
        ..., min_length=1,
        description="Base64-encoded reference images (10-20 recommended for LoRA, 1+ for IP-Adapter)"
    )


class TrainLoRARequest(BaseModel):
    """Request to start LoRA training for a character."""
    config: Optional[dict] = Field(
        default=None,
        description="Override default training config (steps, lr, rank, etc.)"
    )


class ConsistencyPreviewRequest(BaseModel):
    """Request to preview character consistency injection."""
    test_prompt: str = Field(
        ..., min_length=1,
        description="A test prompt to see how LoRA/IP-Adapter would modify it"
    )


class PanelConfigBuildRequest(BaseModel):
    """Request to build generation config for a specific panel."""
    prompt: str = Field(..., description="The panel's SD prompt")
    characters_in_frame: list[CharacterInFrame] = Field(
        default_factory=list,
        description="Characters appearing in this panel"
    )


# ─────────────────────────────────────────────
# Phase 4: Batch Render
# ─────────────────────────────────────────────

class RenderChapterRequest(BaseModel):
    """Request to render all panels in a chapter."""
    quality: RenderQuality = Field(default=RenderQuality.STANDARD)
    use_controlnet: bool = Field(default=True)
    use_ip_adapter: bool = Field(default=True)
    auto_fix: bool = Field(default=True, description="Auto-detect and fix hand/face errors")


class RenderChapterResponse(BaseModel):
    """Response when starting a chapter render job."""
    job_id: str
    project_id: str
    chapter_id: str
    message: str


class RenderedPanel(BaseModel):
    """Status and output of a single rendered panel."""
    panel_id: int
    status: RenderStatus
    image_url: Optional[str] = None
    error: Optional[str] = None
    retries: int = 0
    quality_score: Optional[float] = None
    seed: Optional[int] = None
    attempt_id: str = Field(default="", description="Unique ID for the current render attempt")
    
    # Metadata for Compositor
    width: Optional[int] = None
    height: Optional[int] = None
    page: Optional[int] = None
    layout_hint: Optional[str] = None
    version: int = 1


class RenderJob(BaseModel):
    """Status of a chapter render job."""
    job_id: str
    project_id: str
    chapter_id: str
    total_panels: int
    completed_panels: int
    failed_panels: int
    panels: list[RenderedPanel]
    status: RenderJobStatusEnum
    created_at: str
    completed_at: Optional[str] = None
    
    # Rendering Options
    quality: RenderQuality = RenderQuality.STANDARD
    use_controlnet: bool = True
    use_ip_adapter: bool = True
    auto_fix: bool = True


class InpaintPanelRequest(BaseModel):
    """Request to inpaint a specific panel region."""
    mask_b64: str = Field(..., description="Base64-encoded mask image")
    fix_prompt: str = Field(default="", description="Additional prompt for the fix")
    strength: float = Field(default=0.6, ge=0.0, le=1.0, description="Denoising strength")


class UpscalePanelRequest(BaseModel):
    """Request to upscale a specific panel."""
    scale_factor: float = Field(default=2.0, ge=1.0, le=4.0, description="Upscale factor")


# ─────────────────────────────────────────────
# Phase 5: Compositing & Lettering
# ─────────────────────────────────────────────

class ComposeLayout(str, Enum):
    WEBTOON = "webtoon"
    MANGA_2COL = "manga_2col"
    MANGA_4PANEL = "manga_4panel"

class ComposeJobStatus(str, Enum):
    QUEUED = "queued"
    COMPOSITING = "compositing"
    COMPLETED = "completed"
    FAILED = "failed"

ALLOWED_EXPORT_FORMATS = {"png", "jpg", "jpeg", "webp"}

class ComposeChapterRequest(BaseModel):
    render_job_id: str
    layout: ComposeLayout = ComposeLayout.WEBTOON
    language: str = "vi"
    add_bubbles: bool = True
    add_sfx: bool = True
    export_format: str = "png"
    
    @field_validator("export_format")
    @classmethod
    def validate_export_format(cls, v: str) -> str:
        v = v.lower().strip()
        if v not in ALLOWED_EXPORT_FORMATS:
            raise ValueError(f"export_format must be one of {ALLOWED_EXPORT_FORMATS}, got '{v}'")
        return v

class BubblePlacement(BaseModel):
    panel_id: int
    dialogue_index: int
    text: str
    type: str
    x: int
    y: int
    width: int
    height: int

class ComposedPage(BaseModel):
    page_number: int
    image_url: str
    width: int
    height: int
    panel_ids: list[int]

class ComposeJob(BaseModel):
    job_id: str
    project_id: str
    chapter_id: str
    render_job_id: str
    status: ComposeJobStatus
    pages: list[ComposedPage]
    bubble_placements: list[BubblePlacement]
    created_at: str
    completed_at: Optional[str] = None
    
    # Options (preserved for regenerate)
    layout: ComposeLayout = ComposeLayout.WEBTOON
    add_bubbles: bool = True
    export_format: str = "png"
    language: str = "vi"
    add_sfx: bool = True
    version: int = 1


# ─────────────────────────────────────────────
# Project Management
# ─────────────────────────────────────────────

class MangaProjectCreateRequest(BaseModel):
    """Create a new manga project."""
    title: str = Field(..., min_length=1)
    style: MangaStyle = MangaStyle.MANHUA
    description: str = Field(default="")


class MangaProject(BaseModel):
    """A manga project with all metadata."""
    id: str
    title: str
    style: MangaStyle
    description: str
    status: ProjectStatus = ProjectStatus.CREATED
    characters: list[CharacterProfile] = Field(default_factory=list)
    chapters: list[str] = Field(default_factory=list, description="Chapter IDs")
    created_at: str
