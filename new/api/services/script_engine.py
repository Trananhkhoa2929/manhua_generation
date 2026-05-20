"""
Script Engine Service — Converts Light Novel text into Panel Script JSON.

Uses Qwen2.5-7B-Instruct (via RunPod) as the "director" to decompose
narrative text into structured manga panels with camera angles, dialogue,
and SD-ready prompts.
"""

import json
import logging
import uuid
import re
from typing import Optional

from .gpu_dispatch import dispatch_gpu_job
from ..settings import settings
from ..schemas_manga import (
    PanelScript,
    Panel,
    SceneInfo,
    CameraInfo,
    CameraAngle,
    CharacterInFrame,
    DialogueLine,
    DialogueType,
    PanelLayout,
    CharacterEntity,
    LocationEntity,
    MangaStyle,
)

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────
# Style-specific prompt suffixes
# ─────────────────────────────────────────────

STYLE_SUFFIXES = {
    MangaStyle.MANHUA: "manhua style, vibrant colors, sharp ink lines, detailed shading, Chinese comic art",
    MangaStyle.MANGA: "manga style, black and white, screentone shading, Japanese comic art, high contrast",
    MangaStyle.WEBTOON: "webtoon style, full color, soft shading, Korean comic art, clean lines, digital painting",
}

STYLE_NEGATIVES = {
    MangaStyle.MANHUA: "photo, realistic, 3d render, blurry, western comic",
    MangaStyle.MANGA: "photo, realistic, 3d render, blurry, color, western comic",
    MangaStyle.WEBTOON: "photo, realistic, 3d render, blurry, black and white, sketchy",
}


# ─────────────────────────────────────────────
# System Prompt for LLM
# ─────────────────────────────────────────────

SCRIPT_SYSTEM_PROMPT = """You are a professional manga storyboard director.
Your job is to take a Light Novel chapter and decompose it into a structured panel script for manga production.

RULES:
1. Extract ALL named characters with detailed visual descriptions (hair color, eye color, body type, clothing)
2. Extract ALL locations with visual descriptions
3. Split the chapter into panels. Each panel is ONE visual moment (action, expression, or scene)
4. Assign appropriate camera angles for dramatic effect:
   - close_up: emotional moments, facial expressions
   - medium_shot: dialogue, character interactions
   - wide_shot: establishing shots, action scenes
   - bird_eye: crowds, large-scale events
   - low_angle: power/dominance moments
   - over_shoulder: conversations (shot-reverse-shot)
   - dutch_angle: tension, unease
5. Assign layout hints for page composition:
   - "wide": impactful moments, establishing shots
   - "half": standard panels
   - "tall": dramatic reveals, vertical action
   - "small": quick reaction shots
6. Mark sound effects (sfx) for action panels
7. Write SD prompts that are descriptive, visual, and style-appropriate
8. Keep dialogue faithful to the source but concise for speech bubbles

OUTPUT: Valid JSON only, no extra text. Schema:
{
  "chapter_id": "ch_XXX",
  "title": "Chapter title",
  "entities": {
    "characters": [{"id": "char_01", "name": "...", "description": "..."}],
    "locations": [{"id": "loc_01", "name": "...", "description": "..."}]
  },
  "panels": [
    {
      "panel_id": 1,
      "page": 1,
      "layout_hint": "wide|half|tall|small|third",
      "scene": {
        "location": "loc_01",
        "time_of_day": "day|evening|night|dawn|dusk",
        "weather": "clear|rain|snow|fog|storm",
        "mood": "tense|peaceful|chaotic|romantic|dark|neutral"
      },
      "camera": {
        "angle": "close_up|medium_shot|wide_shot|bird_eye|low_angle|over_shoulder|dutch_angle",
        "perspective": "eye_level|low|high|worm"
      },
      "characters_in_frame": [
        {"id": "char_01", "action": "standing", "expression": "neutral", "position": "center"}
      ],
      "dialogue": [
        {"speaker": "char_01", "text": "...", "type": "speech|thought|shout|whisper|caption|narrator|sfx"}
      ],
      "sfx": ["BANG!", "whoosh"]
    }
  ]
}"""


def _build_user_message(
    text: str,
    style: MangaStyle,
    panels_per_page: int,
    max_panels: int,
    language: str,
    existing_characters: list[CharacterEntity],
) -> str:
    """Build the user message for the LLM."""
    msg = f"""Convert this Light Novel excerpt into a manga panel script.

STYLE: {style.value}
LANGUAGE FOR DIALOGUE: {language}
TARGET: approximately {panels_per_page} panels per page, maximum {max_panels} panels total.
"""

    if existing_characters:
        msg += "\nPRE-DEFINED CHARACTERS (use these IDs and descriptions):\n"
        for char in existing_characters:
            msg += f"- {char.id}: {char.name} — {char.description}\n"
            if char.trigger_word:
                msg += f"  (trigger_word: {char.trigger_word})\n"

    msg += f"\n--- LIGHT NOVEL TEXT ---\n{text}\n--- END TEXT ---"
    return msg


def _extract_json_from_response(raw: str) -> dict:
    """Extract JSON from LLM response, handling markdown code blocks."""
    # Try direct parse first
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        pass

    # Try extracting from markdown code block
    patterns = [
        r'```json\s*(.*?)\s*```',
        r'```\s*(.*?)\s*```',
        r'\{.*\}',
    ]
    for pattern in patterns:
        match = re.search(pattern, raw, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(1) if '```' in pattern else match.group(0))
            except (json.JSONDecodeError, IndexError):
                continue

    raise ValueError(f"Could not extract valid JSON from LLM response. First 500 chars: {raw[:500]}")


def _inject_sd_prompts(script: PanelScript, style: MangaStyle) -> PanelScript:
    """
    Post-process: generate SD prompts for each panel if the LLM didn't provide them,
    and append style-specific suffixes.
    """
    style_suffix = STYLE_SUFFIXES.get(style, STYLE_SUFFIXES[MangaStyle.MANHUA])
    style_negative = STYLE_NEGATIVES.get(style, STYLE_NEGATIVES[MangaStyle.MANHUA])

    # Build character lookup from entities
    char_lookup: dict[str, CharacterEntity] = {}
    for c in script.entities.get("characters", []):
        if isinstance(c, dict):
            char_lookup[c.get("id", "")] = c
        elif isinstance(c, CharacterEntity):
            char_lookup[c.id] = c

    for panel in script.panels:
        if not panel.sd_prompt:
            # Auto-generate prompt from panel metadata
            parts = []

            # Scene context
            if panel.scene:
                loc_name = panel.scene.location
                parts.append(f"{panel.scene.mood} atmosphere")
                parts.append(f"{panel.scene.time_of_day}")
                if panel.scene.weather != "clear":
                    parts.append(panel.scene.weather)

            # Characters
            for cif in panel.characters_in_frame:
                char_info = char_lookup.get(cif.id, {})
                char_desc = char_info.get("description", "") if isinstance(char_info, dict) else getattr(char_info, "description", "")
                char_name = char_info.get("name", cif.id) if isinstance(char_info, dict) else getattr(char_info, "name", cif.id)
                parts.append(f"{char_name} {cif.action}, {cif.expression} expression")
                if char_desc:
                    parts.append(char_desc)

            # Camera
            camera_map = {
                CameraAngle.CLOSE_UP: "close-up shot, face detail",
                CameraAngle.MEDIUM_SHOT: "medium shot, upper body",
                CameraAngle.WIDE_SHOT: "wide shot, full scene",
                CameraAngle.BIRD_EYE: "bird's eye view, overhead",
                CameraAngle.LOW_ANGLE: "low angle shot, looking up",
                CameraAngle.OVER_SHOULDER: "over the shoulder shot",
                CameraAngle.DUTCH_ANGLE: "dutch angle, tilted frame",
            }
            angle = panel.camera.angle if isinstance(panel.camera.angle, CameraAngle) else CameraAngle(panel.camera.angle)
            parts.append(camera_map.get(angle, "medium shot"))

            panel.sd_prompt = ", ".join(parts)

        # Always append style suffix
        if style_suffix not in panel.sd_prompt:
            panel.sd_prompt = f"{panel.sd_prompt}, {style_suffix}"

        # Set negative prompt
        if not panel.sd_negative:
            panel.sd_negative = style_negative

    return script


def _assign_pages(script: PanelScript, panels_per_page: int) -> PanelScript:
    """Assign page numbers to panels if not already set by the LLM."""
    page = 1
    count_on_page = 0
    for panel in script.panels:
        panel.page = page
        count_on_page += 1
        if count_on_page >= panels_per_page:
            page += 1
            count_on_page = 0
    script.total_pages = page if count_on_page > 0 else page - 1
    return script


async def generate_panel_script(
    text: str,
    style: MangaStyle = MangaStyle.MANHUA,
    panels_per_page: int = 6,
    max_panels: int = 30,
    language: str = "vi",
    existing_characters: Optional[list[CharacterEntity]] = None,
    project_id: Optional[str] = None,
) -> tuple[PanelScript, str]:
    """
    Main entry point: Generate a Panel Script from Light Novel text.

    Returns:
        (PanelScript, raw_llm_output)
    """
    if existing_characters is None:
        existing_characters = []

    chapter_id = f"ch_{uuid.uuid4().hex[:8]}"

    user_message = _build_user_message(
        text=text,
        style=style,
        panels_per_page=panels_per_page,
        max_panels=max_panels,
        language=language,
        existing_characters=existing_characters,
    )

    # Dispatch to Qwen via RunPod
    payload = {
        "task": "enhance",  # Reuse the enhance task type for LLM calls
        "model": "qwen",
        "prompt": text[:200],  # Short summary for logging
        "system_instruction": SCRIPT_SYSTEM_PROMPT,
        "user_message": user_message,
        "max_tokens": 8000,
        "temperature": 0.7,
    }

    logger.info(f"Generating panel script for chapter {chapter_id}, text length={len(text)}")

    use_mock = settings.runpod_mock_mode
    if not use_mock:
        try:
            result = await dispatch_gpu_job(payload)

            # The Qwen worker returns enhanced_prompts with the LLM output
            # We need to handle this: the output might be in different fields
            raw_str = ""
            if "enhanced_prompts" in result:
                ep = result["enhanced_prompts"]
                # Check if the LLM wrote the full JSON into one of the fields
                raw_str = ep.get("generate", "") or ep.get("refine", "")
            elif "text" in result:
                raw_str = result["text"]
            elif "output" in result:
                raw_str = result["output"]
            else:
                raw_str = json.dumps(result, ensure_ascii=False)

            raw = _extract_json_from_response(raw_str)
        except Exception as e:
            logger.warning(f"RunPod dispatch failed, falling back to mock: {e}")
            use_mock = True

    if use_mock:
        # Return mock data for development / when RunPod is unavailable
        raw = _mock_panel_script(text, style, chapter_id, max_panels)
        raw_str = json.dumps(raw, ensure_ascii=False)

    # Validate and build PanelScript
    raw.setdefault("chapter_id", chapter_id)
    raw.setdefault("style", style.value)

    # Parse entities
    entities = raw.get("entities", {"characters": [], "locations": []})

    # Parse panels and enforce max_panels
    panels = []
    raw_panels = raw.get("panels", [])[:max_panels]
    for p in raw_panels:
        try:
            # Handle camera angle enum
            if "camera" in p and "angle" in p["camera"]:
                angle_val = p["camera"]["angle"]
                if angle_val not in [e.value for e in CameraAngle]:
                    p["camera"]["angle"] = "medium_shot"

            # Handle layout hint enum
            if "layout_hint" in p:
                if p["layout_hint"] not in [e.value for e in PanelLayout]:
                    p["layout_hint"] = "half"

            # Handle dialogue type enum
            for d in p.get("dialogue", []):
                if "type" in d and d["type"] not in [e.value for e in DialogueType]:
                    d["type"] = "speech"

            panel = Panel(**p)
            panels.append(panel)
        except Exception as e:
            logger.warning(f"Failed to parse panel {p.get('panel_id', '?')}: {e}")
            continue

    script = PanelScript(
        chapter_id=raw.get("chapter_id", chapter_id),
        title=raw.get("title", "Untitled Chapter"),
        entities=entities,
        panels=panels,
        style=style,
    )

    # Post-process
    script = _inject_sd_prompts(script, style)
    script = _assign_pages(script, panels_per_page)

    logger.info(f"Panel script generated: {len(script.panels)} panels, {script.total_pages} pages")
    return script, raw_str


def _mock_panel_script(text: str, style: MangaStyle, chapter_id: str, max_panels: int = 12) -> dict:
    """Generate a mock panel script for development/testing."""
    # Extract first few sentences for mock content
    sentences = [s.strip() for s in text.split('.') if s.strip()][:6]
    if not sentences:
        sentences = ["A mysterious figure appears in the darkness."]

    return {
        "chapter_id": chapter_id,
        "title": "Mock Chapter",
        "entities": {
            "characters": [
                {"id": "char_01", "name": "Protagonist", "description": "young man with dark hair, brown eyes, white shirt, determined gaze"},
                {"id": "char_02", "name": "Heroine", "description": "young woman with long black hair, blue eyes, elegant dress"},
            ],
            "locations": [
                {"id": "loc_01", "name": "City Street", "description": "busy urban street at dusk, neon lights, modern buildings"},
                {"id": "loc_02", "name": "Coffee Shop", "description": "cozy interior, warm lighting, wooden furniture, steaming cups"},
            ],
        },
        "panels": [
            {
                "panel_id": i + 1,
                "page": (i // 6) + 1,
                "layout_hint": ["wide", "half", "half", "tall", "half", "small"][i % 6],
                "scene": {
                    "location": "loc_01" if i % 2 == 0 else "loc_02",
                    "time_of_day": "evening",
                    "weather": "clear",
                    "mood": "neutral",
                },
                "camera": {
                    "angle": ["wide_shot", "medium_shot", "close_up", "medium_shot", "over_shoulder", "close_up"][i % 6],
                    "perspective": "eye_level",
                },
                "characters_in_frame": [
                    {"id": "char_01", "action": "walking", "expression": "determined", "position": "center"},
                ] if i % 3 != 2 else [
                    {"id": "char_01", "action": "talking", "expression": "surprised", "position": "left"},
                    {"id": "char_02", "action": "smiling", "expression": "gentle", "position": "right"},
                ],
                "dialogue": [
                    {"speaker": "char_01", "text": sentences[i] if i < len(sentences) else "...", "type": "speech"},
                ] if i % 2 == 0 else [
                    {"speaker": "narrator", "text": sentences[i] if i < len(sentences) else "The story continues...", "type": "narrator"},
                ],
                "sfx": ["whoosh"] if i == 3 else [],
            }
            for i in range(min(max_panels, max(6, len(sentences) * 2)))
        ][:max_panels],
    }
