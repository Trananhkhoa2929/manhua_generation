#!/usr/bin/env python3
"""
Repair Web UI enriched output into valid Call 2 JSON.

Use the already-canonical Call 1 boundaries JSON as source of truth for:
id, chapter_id, segment_index, text_vi, prev_segment_id, next_segment_id.
This fixes common browser LLM output where dialogue quotes inside text_vi are
not escaped, while preserving the model-generated enrichment attributes.
"""

import argparse
import json
import math
import re
from pathlib import Path
from typing import Any


FIELD_ORDER = [
    "id",
    "chapter_id",
    "segment_index",
    "text_vi",
    "word_count",
    "narrative_mode",
    "has_dialogue",
    "has_flashback",
    "has_inner_monologue",
    "focus_character",
    "characters_present",
    "pov",
    "location",
    "emotional_tone",
    "emotional_intensity",
    "tone_shift",
    "tone_start",
    "tone_end",
    "visual_complexity",
    "key_visual",
    "suggested_beat_count",
    "suggested_panel_count",
    "text_density",
    "prev_segment_id",
    "next_segment_id",
    "transition_in",
    "transition_out",
    "tags",
    "special_notes",
]

NARRATIVE_MODES = {
    "narration",
    "internal_monologue",
    "dialogue",
    "action",
    "flashback",
    "mixed",
}
POVS = {"first_person", "close_third", "omniscient"}
LOCATION_TYPES = {"interior", "exterior", "abstract"}
TIME_OF_DAY = {"dawn", "morning", "afternoon", "dusk", "night", "unknown"}
WEATHERS = {"clear", "rain", "snow", "storm", "unknown"}
EMOTIONAL_TONES = {
    "resolve",
    "melancholic",
    "cold_contempt",
    "rage",
    "grief",
    "tension",
    "awe",
    "pride",
    "warmth",
    "dread",
    "neutral_expository",
    "playful",
}
LOW_MED_HIGH = {"low", "medium", "high"}
TRANSITIONS = {
    "continuation",
    "cut",
    "flashback_enter",
    "flashback_exit",
    "scene_change",
    "character_enter",
    "time_skip",
}
CHARACTER_ROLES = {
    "protagonist",
    "antagonist",
    "supporting",
    "antagonist_background",
    "narrator_voice",
}


TEXT_VI_RE = re.compile(
    r'(?P<prefix>"id"\s*:\s*"(?P<id>[^"]+)"'
    r'(?:(?!\n\s*\{\s*"id"\s*:).)*?'
    r'"text_vi"\s*:\s*)'
    r'".*?"\s*,\s*"word_count"',
    re.DOTALL,
)


def infer_boundaries_path(raw_path: Path) -> Path:
    if "_step2_enriched_raw" in raw_path.name:
        return raw_path.with_name(raw_path.name.replace("_step2_enriched_raw.txt", "_step1_boundaries.json"))
    raise ValueError("Could not infer boundaries path. Pass --boundaries explicitly.")


def default_output_path(raw_path: Path) -> Path:
    if raw_path.name.endswith("_raw.txt"):
        return raw_path.with_name(raw_path.name[:-8] + ".json")
    return raw_path.with_suffix(".json")


def extract_array_like_text(raw_text: str) -> str:
    start = raw_text.find("[")
    end = raw_text.rfind("]")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("Could not find JSON array brackets in raw output")
    return raw_text[start:end + 1]


def load_boundaries(path: Path) -> list[dict[str, str]]:
    boundaries = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(boundaries, list):
        raise ValueError("Boundaries JSON must be an array")
    for index, seg in enumerate(boundaries, start=1):
        if set(seg.keys()) != {"id", "text_vi"}:
            raise ValueError(f"Boundary segment #{index} must contain only id + text_vi")
    return boundaries


def replace_text_vi_from_boundaries(
    array_like_text: str,
    boundaries_by_id: dict[str, str],
) -> str:
    seen: set[str] = set()

    def replacement(match: re.Match[str]) -> str:
        seg_id = match.group("id")
        if seg_id not in boundaries_by_id:
            raise ValueError(f"Raw output has unknown segment id: {seg_id}")
        seen.add(seg_id)
        return (
            match.group("prefix")
            + json.dumps(boundaries_by_id[seg_id], ensure_ascii=False)
            + ',\n"word_count"'
        )

    repaired = TEXT_VI_RE.sub(replacement, array_like_text)
    missing = sorted(set(boundaries_by_id) - seen)
    if missing:
        raise ValueError(f"Did not replace text_vi for segment ids: {missing}")
    return repaired


def normalize_word_count(text: str) -> int:
    return len(re.findall(r"\S+", text))


def clamp_int(value: int, minimum: int, maximum: int) -> int:
    return max(minimum, min(maximum, value))


def infer_beat_count(
    panel_count: int,
    word_count: int,
    narrative_mode: str,
    text_density: str,
    tone_shift: bool,
    has_dialogue: bool,
    has_flashback: bool,
) -> int:
    """Infer missing beat count while keeping the 1 beat ~= 1.5-2.5 panels ratio."""
    beat_count = math.ceil(panel_count / 2)

    if word_count >= 120 and panel_count >= 5:
        beat_count = max(beat_count, 3)
    if text_density == "high" and panel_count >= 5:
        beat_count = max(beat_count, 3)
    if narrative_mode in {"mixed", "flashback", "action"} and panel_count >= 4:
        beat_count = max(beat_count, 2)
    if (tone_shift or has_dialogue or has_flashback) and panel_count >= 4:
        beat_count = max(beat_count, 2)

    return clamp_int(min(beat_count, panel_count), 1, 6)


def normalize_character(character: Any) -> dict[str, str]:
    if isinstance(character, str):
        return {"name": character, "role": "supporting"}
    if not isinstance(character, dict):
        return {"name": "unknown", "role": "supporting"}

    name = character.get("name") or "unknown"
    role = character.get("role") or "supporting"
    if role not in CHARACTER_ROLES:
        role = "supporting"
    return {"name": str(name), "role": role}


def require_enum(value: Any, allowed: set[str], field_name: str, seg_id: str) -> str:
    if value not in allowed:
        raise ValueError(f"{seg_id}: invalid {field_name}: {value!r}")
    return value


def normalize_location(location: Any, seg_id: str) -> dict[str, Any]:
    if not isinstance(location, dict):
        location = {}

    normalized = {
        "name": str(location.get("name") or "unknown"),
        "type": location.get("type") or "abstract",
        "time_of_day": location.get("time_of_day") or "unknown",
        "weather": location.get("weather") or "unknown",
    }
    if location.get("atmosphere") is not None:
        normalized["atmosphere"] = str(location["atmosphere"])

    normalized["type"] = require_enum(normalized["type"], LOCATION_TYPES, "location.type", seg_id)
    normalized["time_of_day"] = require_enum(
        normalized["time_of_day"], TIME_OF_DAY, "location.time_of_day", seg_id
    )
    normalized["weather"] = require_enum(normalized["weather"], WEATHERS, "location.weather", seg_id)
    return normalized


def normalize_segment(
    raw_segment: dict[str, Any],
    boundary_segment: dict[str, str],
    index: int,
    total: int,
    all_ids: list[str],
) -> dict[str, Any]:
    seg_id = boundary_segment["id"]
    raw_segment = dict(raw_segment)
    text_vi = boundary_segment["text_vi"]

    normalized: dict[str, Any] = {}
    normalized["id"] = seg_id
    normalized["chapter_id"] = seg_id.split("_seg_", 1)[0]
    normalized["segment_index"] = index
    normalized["text_vi"] = text_vi
    normalized["word_count"] = normalize_word_count(text_vi)

    normalized["narrative_mode"] = require_enum(
        raw_segment.get("narrative_mode"),
        NARRATIVE_MODES,
        "narrative_mode",
        seg_id,
    )
    normalized["has_dialogue"] = bool(raw_segment.get("has_dialogue"))
    normalized["has_flashback"] = bool(raw_segment.get("has_flashback"))
    normalized["has_inner_monologue"] = bool(raw_segment.get("has_inner_monologue"))
    normalized["focus_character"] = str(raw_segment.get("focus_character") or "unknown")

    characters = raw_segment.get("characters_present")
    if not isinstance(characters, list):
        characters = []
    normalized["characters_present"] = [normalize_character(character) for character in characters]

    normalized["pov"] = require_enum(raw_segment.get("pov"), POVS, "pov", seg_id)
    normalized["location"] = normalize_location(raw_segment.get("location"), seg_id)

    normalized["emotional_tone"] = require_enum(
        raw_segment.get("emotional_tone"),
        EMOTIONAL_TONES,
        "emotional_tone",
        seg_id,
    )
    intensity = raw_segment.get("emotional_intensity")
    if not isinstance(intensity, int) or not 1 <= intensity <= 10:
        raise ValueError(f"{seg_id}: emotional_intensity must be integer 1-10")
    normalized["emotional_intensity"] = intensity

    normalized["tone_shift"] = bool(raw_segment.get("tone_shift"))
    normalized["tone_start"] = raw_segment.get("tone_start")
    normalized["tone_end"] = raw_segment.get("tone_end")
    normalized["visual_complexity"] = require_enum(
        raw_segment.get("visual_complexity"),
        LOW_MED_HIGH,
        "visual_complexity",
        seg_id,
    )
    normalized["key_visual"] = str(raw_segment.get("key_visual") or "")

    panel_count = raw_segment.get("suggested_panel_count")
    if not isinstance(panel_count, int):
        raise ValueError(f"{seg_id}: suggested_panel_count must be an integer")
    panel_count = clamp_int(panel_count, 2, 8)

    normalized["text_density"] = require_enum(
        raw_segment.get("text_density"),
        LOW_MED_HIGH,
        "text_density",
        seg_id,
    )

    beat_count = raw_segment.get("suggested_beat_count")
    if isinstance(beat_count, int):
        beat_count = clamp_int(beat_count, 1, 6)
    else:
        beat_count = infer_beat_count(
            panel_count=panel_count,
            word_count=normalized["word_count"],
            narrative_mode=normalized["narrative_mode"],
            text_density=normalized["text_density"],
            tone_shift=normalized["tone_shift"],
            has_dialogue=normalized["has_dialogue"],
            has_flashback=normalized["has_flashback"],
        )

    beat_count = min(beat_count, panel_count)
    if panel_count / beat_count > 2.5:
        beat_count = min(panel_count, max(beat_count, math.ceil(panel_count / 2.5)))
    normalized["suggested_beat_count"] = beat_count
    normalized["suggested_panel_count"] = panel_count

    normalized["prev_segment_id"] = None if index == 1 else all_ids[index - 2]
    normalized["next_segment_id"] = None if index == total else all_ids[index]

    transition_in = raw_segment.get("transition_in")
    transition_out = raw_segment.get("transition_out")
    if index == 1:
        normalized["transition_in"] = None
    else:
        normalized["transition_in"] = require_enum(transition_in, TRANSITIONS, "transition_in", seg_id)
    if index == total:
        normalized["transition_out"] = None
    else:
        normalized["transition_out"] = require_enum(transition_out, TRANSITIONS, "transition_out", seg_id)

    tags = raw_segment.get("tags")
    if not isinstance(tags, list):
        tags = []
    normalized["tags"] = [str(tag) for tag in tags]
    normalized["special_notes"] = raw_segment.get("special_notes")

    return {field: normalized.get(field) for field in FIELD_ORDER}


def repair_enriched_output(raw_path: Path, boundaries_path: Path) -> list[dict[str, Any]]:
    boundaries = load_boundaries(boundaries_path)
    boundaries_by_id = {seg["id"]: seg["text_vi"] for seg in boundaries}
    all_ids = [seg["id"] for seg in boundaries]

    raw_text = raw_path.read_text(encoding="utf-8")
    array_like = extract_array_like_text(raw_text)
    repaired_text = replace_text_vi_from_boundaries(array_like, boundaries_by_id)
    raw_segments = json.loads(repaired_text)

    if not isinstance(raw_segments, list):
        raise ValueError("Raw enriched output must be an array")
    if len(raw_segments) != len(boundaries):
        raise ValueError(
            f"Segment count mismatch: raw={len(raw_segments)} boundaries={len(boundaries)}"
        )

    raw_by_id = {seg.get("id"): seg for seg in raw_segments if isinstance(seg, dict)}
    missing = [seg_id for seg_id in all_ids if seg_id not in raw_by_id]
    if missing:
        raise ValueError(f"Missing raw enriched segments: {missing}")

    return [
        normalize_segment(raw_by_id[boundary["id"]], boundary, index, len(boundaries), all_ids)
        for index, boundary in enumerate(boundaries, start=1)
    ]


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Repair Web UI raw Call 2 enriched output into valid JSON"
    )
    parser.add_argument("raw_path", help="Path to *_step2_enriched_raw.txt")
    parser.add_argument(
        "--boundaries",
        help="Canonical Call 1 boundaries JSON. Defaults to sibling *_step1_boundaries.json.",
    )
    parser.add_argument("--output", help="Output JSON path")
    args = parser.parse_args()

    raw_path = Path(args.raw_path)
    boundaries_path = Path(args.boundaries) if args.boundaries else infer_boundaries_path(raw_path)
    output_path = Path(args.output) if args.output else default_output_path(raw_path)

    repaired = repair_enriched_output(raw_path, boundaries_path)
    output_path.write_text(
        json.dumps(repaired, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print(f"OK Repaired {len(repaired)} enriched segments")
    print(f"OK Boundaries source: {boundaries_path}")
    print(f"OK Output saved to: {output_path}")


if __name__ == "__main__":
    main()
