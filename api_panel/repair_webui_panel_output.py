#!/usr/bin/env python3
"""
Repair Web UI raw panel output into canonical YAML.

This repair step expects the Web UI output to be valid YAML or JSON with a
top-level `panels` key, or a direct list of panel objects. It normalizes
panel_id/order sequencing and writes `{stem}_step4_panels.yaml`.
"""

import argparse
import json
import re
from pathlib import Path
from typing import Any

import yaml

from run_panel_generation import REQUIRED_PANEL_FIELD_ORDER, REQUIRED_PANEL_FIELDS, validate_panels


def default_output_path(raw_path: Path) -> Path:
    if raw_path.name.endswith("_raw.txt"):
        return raw_path.with_name(raw_path.name[:-8] + ".yaml")
    return raw_path.with_suffix(".yaml")


def strip_markdown_fence(text: str) -> str:
    stripped = text.strip()
    fence_match = re.match(r"^```(?:yaml|yml|json)?\s*\n(.*)\n```\s*$", stripped, re.DOTALL)
    if fence_match:
        return fence_match.group(1).strip()
    return stripped


def extract_json_array_or_object(text: str) -> str:
    starts = [pos for pos in (text.find("{"), text.find("[")) if pos != -1]
    if not starts:
        raise ValueError("No JSON object/array found")
    start = min(starts)
    opening = text[start]
    closing = "}" if opening == "{" else "]"

    depth = 0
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
        if char == opening:
            depth += 1
        elif char == closing:
            depth -= 1
            if depth == 0:
                return text[start:index + 1]
    raise ValueError("Unclosed JSON object/array")


def coerce_panel_list(data: Any) -> list[dict[str, Any]]:
    if isinstance(data, dict) and "panels" in data:
        data = data["panels"]
    if not isinstance(data, list):
        raise ValueError("Panel output must be a list or an object with a panels list")
    return data


def parse_raw_panels(raw_text: str) -> list[dict[str, Any]]:
    cleaned = strip_markdown_fence(raw_text)
    errors = []
    for loader_name, loader in (("yaml", yaml.safe_load), ("json", json.loads)):
        try:
            return coerce_panel_list(loader(cleaned))
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{loader_name}: {exc}")

    try:
        return coerce_panel_list(json.loads(extract_json_array_or_object(raw_text)))
    except Exception as exc:  # noqa: BLE001
        errors.append(f"json-extract: {exc}")

    raise ValueError("Could not parse raw panel output:\n" + "\n".join(errors[-4:]))


def normalize_panels(panels: list[dict[str, Any]]) -> list[dict[str, Any]]:
    normalized = []
    for index, panel in enumerate(panels, start=1):
        if not isinstance(panel, dict):
            raise ValueError(f"Panel #{index} must be an object")
        missing = REQUIRED_PANEL_FIELDS - set(panel)
        if missing:
            raise ValueError(f"Panel #{index} missing fields: {sorted(missing)}")

        panel = {field: panel[field] for field in REQUIRED_PANEL_FIELD_ORDER}
        chapter_id = str(panel.get("chapter_id") or "ch01")
        panel["panel_id"] = f"{chapter_id}_p{index:03d}"
        panel["order"] = index
        normalized.append(panel)

    for index, panel in enumerate(normalized):
        panel["continuity"]["previous_panel_id"] = normalized[index - 1]["panel_id"] if index > 0 else None
        panel["continuity"]["next_panel_id"] = normalized[index + 1]["panel_id"] if index + 1 < len(normalized) else None

    return normalized


def main() -> None:
    parser = argparse.ArgumentParser(description="Repair Web UI raw panel output into YAML")
    parser.add_argument("raw_path", help="Path to *_step4_panels_raw.txt")
    parser.add_argument("--output", help="Output YAML path")
    args = parser.parse_args()

    raw_path = Path(args.raw_path)
    output_path = Path(args.output) if args.output else default_output_path(raw_path)
    raw_text = raw_path.read_text(encoding="utf-8")
    panels = normalize_panels(parse_raw_panels(raw_text))
    validate_panels(panels)

    output_path.write_text(
        yaml.safe_dump({"panels": panels}, allow_unicode=True, sort_keys=False, width=120),
        encoding="utf-8",
    )

    print(f"OK Repaired {len(panels)} panels")
    print(f"OK Output saved to: {output_path}")


if __name__ == "__main__":
    main()
