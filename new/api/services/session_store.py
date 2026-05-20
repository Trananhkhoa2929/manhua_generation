"""
In-memory session store for pipeline state.
Each pipeline run gets a unique session tracking all step results.
"""

import uuid
from datetime import datetime, timezone
from typing import Optional
from ..schemas import (
    PipelineSession,
    StepResult,
    StepName,
    StepStatus,
    PipelineCreateRequest,
)

# In-memory store (sufficient for local single-user setup)
_sessions: dict[str, PipelineSession] = {}


def create_session(req: PipelineCreateRequest) -> PipelineSession:
    session_id = str(uuid.uuid4())[:12]

    steps_enabled = {
        StepName.ENHANCE.value: req.enable_enhance,
        StepName.GENERATE.value: req.enable_generate,
        StepName.REFINE.value: req.enable_refine,
    }

    # Initialize step results
    steps = {}
    for step_name in StepName:
        if steps_enabled.get(step_name.value, True):
            steps[step_name.value] = StepResult(step=step_name, status=StepStatus.PENDING)
        else:
            steps[step_name.value] = StepResult(step=step_name, status=StepStatus.SKIPPED)

    # Determine first active step
    first_step = None
    for step_name in StepName:
        if steps_enabled.get(step_name.value, True):
            first_step = step_name
            break

    session = PipelineSession(
        session_id=session_id,
        prompt=req.prompt,
        negative_prompt=req.negative_prompt,
        aspect_ratio=req.aspect_ratio,
        seed=req.seed if req.seed >= 0 else _random_seed(),
        reference_image_b64=req.reference_image_b64,
        steps_enabled=steps_enabled,
        steps=steps,
        current_step=first_step,
        created_at=datetime.now(timezone.utc).isoformat(),
    )

    _sessions[session_id] = session
    return session


def get_session(session_id: str) -> Optional[PipelineSession]:
    return _sessions.get(session_id)


def update_step(session_id: str, step: StepName, result: StepResult) -> Optional[PipelineSession]:
    session = _sessions.get(session_id)
    if not session:
        return None
    session.steps[step.value] = result
    return session


def advance_to_next_step(session_id: str) -> Optional[PipelineSession]:
    """Move current_step to the next enabled step."""
    session = _sessions.get(session_id)
    if not session or not session.current_step:
        return session

    step_order = list(StepName)
    current_idx = step_order.index(session.current_step)

    for i in range(current_idx + 1, len(step_order)):
        next_step = step_order[i]
        if session.steps_enabled.get(next_step.value, True):
            session.current_step = next_step
            return session

    # No more steps
    session.current_step = None
    return session


def update_step_prompt(session_id: str, prompt_override: str) -> Optional[PipelineSession]:
    """Update the session prompt for re-running steps."""
    session = _sessions.get(session_id)
    if session:
        session.prompt = prompt_override
    return session


def list_sessions() -> list[PipelineSession]:
    return list(_sessions.values())


def _random_seed() -> int:
    import random
    return random.randint(0, 2**32 - 1)
