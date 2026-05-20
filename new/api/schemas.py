from pydantic import BaseModel, Field
from typing import Optional
from enum import Enum


class StepName(str, Enum):
    ENHANCE = "enhance"       # Step 0: Qwen prompt enhancement
    GENERATE = "generate"     # Step 1: Z-Image Turbo (Base or Inpaint)
    REFINE = "refine"         # Step 2: Z-Image Turbo (Refinement pass with LoRAs)


class StepStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    SKIPPED = "skipped"
    FAILED = "failed"


class PipelineCreateRequest(BaseModel):
    prompt: str = Field(..., min_length=1, max_length=4000)
    negative_prompt: str = Field(default="")
    reference_image_b64: Optional[str] = Field(default=None, description="Base64-encoded reference image bytes")
    aspect_ratio: str = Field(default="1:1")
    seed: int = Field(default=-1)
    
    # New options for Uncensored Pipeline
    lora_config: dict[str, float] = Field(default_factory=dict, description="LoRA adapter weights")
    keep_face: bool = Field(default=True, description="Protect face during edit")
    keep_background: bool = Field(default=False, description="Protect background/unmasked area")
    
    enable_enhance: bool = Field(default=True)
    enable_generate: bool = Field(default=True)
    enable_refine: bool = Field(default=True)


class StepRunRequest(BaseModel):
    """Run or re-run a specific step. Optionally override the prompt."""
    prompt_override: Optional[str] = Field(default=None)
    comment: Optional[str] = Field(default=None)
    lora_config: Optional[dict[str, float]] = None
    keep_face: Optional[bool] = None


class StepResult(BaseModel):
    step: StepName
    status: StepStatus
    image_b64: Optional[str] = None
    enhanced_prompts: Optional[dict] = None  # Only for enhance step
    error: Optional[str] = None
    duration_ms: Optional[int] = None


class PipelineSession(BaseModel):
    session_id: str
    prompt: str
    negative_prompt: str
    aspect_ratio: str
    seed: int
    reference_image_b64: Optional[str] = None
    steps_enabled: dict[str, bool]
    steps: dict[str, StepResult]
    current_step: Optional[StepName] = None
    created_at: str


class PipelineCreateResponse(BaseModel):
    session_id: str
    session: PipelineSession
