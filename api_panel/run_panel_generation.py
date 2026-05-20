#!/usr/bin/env python3
"""
Panel Generation — Convert story beats into comic panels.

Usage:
  python run_panel_generation.py --input ch_1_step3_beats.yaml --provider webui-gemini

Output:
  - {basename}_step4_panels.yaml
  - {basename}_step4_panels_raw.txt for Web UI providers
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

import yaml


ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from api_segment.run_segmentation import (  # noqa: E402
    WEBUI_DEFAULT_APP,
    WEBUI_DEFAULT_CDP_URL,
    WEBUI_DEFAULT_TIMEOUT_MS,
    extract_json_from_response,
    load_env,
    send_prompt_to_web_ui,
)


REQUIRED_PANEL_FIELD_ORDER = [
    "panel_id",
    "order",
    "chapter_id",
    "page_number",
    "panel_number_on_page",
    "source_mapping",
    "panel_role",
    "geometry",
    "characters",
    "camera",
    "environment",
    "text_elements",
    "image_gen",
    "continuity",
    "studio_decision",
    "quality_notes",
    "notes",
]

REQUIRED_PANEL_FIELDS = set(REQUIRED_PANEL_FIELD_ORDER)


def extract_system_prompt(markdown: str, section_name: str = "SYSTEM PROMPT") -> str:
    heading_pattern = re.compile(
        rf"^(#{{1,6}})\s+{re.escape(section_name)}\s*$",
        re.MULTILINE,
    )
    heading_match = heading_pattern.search(markdown)
    if heading_match is None:
        raise ValueError(f"Section '{section_name}' not found")

    lines = markdown[heading_match.end():].splitlines(keepends=True)
    start_idx = 0
    while start_idx < len(lines) and not lines[start_idx].strip():
        start_idx += 1
    if start_idx >= len(lines):
        return ""

    opening_fence = re.match(r"^(`{3,}|~{3,})(.*)$", lines[start_idx].strip())
    if opening_fence:
        fence = opening_fence.group(1)
        fence_char = fence[0]
        fence_len = len(fence)
        closing_fence_pattern = re.compile(rf"^{re.escape(fence_char)}{{{fence_len},}}\s*$")
        content_lines = []
        for line in lines[start_idx + 1:]:
            if closing_fence_pattern.match(line.strip()):
                return "".join(content_lines).strip()
            content_lines.append(line)
        raise ValueError(f"Unclosed fenced block for section '{section_name}'")

    content_lines = []
    for line in lines[start_idx:]:
        if re.match(r"^#{1,6}\s+", line):
            break
        content_lines.append(line)
    return "".join(content_lines).strip()


def load_panel_prompt(api_dir: Path = Path(__file__).parent) -> str:
    prompt_path = api_dir / "CALL_1_PANEL_GENERATION.md"
    return extract_system_prompt(prompt_path.read_text(encoding="utf-8"))


def normalize_output_stem(input_path: Path) -> str:
    stem = input_path.stem
    for suffix in ("_step3_beats", "_beats"):
        if stem.endswith(suffix):
            return stem[: -len(suffix)]
    return stem


def load_beats(input_path: Path) -> list[dict[str, Any]]:
    loaded = yaml.safe_load(input_path.read_text(encoding="utf-8"))
    if isinstance(loaded, dict) and "beats" in loaded:
        loaded = loaded["beats"]
    if not isinstance(loaded, list):
        raise ValueError("Input must be a YAML list or an object with a beats list")
    return loaded


def build_prompt(
    system_prompt: str,
    rules_text: str,
    schema_text: str,
    beats: list[dict[str, Any]],
) -> str:
    beats_yaml = yaml.safe_dump({"beats": beats}, allow_unicode=True, sort_keys=False, width=120)
    return f"""
{system_prompt}

---

BEAT TO PANEL RULES:

{rules_text}

---

PANEL OUTPUT SCHEMA:

{schema_text}

---

BEATS TO CONVERT INTO PANELS:

{beats_yaml}
"""


def strip_markdown_fence(text: str) -> str:
    stripped = text.strip()
    fence_match = re.match(r"^```(?:yaml|yml|json)?\s*\n(.*)\n```\s*$", stripped, re.DOTALL)
    if fence_match:
        return fence_match.group(1).strip()
    return stripped


def coerce_panel_list(data: Any) -> list[dict[str, Any]]:
    if isinstance(data, dict) and "panels" in data:
        data = data["panels"]
    if not isinstance(data, list):
        raise ValueError("Panel output must be a list or an object with a panels list")
    return data


def extract_panels_from_response(output_text: str) -> list[dict[str, Any]]:
    cleaned = strip_markdown_fence(output_text)
    try:
        return coerce_panel_list(yaml.safe_load(cleaned))
    except yaml.YAMLError:
        json_str = extract_json_from_response(output_text)
        return coerce_panel_list(json.loads(json_str))


def validate_panels(panels: list[dict[str, Any]]) -> None:
    if not isinstance(panels, list):
        raise ValueError("Panel output must be a list")
    if not panels:
        raise ValueError("Panel output is empty")

    for index, panel in enumerate(panels, start=1):
        if not isinstance(panel, dict):
            raise ValueError(f"Panel #{index} must be an object")

        missing = REQUIRED_PANEL_FIELDS - set(panel)
        if missing:
            raise ValueError(f"Panel #{index} missing fields: {sorted(missing)}")

        chapter_id = str(panel.get("chapter_id", "ch01"))
        expected_id = f"{chapter_id}_p{index:03d}"
        if panel["panel_id"] != expected_id:
            raise ValueError(f"Panel #{index} id must be {expected_id}, got {panel['panel_id']}")
        if panel["order"] != index:
            raise ValueError(f"Panel {panel['panel_id']} order must be {index}")

        source_mapping = panel.get("source_mapping")
        if not isinstance(source_mapping, dict):
            raise ValueError(f"Panel {panel['panel_id']} source_mapping must be an object")
        if not source_mapping.get("beat_ids"):
            raise ValueError(f"Panel {panel['panel_id']} source_mapping.beat_ids cannot be empty")
        if not source_mapping.get("source_segment_ids"):
            raise ValueError(f"Panel {panel['panel_id']} source_mapping.source_segment_ids cannot be empty")


def run_webui(
    beats: list[dict[str, Any]],
    system_prompt: str,
    rules_text: str,
    schema_text: str,
    raw_output_path: Path,
    webui_app: str,
    cdp_url: str,
    page_url: str | None,
    timeout_ms: int,
) -> list[dict[str, Any]]:
    prompt_text = build_prompt(system_prompt, rules_text, schema_text, beats)
    output_text = send_prompt_to_web_ui(
        prompt_text,
        cdp_url=cdp_url,
        page_url=page_url,
        timeout_ms=timeout_ms,
        webui_app=webui_app,
    )
    raw_output_path.write_text(output_text, encoding="utf-8")
    panels = extract_panels_from_response(output_text)
    validate_panels(panels)
    return panels


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate comic panels from story beats")
    parser.add_argument("--input", required=True, help="Input *_step3_beats.yaml")
    parser.add_argument(
        "--provider",
        choices=["webui", "webui-gemini"],
        default="webui-gemini",
        help="Panel generation provider",
    )
    parser.add_argument(
        "--webui-cdp-url",
        default=os.getenv("WEBUI_CDP_URL", WEBUI_DEFAULT_CDP_URL),
        help="Chrome CDP URL",
    )
    parser.add_argument("--webui-url", default=None, help="Override Web UI URL")
    parser.add_argument(
        "--webui-app",
        choices=["chatgpt", "gemini"],
        default=os.getenv("WEBUI_APP", WEBUI_DEFAULT_APP),
    )
    parser.add_argument(
        "--webui-timeout-ms",
        type=int,
        default=int(os.getenv("WEBUI_TIMEOUT_MS", str(WEBUI_DEFAULT_TIMEOUT_MS))),
    )
    args = parser.parse_args()

    if args.provider == "webui-gemini":
        args.webui_app = "gemini"

    load_env()

    input_path = Path(args.input)
    if not input_path.is_absolute():
        input_path = Path.cwd() / input_path
    if not input_path.exists():
        print(f"ERROR Input file not found: {input_path}")
        sys.exit(1)

    api_dir = Path(__file__).parent
    output_stem = normalize_output_stem(input_path)
    output_path = input_path.parent / f"{output_stem}_step4_panels.yaml"
    raw_output_path = input_path.parent / f"{output_stem}_step4_panels_raw.txt"

    beats = load_beats(input_path)
    system_prompt = load_panel_prompt(api_dir)
    rules_text = (api_dir / "BEAT_TO_PANEL_RULES.md").read_text(encoding="utf-8")
    schema_text = (api_dir / "CALL_1_SCHEMA.yaml").read_text(encoding="utf-8")

    try:
        panels = run_webui(
            beats=beats,
            system_prompt=system_prompt,
            rules_text=rules_text,
            schema_text=schema_text,
            raw_output_path=raw_output_path,
            webui_app=args.webui_app,
            cdp_url=args.webui_cdp_url,
            page_url=args.webui_url,
            timeout_ms=args.webui_timeout_ms,
        )
    except Exception as exc:
        print(f"ERROR Panel generation failed: {exc}")
        raise

    output_path.write_text(
        yaml.safe_dump({"panels": panels}, allow_unicode=True, sort_keys=False, width=120),
        encoding="utf-8",
    )
    print(f"OK Generated {len(panels)} panels")
    print(f"OK Raw output saved to: {raw_output_path}")
    print(f"OK Output saved to: {output_path}")


if __name__ == "__main__":
    main()
