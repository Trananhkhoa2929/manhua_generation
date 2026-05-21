#!/usr/bin/env python
# -*- coding: utf-8 -*-

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

import yaml


HEADER_ALIASES = {
    "subject": "Subject",
    "subject_block": "Subject",
    "character": "Subject",
    "characters": "Subject",
    "nhan vat": "Subject",
    "environment": "Environment",
    "environment_block": "Environment",
    "moi truong": "Environment",
    "lighting": "Lighting",
    "lighting_block": "Lighting",
    "chi tiet": "Lighting",
    "camera": "Camera",
    "shot": "Camera",
    "shot_block": "Camera",
    "goc may": "Camera",
    "style": "Style",
    "style_block": "Style",
    "quality": "Style",
    "quality_block": "Style",
}


def clean_console_text(text: str) -> str:
    return text.encode("ascii", errors="backslashreplace").decode("ascii")


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def _norm_key(value: str) -> str:
    value = str(value or "").strip().lower()
    value = re.sub(r"[_\-]+", " ", value)
    value = re.sub(r"\s+", " ", value)
    return value


def _word_pattern(term: str) -> str:
    escaped = re.escape(term.strip())
    escaped = escaped.replace(r"\ ", r"[\s\-]*")
    return rf"(?<![\w]){escaped}(?![\w])"


def _strip_lora_tags(text: str) -> str:
    return re.sub(r"<?lora:[a-zA-Z0-9_.\-/\\]+:[0-9.]+>?", "", text, flags=re.IGNORECASE)


def strip_repeated_header_prefix(text: str) -> str:
    """Remove duplicated block prefixes from a block body."""
    if not text:
        return ""
    header_group = "|".join(re.escape(k) for k in sorted(HEADER_ALIASES, key=len, reverse=True))
    pattern = re.compile(rf"^\s*(?:{header_group})\s*:\s*", re.IGNORECASE)
    previous = None
    while text != previous:
        previous = text
        text = pattern.sub("", text)
    return text.strip()


def clean_prompt_text(text: str) -> str:
    text = _strip_lora_tags(text or "")
    text = strip_repeated_header_prefix(text)
    text = re.sub(r",\s*,+", ",", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip().strip(",").strip()


class CharacterMemory:
    def __init__(self, data: dict[str, Any] | None = None):
        self.characters: list[dict[str, Any]] = []
        self.alias_to_prompt: list[tuple[re.Pattern[str], str]] = []
        self.name_patterns: list[tuple[re.Pattern[str], dict[str, Any]]] = []
        if data:
            self.load_data(data)

    @classmethod
    def from_path(cls, path: str | os.PathLike[str] | None) -> "CharacterMemory":
        if not path:
            return cls()
        path_obj = Path(path)
        if not path_obj.exists():
            return cls()
        data = yaml.safe_load(path_obj.read_text(encoding="utf-8")) or {}
        return cls(data)

    def load_data(self, data: dict[str, Any]) -> None:
        raw_chars = data.get("characters", data)
        if isinstance(raw_chars, dict):
            items = []
            for char_key, char_data in raw_chars.items():
                if isinstance(char_data, dict):
                    merged = dict(char_data)
                    merged.setdefault("key", char_key)
                    items.append(merged)
            raw_chars = items

        if not isinstance(raw_chars, list):
            return

        by_key: dict[str, dict[str, Any]] = {}
        for char in raw_chars:
            if not isinstance(char, dict):
                continue
            key = str(char.get("key") or char.get("id") or char.get("prompt_name") or "").strip()
            if key:
                by_key[key] = char

        for char in raw_chars:
            if not isinstance(char, dict):
                continue
            resolved = self._resolve_character(char, by_key)
            prompt_name = str(resolved.get("prompt_name") or resolved.get("display_name") or resolved.get("key") or "").strip()
            if not prompt_name:
                continue
            resolved["prompt_name"] = prompt_name
            resolved["anchor"] = resolved.get("anchor") or self._build_anchor(resolved)
            if not resolved["anchor"]:
                continue
            self.characters.append(resolved)

        self.characters.sort(key=lambda c: len(str(c.get("prompt_name", ""))), reverse=True)

        alias_entries: list[tuple[str, str]] = []
        for char in self.characters:
            prompt_name = str(char["prompt_name"])
            aliases = set()
            aliases.add(prompt_name)
            aliases.update(str(v) for v in _as_list(char.get("display_name")) if v)
            aliases.update(str(v) for v in _as_list(char.get("character_ids")) if v)
            aliases.update(str(v) for v in _as_list(char.get("prompt_aliases")) if v)
            for alias in aliases:
                alias = alias.strip()
                if not alias:
                    continue
                alias_entries.append((alias, prompt_name))
                if " " in alias:
                    alias_entries.append((alias.replace(" ", ""), prompt_name))
                    alias_entries.append((alias.replace(" ", "-"), prompt_name))

        alias_entries.sort(key=lambda item: len(item[0]), reverse=True)
        self.alias_to_prompt = [
            (re.compile(_word_pattern(alias), re.IGNORECASE), prompt_name)
            for alias, prompt_name in alias_entries
            if _norm_key(alias) != _norm_key(prompt_name)
        ]
        self.name_patterns = [
            (re.compile(_word_pattern(str(char["prompt_name"])), re.IGNORECASE), char)
            for char in self.characters
        ]

    def _resolve_character(self, char: dict[str, Any], by_key: dict[str, dict[str, Any]]) -> dict[str, Any]:
        parent_key = char.get("inherits_from")
        if not parent_key or parent_key not in by_key:
            return dict(char)

        parent = dict(by_key[parent_key])
        merged = dict(parent)
        merged.update(char)
        for field in ("prompt_aliases", "character_ids", "display_name"):
            if field in parent and field not in char:
                merged.pop(field, None)

        timeline_override = char.get("timeline_override")
        if timeline_override and isinstance(parent.get("timeline"), dict):
            selected = parent["timeline"].get(timeline_override)
            if isinstance(selected, dict):
                merged["timeline"] = {timeline_override: selected}
                merged["_selected_timeline"] = timeline_override
        return merged

    def _build_anchor(self, char: dict[str, Any]) -> str:
        prompt_name = str(char.get("prompt_name") or "").strip()
        timeline = char.get("timeline")
        selected: dict[str, Any] = {}
        if isinstance(timeline, dict):
            preferred = char.get("_selected_timeline") or char.get("timeline_override") or "current"
            if isinstance(timeline.get(preferred), dict):
                selected = timeline[preferred]
            elif isinstance(timeline.get("default"), dict):
                selected = timeline["default"]
            elif timeline and all(not isinstance(v, dict) for v in timeline.values()):
                selected = timeline
            else:
                for value in timeline.values():
                    if isinstance(value, dict):
                        selected = value
                        break

        parts = [prompt_name]
        for key in ("age", "face", "hair", "outfit", "build", "expression_default"):
            value = selected.get(key)
            if value:
                parts.append(str(value).strip())
        visual_anchor = char.get("visual_anchor")
        if visual_anchor:
            parts.append(str(visual_anchor).strip())
        return ", ".join(part for part in parts if part)

    def has_characters(self) -> bool:
        return bool(self.characters)

    def normalize_aliases(self, text: str) -> str:
        if not text:
            return text
        for pattern, prompt_name in self.alias_to_prompt:
            text = pattern.sub(prompt_name, text)
        return text

    def inject_anchors(self, text: str) -> str:
        text = clean_prompt_text(self.normalize_aliases(text))
        if not self.characters or not text:
            return text

        non_default_age = self._has_non_default_age(text)
        for pattern, char in self.name_patterns:
            if not pattern.search(text):
                continue
            anchor = str(char.get("anchor") or "").strip()
            if not anchor:
                continue
            if self._anchor_already_present(text, anchor):
                continue
            if not self._anchor_age_matches_text(text, anchor):
                continue
            if non_default_age and self._is_current_timeline(char):
                continue
            text = re.sub(rf"\b\d+[- ]year[- ]old\s+{_word_pattern(str(char['prompt_name']))}", str(char["prompt_name"]), text, flags=re.IGNORECASE)
            text = pattern.sub(anchor, text, count=1)
        return clean_prompt_text(text)

    def _is_current_timeline(self, char: dict[str, Any]) -> bool:
        selected = str(char.get("_selected_timeline") or char.get("timeline_override") or "current").lower()
        return selected in {"current", "default", ""}

    def _default_ages(self) -> set[int]:
        ages = set()
        for char in self.characters:
            if not self._is_current_timeline(char):
                continue
            for age in re.findall(r"\b(\d+)[- ](?:year[- ]old|years[- ]old)\b", str(char.get("anchor", "")), re.IGNORECASE):
                ages.add(int(age))
        return ages or {15}

    def _has_non_default_age(self, text: str) -> bool:
        default_ages = self._default_ages()
        for age in re.findall(r"\b(\d+)[- ](?:year[- ]old|years[- ]old)\b", text, re.IGNORECASE):
            if int(age) not in default_ages:
                return True
        return False

    def _anchor_age_matches_text(self, text: str, anchor: str) -> bool:
        text_ages = {
            int(age)
            for age in re.findall(r"\b(\d+)[- ](?:year[- ]old|years[- ]old)\b", text, re.IGNORECASE)
        }
        if not text_ages:
            return True
        anchor_ages = {
            int(age)
            for age in re.findall(r"\b(\d+)[- ](?:year[- ]old|years[- ]old)\b", anchor, re.IGNORECASE)
        }
        if not anchor_ages:
            return True
        return bool(text_ages & anchor_ages)

    def _anchor_already_present(self, text: str, anchor: str) -> bool:
        pieces = [p.strip().lower() for p in anchor.split(",") if p.strip()]
        if len(pieces) <= 1:
            return False
        text_lower = text.lower()
        score = sum(1 for piece in pieces[1:4] if piece in text_lower)
        return score >= 2


def find_default_character_path(input_yaml: str | os.PathLike[str] | None = None) -> str | None:
    candidates: list[Path] = []
    if input_yaml:
        input_path = Path(input_yaml)
        candidates.extend([
            input_path.with_name("character_mention.yaml"),
            input_path.with_name("character_mentions.yaml"),
            input_path.parent.parent / "character_mention.yaml",
            input_path.parent.parent / "character_mentions.yaml",
            input_path.parent.parent / "character_cards.yaml",
        ])
    env_path = os.getenv("QWEN_CHARACTER_MENTION_YAML")
    if env_path:
        candidates.insert(0, Path(env_path))
    for candidate in candidates:
        if candidate.exists():
            return str(candidate)
    return None


def normalize_header(header: str) -> str:
    key = _norm_key(header)
    return HEADER_ALIASES.get(key, header[:1].upper() + header[1:] if header else header)


def summarize_previous_panel(panel: dict[str, Any] | None) -> str:
    if not panel:
        return ""

    parts = []
    panel_id = panel.get("panel_id")
    if panel_id:
        parts.append(f"previous panel {panel_id}")

    role = panel.get("panel_role", {}).get("primary")
    if role:
        parts.append(f"role {role}")

    continuity_action = panel.get("continuity", {}).get("changed_from_previous", {}).get("action")
    if continuity_action:
        parts.append(f"previous action: {continuity_action}")

    location = panel.get("environment", {}).get("location_name")
    if location:
        parts.append(f"location: {location}")

    camera = panel.get("camera", {})
    camera_bits = [camera.get("shot_size"), camera.get("angle"), camera.get("view_direction")]
    camera_bits = [str(v) for v in camera_bits if v]
    if camera_bits:
        parts.append(f"camera continuity: {', '.join(camera_bits[:3])}")

    char_bits = []
    for char in panel.get("characters", [])[:4]:
        cid = char.get("character_id") or ""
        position = char.get("position_in_panel") or ""
        visual = char.get("appearance", {}).get("visual_anchor") or ""
        bit = ", ".join(str(v) for v in (cid, position, visual) if v)
        if bit:
            char_bits.append(bit)
    if char_bits:
        parts.append(f"visible character state: {'; '.join(char_bits)}")

    summary = ". ".join(parts)
    summary = re.sub(r"\s+", " ", summary).strip()
    return summary[:900]


def append_previous_panel_context(prompt: str, previous_panel: dict[str, Any] | None) -> str:
    summary = summarize_previous_panel(previous_panel)
    if not summary:
        return prompt
    context = (
        "Continuity: keep only visual continuity from this text memory; do not recreate the previous panel. "
        f"{summary}. Current panel action and composition remain primary."
    )
    return f"{prompt}\n{context}"
