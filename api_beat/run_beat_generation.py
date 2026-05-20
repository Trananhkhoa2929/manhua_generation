#!/usr/bin/env python3
"""
Beat Generation — Convert enriched segments into story beats.

Usage:
  python run_beat_generation.py --input ch_1_step2_enriched.json --provider webui-gemini

Output:
  - {basename}_step3_beats.yaml
  - {basename}_step3_beats_raw.txt for Web UI providers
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
        closing_fence_pattern = re.compile(
            rf"^{re.escape(fence_char)}{{{fence_len},}}\s*$"
        )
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


def load_beat_prompt(api_dir: Path = Path(__file__).parent) -> str:
    prompt_path = api_dir / "CALL_1_BEAT_GENERATION.md"
    return extract_system_prompt(prompt_path.read_text(encoding="utf-8"))


def normalize_output_stem(input_path: Path) -> str:
    stem = input_path.stem
    for suffix in ("_step2_enriched", "_enriched"):
        if stem.endswith(suffix):
            return stem[: -len(suffix)]
    return stem


def build_prompt(system_prompt: str, schema_text: str, enriched_segments: list[dict[str, Any]]) -> str:
    user_content = json.dumps(enriched_segments, ensure_ascii=False, indent=2)
    return f"""
{system_prompt}

---

SCHEMA FOR OUTPUT:
{schema_text}

---

ENRICHED SEGMENTS TO CONVERT INTO BEATS:

{user_content}
"""


def extract_beats_from_response(output_text: str) -> list[dict[str, Any]]:
    try:
        loaded = yaml.safe_load(output_text)
    except yaml.YAMLError:
        json_str = extract_json_from_response(output_text)
        loaded = json.loads(json_str)

    if isinstance(loaded, dict) and "beats" in loaded:
        loaded = loaded["beats"]
    if not isinstance(loaded, list):
        raise ValueError("Beat output must be a YAML list or an object with a beats list")
    return loaded


def validate_beats(beats: list[dict[str, Any]]) -> None:
    required = {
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
    }
    if not isinstance(beats, list):
        raise ValueError("Beat output must be a list")
    for index, beat in enumerate(beats, start=1):
        missing = required - set(beat)
        if missing:
            raise ValueError(f"Beat #{index} missing fields: {sorted(missing)}")
        expected_id = f"b{index:03d}"
        if beat["beat_id"] != expected_id:
            raise ValueError(f"Beat #{index} id must be {expected_id}, got {beat['beat_id']}")
        if beat["order"] != index:
            raise ValueError(f"Beat {beat['beat_id']} order must be {index}")
        if not beat["source"].get("is_added") and not beat["source"].get("verbatim_text_vi"):
            raise ValueError(f"Beat {beat['beat_id']} needs source.verbatim_text_vi")
        if beat["source"].get("is_added") and not beat["source"].get("added_reason"):
            raise ValueError(f"Beat {beat['beat_id']} added beat needs added_reason")


def run_webui(
    enriched_segments: list[dict[str, Any]],
    system_prompt: str,
    schema_text: str,
    raw_output_path: Path,
    webui_app: str,
    cdp_url: str,
    page_url: str | None,
    timeout_ms: int,
) -> list[dict[str, Any]]:
    prompt_text = build_prompt(system_prompt, schema_text, enriched_segments)
    output_text = send_prompt_to_web_ui(
        prompt_text,
        cdp_url=cdp_url,
        page_url=page_url,
        timeout_ms=timeout_ms,
        webui_app=webui_app,
    )
    raw_output_path.write_text(output_text, encoding="utf-8")
    beats = extract_beats_from_response(output_text)
    validate_beats(beats)
    return beats


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate story beats from enriched segments")
    parser.add_argument("--input", required=True, help="Input *_step2_enriched.json")
    parser.add_argument(
        "--provider",
        choices=["webui", "webui-gemini"],
        default="webui-gemini",
        help="Beat generation provider",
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

    output_stem = normalize_output_stem(input_path)
    output_path = input_path.parent / f"{output_stem}_step3_beats.yaml"
    raw_output_path = input_path.parent / f"{output_stem}_step3_beats_raw.txt"

    enriched_segments = json.loads(input_path.read_text(encoding="utf-8"))
    system_prompt = load_beat_prompt()
    schema_path = Path(__file__).parent / "CALL_1_SCHEMA.yaml"
    schema_text = schema_path.read_text(encoding="utf-8")

    try:
        beats = run_webui(
            enriched_segments=enriched_segments,
            system_prompt=system_prompt,
            schema_text=schema_text,
            raw_output_path=raw_output_path,
            webui_app=args.webui_app,
            cdp_url=args.webui_cdp_url,
            page_url=args.webui_url,
            timeout_ms=args.webui_timeout_ms,
        )
    except Exception as exc:
        print(f"ERROR Beat generation failed: {exc}")
        raise

    output_path.write_text(
        yaml.safe_dump({"beats": beats}, allow_unicode=True, sort_keys=False, width=120),
        encoding="utf-8",
    )
    print(f"OK Generated {len(beats)} beats")
    print(f"OK Raw output saved to: {raw_output_path}")
    print(f"OK Output saved to: {output_path}")


if __name__ == "__main__":
    main()
