"""
Pipeline Router — All endpoints for the interactive pipeline.
"""

from fastapi import APIRouter, HTTPException
from ..schemas import (
    PipelineCreateRequest,
    PipelineCreateResponse,
    PipelineSession,
    StepRunRequest,
    StepResult,
    StepName,
)
from ..services.session_store import (
    create_session,
    get_session,
    advance_to_next_step,
    list_sessions,
)
from ..services.pipeline_executor import execute_step

router = APIRouter()


@router.post("/create", response_model=PipelineCreateResponse)
async def create_pipeline(req: PipelineCreateRequest):
    """Create a new pipeline session. Does NOT run any steps yet."""
    session = create_session(req)
    return PipelineCreateResponse(session_id=session.session_id, session=session)


@router.get("/{session_id}", response_model=PipelineSession)
async def get_pipeline(session_id: str):
    """Get current state of a pipeline session."""
    session = get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")
    return session


@router.post("/{session_id}/step/{step_name}", response_model=StepResult)
async def run_step(session_id: str, step_name: str, req: StepRunRequest = StepRunRequest()):
    """
    Run (or re-run) a specific pipeline step.
    The system pauses after each step — user must explicitly trigger the next one.
    """
    session = get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    # Validate step name
    try:
        step = StepName(step_name)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid step: {step_name}. Valid: {[s.value for s in StepName]}")

    # Check if step is enabled
    if not session.steps_enabled.get(step.value, True):
        raise HTTPException(status_code=400, detail=f"Step '{step_name}' is disabled for this session")

    result = await execute_step(
        session_id=session_id,
        step=step,
        prompt_override=req.prompt_override,
        comment=req.comment,
    )

    return result


@router.post("/{session_id}/advance", response_model=PipelineSession)
async def advance_pipeline(session_id: str):
    """Mark current step as approved and advance to next step."""
    session = get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    updated = advance_to_next_step(session_id)
    return updated


@router.get("/", response_model=list[PipelineSession])
async def list_pipelines():
    """List all pipeline sessions."""
    return list_sessions()
