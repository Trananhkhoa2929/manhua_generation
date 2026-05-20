#!/usr/bin/env python3
"""
Repair Web UI raw beat output into canonical YAML.

This is intentionally conservative: it extracts the beat list, normalizes
beat_id/order/dialogue_id sequencing, and validates required top-level fields.
It does not invent missing beat content.
"""

import argparse
import json
import re
from pathlib import Path
from typing import Any

import yaml


REQUIRED_TOP_LEVEL = [
    "beat_id",
    "order",
    "chapter_id",
    "source",
    "beat_summary",
    "beat_type",
    "story_purpose",
    "narrative_mode",
    "characters",
    "location",
    "time",
    "conflict",
    "dialogue",
    "visual",
    "adaptation",
    "cluster",
    "notes",
]

OBJECT_LIST_START_KEYS = {"beat_id", "character_id", "dialogue_id", "target", "sfx_text"}


class FlatWebUIBeatParser:
    """Parse YAML-like Web UI output where indentation was stripped."""

    def __init__(self, lines: list[str]) -> None:
        self.lines = lines
        self.index = 0

    def current(self) -> str:
        if self.index >= len(self.lines):
            return ""
        return self.lines[self.index]

    def consume(self) -> str:
        line = self.current()
        self.index += 1
        return line

    def key_value(self, line: str) -> tuple[str, str]:
        normalized = strip_list_marker(line)
        if ":" not in normalized:
            raise ValueError(f"Expected key/value line, got: {line}")
        key, value = normalized.split(":", 1)
        return key.strip(), value.strip()

    def scalar_key(self, key: str) -> Any:
        actual_key, value = self.key_value(self.consume())
        if actual_key != key:
            raise ValueError(f"Expected key '{key}', got '{actual_key}'")
        return parse_scalar(value)

    def section(self, key: str) -> Any:
        actual_key, value = self.key_value(self.consume())
        if actual_key != key:
            raise ValueError(f"Expected section '{key}', got '{actual_key}'")
        return parse_scalar(value) if value else None

    def scalar_list(self, key: str) -> list[Any]:
        inline_value = self.section(key)
        if inline_value is None:
            items = []
            while self.current().startswith(("* ", "- ")):
                item = strip_list_marker(self.current())
                possible_key = item.split(":", 1)[0].strip()
                if possible_key in OBJECT_LIST_START_KEYS:
                    break
                self.consume()
                items.append(parse_scalar(item))
            return items
        if isinstance(inline_value, list):
            return inline_value
        if inline_value is None:
            return []
        return [inline_value]

    def character_list(self) -> list[dict[str, Any]]:
        inline_value = self.section("characters")
        if inline_value == []:
            return []

        characters = []
        while strip_list_marker(self.current()).startswith("character_id:"):
            character = {
                "character_id": self.scalar_key("character_id"),
                "role_in_beat": self.scalar_key("role_in_beat"),
                "visual_anchor": self.scalar_key("visual_anchor"),
                "goal": self.scalar_key("goal"),
                "emotion_start": self.scalar_key("emotion_start"),
                "emotion_end": self.scalar_key("emotion_end"),
                "visible_emotion": self.scalar_key("visible_emotion"),
                "hidden_emotion": self.scalar_key("hidden_emotion"),
                "action": self.scalar_key("action"),
                "body_language": self.scalar_key("body_language"),
            }
            characters.append(character)
        return characters

    def dialogue_list(self) -> list[dict[str, Any]]:
        inline_value = self.section("dialogue")
        if inline_value == []:
            return []

        dialogue = []
        while strip_list_marker(self.current()).startswith("dialogue_id:"):
            item = {
                "dialogue_id": self.scalar_key("dialogue_id"),
                "speaker": self.scalar_key("speaker"),
                "listener": self.scalar_list("listener"),
                "text": self.scalar_key("text"),
                "intent": self.scalar_key("intent"),
                "delivery": self.scalar_key("delivery"),
                "should_be_preserved": self.scalar_key("should_be_preserved"),
                "can_be_shortened": self.scalar_key("can_be_shortened"),
                "can_be_split": self.scalar_key("can_be_split"),
            }
            dialogue.append(item)
        return dialogue

    def shot_mapping_list(self) -> list[dict[str, Any]]:
        inline_value = self.section("shot_mapping")
        if inline_value == []:
            return []

        mappings = []
        while strip_list_marker(self.current()).startswith("target:"):
            mappings.append(
                {
                    "target": self.scalar_key("target"),
                    "shot_type": self.scalar_key("shot_type"),
                    "angle": self.scalar_key("angle"),
                }
            )
        return mappings

    def sfx_list(self) -> list[dict[str, Any]]:
        inline_value = self.section("sfx")
        if inline_value == []:
            return []

        effects = []
        while strip_list_marker(self.current()).startswith("sfx_text:"):
            effects.append(
                {
                    "sfx_text": self.scalar_key("sfx_text"),
                    "trigger_source": self.scalar_key("trigger_source"),
                    "visual_style": self.scalar_key("visual_style"),
                }
            )
        return effects

    def source(self) -> dict[str, Any]:
        self.section("source")
        return {
            "segment_ids": self.scalar_list("segment_ids"),
            "verbatim_text_vi": self.scalar_key("verbatim_text_vi"),
            "is_added": self.scalar_key("is_added"),
            "added_reason": self.scalar_key("added_reason"),
        }

    def beat_type(self) -> dict[str, Any]:
        self.section("beat_type")
        return {
            "primary": self.scalar_key("primary"),
            "secondary": self.scalar_list("secondary"),
        }

    def location(self) -> dict[str, Any]:
        self.section("location")
        return {
            "name": self.scalar_key("name"),
            "type": self.scalar_key("type"),
            "spatial_change": self.scalar_key("spatial_change"),
            "time_of_day": self.scalar_key("time_of_day"),
            "weather": self.scalar_key("weather"),
            "atmosphere": self.scalar_key("atmosphere"),
            "relevant_details": self.scalar_list("relevant_details"),
        }

    def time(self) -> dict[str, Any]:
        self.section("time")
        return {
            "current_time": self.scalar_key("current_time"),
            "duration": self.scalar_key("duration"),
            "pacing": self.scalar_key("pacing"),
            "is_flashback": self.scalar_key("is_flashback"),
        }

    def conflict(self) -> dict[str, Any]:
        self.section("conflict")
        return {
            "exists": self.scalar_key("exists"),
            "type": self.scalar_key("type"),
            "description": self.scalar_key("description"),
        }

    def visual(self) -> dict[str, Any]:
        self.section("visual")
        self.section("priority")
        return {
            "priority": {
                "must_show": self.scalar_list("must_show"),
                "should_show": self.scalar_list("should_show"),
                "optional_show": self.scalar_list("optional_show"),
            },
            "shot_mapping": self.shot_mapping_list(),
            "sfx": self.sfx_list(),
            "color_palette": self.scalar_key("color_palette"),
            "text_overlay_type": self.scalar_key("text_overlay_type"),
        }

    def adaptation(self) -> dict[str, Any]:
        self.section("adaptation")
        return {
            "needs_panel": self.scalar_key("needs_panel"),
            "likely_panel_count": self.scalar_key("likely_panel_count"),
            "panel_layout_hint": self.scalar_key("panel_layout_hint"),
            "can_merge_with_previous": self.scalar_key("can_merge_with_previous"),
            "can_merge_with_next": self.scalar_key("can_merge_with_next"),
            "merge_condition": self.scalar_key("merge_condition"),
            "reason": self.scalar_key("reason"),
        }

    def beat(self) -> dict[str, Any]:
        return {
            "beat_id": self.scalar_key("beat_id"),
            "order": self.scalar_key("order"),
            "chapter_id": self.scalar_key("chapter_id"),
            "source": self.source(),
            "beat_summary": self.scalar_key("beat_summary"),
            "beat_type": self.beat_type(),
            "story_purpose": self.scalar_key("story_purpose"),
            "narrative_mode": self.scalar_key("narrative_mode"),
            "characters": self.character_list(),
            "location": self.location(),
            "time": self.time(),
            "conflict": self.conflict(),
            "dialogue": self.dialogue_list(),
            "visual": self.visual(),
            "adaptation": self.adaptation(),
            "cluster": self.scalar_key("cluster"),
            "notes": self.scalar_key("notes"),
        }


def strip_list_marker(line: str) -> str:
    line = line.strip()
    if line.startswith(("* ", "- ")):
        return line[2:].strip()
    return line


def parse_scalar(value: str) -> Any:
    value = value.strip()
    if value == "":
        return None
    try:
        return yaml.safe_load(value)
    except yaml.YAMLError:
        pass

    lower_value = value.lower()
    if lower_value == "null":
        return None
    if lower_value == "true":
        return True
    if lower_value == "false":
        return False
    if re.fullmatch(r"-?\d+", value):
        return int(value)
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        return value[1:-1]
    return value


def parse_flat_webui_yaml(text: str) -> list[dict[str, Any]]:
    lines = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line in {"```", "```yaml"} or line == "beats:":
            continue
        lines.append(line)

    chunks: list[list[str]] = []
    current_chunk: list[str] = []
    for line in lines:
        if strip_list_marker(line).startswith("beat_id:"):
            if current_chunk:
                chunks.append(current_chunk)
            current_chunk = [line]
        elif current_chunk:
            current_chunk.append(line)
    if current_chunk:
        chunks.append(current_chunk)

    if not chunks:
        raise ValueError("No flat Web UI beat chunks found")

    beats = []
    for chunk in chunks:
        parser = FlatWebUIBeatParser(chunk)
        beats.append(parser.beat())
    return beats


def extract_json_array(text: str) -> str:
    start = text.find("[")
    if start == -1:
        raise ValueError("No JSON array found")

    bracket_count = 0
    in_string = False
    escape_next = False
    for index in range(start, len(text)):
        char = text[index]
        if escape_next:
            escape_next = False
            continue
        if char == "\\":
            escape_next = True
            continue
        if char == '"':
            in_string = not in_string
            continue
        if in_string:
            continue
        if char == "[":
            bracket_count += 1
        elif char == "]":
            bracket_count -= 1
            if bracket_count == 0:
                return text[start:index + 1]

    raise ValueError("Unclosed JSON array")


def extract_json_array_loose(text: str) -> str:
    start = text.find("[")
    end = text.rfind("]")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("No JSON/YAML beat list found")
    return text[start:end + 1]


def decode_jsonish_string(value: str) -> str:
    escapes = {
        '"': '"',
        "\\": "\\",
        "/": "/",
        "b": "\b",
        "f": "\f",
        "n": "\n",
        "r": "\r",
        "t": "\t",
    }
    chars: list[str] = []
    index = 0
    while index < len(value):
        char = value[index]
        if char != "\\" or index + 1 >= len(value):
            chars.append(char)
            index += 1
            continue

        next_char = value[index + 1]
        if next_char == "u" and index + 5 < len(value):
            hex_value = value[index + 2:index + 6]
            if re.fullmatch(r"[0-9a-fA-F]{4}", hex_value):
                chars.append(chr(int(hex_value, 16)))
                index += 6
                continue
        if next_char in escapes:
            chars.append(escapes[next_char])
            index += 2
            continue

        chars.append(char)
        chars.append(next_char)
        index += 2
    return "".join(chars)


def repair_string_before_key(jsonish: str, field_name: str, next_key: str) -> str:
    pattern = re.compile(
        rf'("{re.escape(field_name)}"\s*:\s*)"(.*?)"\s*,\s*"{re.escape(next_key)}"',
        re.DOTALL,
    )

    def replace(match: re.Match[str]) -> str:
        prefix = match.group(1)
        value = decode_jsonish_string(match.group(2))
        return f'{prefix}{json.dumps(value, ensure_ascii=False)},"{next_key}"'

    return pattern.sub(replace, jsonish)


def repair_jsonish_quotes(jsonish: str) -> str:
    # Web UIs often return JSON-like data where source/dialogue text starts with
    # Vietnamese quotation marks or ASCII quotes that are not escaped. Repair the
    # high-risk prose fields by anchoring them to the next schema key.
    repairs = [
        ("verbatim_text_vi", "is_added"),
        ("text", "intent"),
        ("beat_summary", "beat_type"),
        ("reason", "cluster"),
        ("notes", "beat_id"),
    ]
    repaired = jsonish
    for field_name, next_key in repairs:
        repaired = repair_string_before_key(repaired, field_name, next_key)
    return repaired


def default_output_path(raw_path: Path) -> Path:
    if raw_path.name.endswith("_raw.txt"):
        return raw_path.with_name(raw_path.name[:-8] + ".yaml")
    return raw_path.with_suffix(".yaml")


def coerce_beat_list(data: Any) -> list[dict[str, Any]]:
    if isinstance(data, dict) and "beats" in data:
        data = data["beats"]
    if not isinstance(data, list):
        raise ValueError("Beat output must be a list or an object with a beats list")
    return data


def parse_raw_beats(raw_text: str) -> list[dict[str, Any]]:
    if re.search(r"(?m)^\s*\*\s+beat_id\s*:", raw_text):
        return parse_flat_webui_yaml(raw_text)

    candidates = [raw_text]
    try:
        candidates.append(extract_json_array(raw_text))
    except ValueError:
        pass
    try:
        loose_array = extract_json_array_loose(raw_text)
        candidates.append(loose_array)
        candidates.append(repair_jsonish_quotes(loose_array))
    except ValueError:
        pass

    errors = []
    for candidate in candidates:
        for loader_name, loader in (("json", json.loads), ("yaml", yaml.safe_load)):
            try:
                return coerce_beat_list(loader(candidate))
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{loader_name}: {exc}")
    try:
        return parse_flat_webui_yaml(raw_text)
    except Exception as exc:  # noqa: BLE001
        errors.append(f"flat-webui-yaml: {exc}")

    raise ValueError("Could not parse raw beat output:\n" + "\n".join(errors[-4:]))


def normalize_beats(beats: list[dict[str, Any]]) -> list[dict[str, Any]]:
    dialogue_counter = 1
    normalized = []

    for index, beat in enumerate(beats, start=1):
        missing = [field for field in REQUIRED_TOP_LEVEL if field not in beat]
        if missing:
            raise ValueError(f"Beat #{index} missing fields: {missing}")

        beat = {field: beat[field] for field in REQUIRED_TOP_LEVEL}
        beat["beat_id"] = f"b{index:03d}"
        beat["order"] = index

        source = beat.get("source")
        if isinstance(source, dict):
            source["segment_ids"] = normalize_segment_ids(source.get("segment_ids", []))

        if not isinstance(beat["dialogue"], list):
            beat["dialogue"] = []
        for dialogue in beat["dialogue"]:
            if isinstance(dialogue, dict):
                dialogue["dialogue_id"] = f"dlg{dialogue_counter:03d}"
                dialogue_counter += 1

        if has_internal_dialogue(beat) and isinstance(beat.get("visual"), dict):
            if beat["visual"].get("text_overlay_type") == "speech_bubble":
                beat["visual"]["text_overlay_type"] = "thought_bubble"

        normalized.append(beat)

    return normalized


def normalize_segment_ids(segment_ids: Any) -> list[str]:
    if not isinstance(segment_ids, list):
        segment_ids = [segment_ids]

    normalized = []
    for segment_id in segment_ids:
        value = str(segment_id)
        match = re.search(r"(ch\d{2}_seg_\d{2})", value)
        normalized.append(match.group(1) if match else value)
    return normalized


def has_internal_dialogue(beat: dict[str, Any]) -> bool:
    dialogue = beat.get("dialogue")
    if not isinstance(dialogue, list):
        return False
    return any(isinstance(item, dict) and item.get("delivery") == "internal" for item in dialogue)


def main() -> None:
    parser = argparse.ArgumentParser(description="Repair Web UI raw beat output into YAML")
    parser.add_argument("raw_path", help="Path to *_step3_beats_raw.txt")
    parser.add_argument("--output", help="Output YAML path")
    args = parser.parse_args()

    raw_path = Path(args.raw_path)
    output_path = Path(args.output) if args.output else default_output_path(raw_path)
    raw_text = raw_path.read_text(encoding="utf-8")
    beats = parse_raw_beats(raw_text)
    beats = normalize_beats(beats)

    output_path.write_text(
        yaml.safe_dump({"beats": beats}, allow_unicode=True, sort_keys=False, width=120),
        encoding="utf-8",
    )

    print(f"OK Repaired {len(beats)} beats")
    print(f"OK Output saved to: {output_path}")


if __name__ == "__main__":
    main()
