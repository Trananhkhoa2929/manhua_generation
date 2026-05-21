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
    start_order: int = 1,
    start_page: int = 1,
    start_panel_on_page: int = 1,
    total_beats: int | None = None,
    is_last_chunk: bool = False,
    previous_chunk_panels: list[dict[str, Any]] | None = None,
) -> str:
    beats_yaml = yaml.safe_dump({"beats": beats}, allow_unicode=True, sort_keys=False, width=120)

    chapter_id = "ch01"
    if beats and isinstance(beats, list) and len(beats) > 0:
        chapter_id = beats[0].get("chapter_id", "ch01")

    start_panel_id = f"{chapter_id}_p{start_order:03d}"

    # --- Build CHUNK CONTEXT block ---
    chunk_beat_ids = [b.get("beat_id", "?") for b in beats if isinstance(b, dict)]
    chunk_context_lines = [
        "=== CHUNK CONTEXT ===",
        f"Chunk chứa {len(beats)} beats: {', '.join(chunk_beat_ids)}",
    ]
    if total_beats is not None:
        chunk_context_lines.append(f"Tổng toàn chapter: {total_beats} beats.")

    chunk_context_lines.extend([
        f"start_order: {start_order}",
        f"start_panel_id: {start_panel_id}",
        f"start_page: {start_page}",
        f"start_panel_on_page: {start_panel_on_page}",
    ])

    if start_order > 1:
        chunk_context_lines.append(
            f"Đây là chunk tiếp nối. Panel đầu tiên phải có order={start_order}, panel_id={start_panel_id}."
        )

    if is_last_chunk:
        chunk_context_lines.append(
            "ĐÂY LÀ CHUNK CUỐI CÙNG CỦA CHAPTER. "
            "Panel cuối cùng trong output PHẢI có panel_role.primary=closing_panel hoặc "
            "panel_role.secondary chứa closing_panel, và geometry.size_weight >= 4."
        )
    else:
        chunk_context_lines.append(
            "Đây KHÔNG phải chunk cuối. Không cần closing_panel."
        )

    chunk_context = "\n".join(chunk_context_lines)

    previous_panels_section = ""
    if previous_chunk_panels:
        previous_panels_yaml = yaml.safe_dump({"panels": previous_chunk_panels}, allow_unicode=True, sort_keys=False, width=120)
        previous_panels_section = f"""

=== CONTEXT: PANELS GENERATED IN THE PREVIOUS CHUNK ===
Dưới đây là danh sách YAML đầy đủ các panels đã được tạo ra từ chunk trước đó.
Hãy dùng các panel này làm mẫu/tham chiếu để đảm bảo:
1. Nhất quán về mô tả ngoại hình nhân vật (characters), bối cảnh (environment), góc máy (camera).
2. Thứ tự trang (page_number) và order tiếp nối hoàn hảo.
3. Liên kết logic phân cảnh giữa panel cuối cùng của chunk trước và panel đầu tiên của chunk hiện tại.
KHÔNG tạo lại các panel này, chỉ dùng chúng làm ngữ cảnh (context) để tiếp tục tạo ra các panel tiếp theo cho các beats hiện tại:

{previous_panels_yaml}"""

    return f"""{chunk_context}

=== SYSTEM PROMPT ===

{system_prompt}

=== BEAT TO PANEL RULES ===

{rules_text}

=== PANEL OUTPUT SCHEMA ===

{schema_text}{previous_panels_section}

=== BEATS TO CONVERT INTO PANELS ===

{beats_yaml}"""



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


def normalize_chunk_panels(chunk_panels: list[dict[str, Any]], start_order: int) -> list[dict[str, Any]]:
    id_map = {}
    for index, panel in enumerate(chunk_panels):
        if not isinstance(panel, dict):
            continue
        old_id = panel.get("panel_id")
        chapter_id = str(panel.get("chapter_id") or "ch01")
        new_id = f"{chapter_id}_p{(start_order + index):03d}"
        if old_id:
            id_map[old_id] = new_id

    normalized = []
    for index, panel in enumerate(chunk_panels):
        if not isinstance(panel, dict):
            raise ValueError(f"Panel must be an object")

        missing = REQUIRED_PANEL_FIELDS - set(panel)
        if missing:
            raise ValueError(f"Panel missing fields: {sorted(missing)}")

        panel_dict = {field: panel[field] for field in REQUIRED_PANEL_FIELD_ORDER}
        chapter_id = str(panel_dict.get("chapter_id") or "ch01")
        panel_dict["panel_id"] = f"{chapter_id}_p{(start_order + index):03d}"
        panel_dict["order"] = start_order + index

        # Translate internal references:
        # 1. geometry.inset_parent_panel_id
        geom = panel_dict.get("geometry")
        if isinstance(geom, dict):
            parent_id = geom.get("inset_parent_panel_id")
            if parent_id in id_map:
                geom["inset_parent_panel_id"] = id_map[parent_id]

        # 2. generation_params.dependency_seed_from
        igen = panel_dict.get("image_gen")
        if isinstance(igen, dict):
            gparams = igen.get("generation_params")
            if isinstance(gparams, dict):
                seed_from = gparams.get("dependency_seed_from")
                if seed_from in id_map:
                    gparams["dependency_seed_from"] = id_map[seed_from]

            # 3. generation_dependency_order.must_generate_after
            gdep = igen.get("generation_dependency_order")
            if isinstance(gdep, dict):
                must_after = gdep.get("must_generate_after")
                if isinstance(must_after, list):
                    gdep["must_generate_after"] = [id_map.get(pid, pid) for pid in must_after]

        normalized.append(panel_dict)
        
    return normalized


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
    start_order: int = 1,
    start_page: int = 1,
    start_panel_on_page: int = 1,
    total_beats: int | None = None,
    is_last_chunk: bool = False,
    previous_chunk_panels: list[dict[str, Any]] | None = None,
) -> str:
    prompt_text = build_prompt(
        system_prompt,
        rules_text,
        schema_text,
        beats,
        start_order=start_order,
        start_page=start_page,
        start_panel_on_page=start_panel_on_page,
        total_beats=total_beats,
        is_last_chunk=is_last_chunk,
        previous_chunk_panels=previous_chunk_panels,
    )
    output_text = send_prompt_to_web_ui(
        prompt_text,
        cdp_url=cdp_url,
        page_url=page_url,
        timeout_ms=timeout_ms,
        webui_app=webui_app,
    )
    raw_output_path.write_text(output_text, encoding="utf-8")
    print(f"OK Raw output saved to: {raw_output_path}")
    return output_text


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
    parser.add_argument(
        "--start-chunk",
        type=int,
        default=1,
        help="Resume from this chunk number (1-based). Skips earlier chunks.",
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
    raw_output_path = input_path.parent / f"{output_stem}_step4_panels_raw.txt"

    beats = load_beats(input_path)
    system_prompt = load_panel_prompt(api_dir)
    rules_text = (api_dir / "BEAT_TO_PANEL_RULES.md").read_text(encoding="utf-8")
    schema_text = (api_dir / "CALL_1_SCHEMA.yaml").read_text(encoding="utf-8")

    chunk_size = 5
    chunks = [beats[i : i + chunk_size] for i in range(0, len(beats), chunk_size)]
    total_beats = len(beats)
    total_chunks = len(chunks)
    print(f"Loaded {total_beats} beats. Processing in {total_chunks} chunks of {chunk_size} beats each...")

    previous_chunk_panels = None
    last_panel_id_of_previous_chunk = None

    # Estimate start_order/start_page for skipped chunks (rough: ~3 panels per beat)
    start_order = 1 + (args.start_chunk - 1) * chunk_size * 3
    start_page = 1 + (args.start_chunk - 1) * 3

    if args.start_chunk > 1:
        print(f"Resuming from chunk {args.start_chunk} (skipping chunks 1-{args.start_chunk - 1})")
        repaired_prev_path = input_path.parent / f"{output_stem}_step4_panels_chunk_{args.start_chunk - 1}_repaired.yaml"
        if repaired_prev_path.exists():
            print(f"Loading previous chunk {args.start_chunk - 1} panels from {repaired_prev_path.name}...")
            try:
                loaded_data = yaml.safe_load(repaired_prev_path.read_text(encoding="utf-8"))
                if isinstance(loaded_data, dict) and "panels" in loaded_data:
                    previous_chunk_panels = loaded_data["panels"]
                    if previous_chunk_panels:
                        last_panel = previous_chunk_panels[-1]
                        start_order = last_panel.get("order", 0) + 1
                        start_page = last_panel.get("page_number", 1) + 1
                        last_panel_id_of_previous_chunk = last_panel.get("panel_id")
                        print(f"Loaded {len(previous_chunk_panels)} panels. Next start_order={start_order}, start_page={start_page}")
            except Exception as e:
                print(f"WARNING: Could not parse previous chunk repaired file: {e}")

    for chunk_idx, chunk in enumerate(chunks):
        chunk_num = chunk_idx + 1
        is_last_chunk = (chunk_idx == total_chunks - 1)

        if chunk_num < args.start_chunk:
            continue

        print(f"\n--- Chunk {chunk_num}/{total_chunks} ({len(chunk)} beats) {'[LAST]' if is_last_chunk else ''} ---")
        chunk_raw_path = input_path.parent / f"{output_stem}_step4_panels_raw_chunk_{chunk_num}"
        # Ensure it has .txt extension
        if not str(chunk_raw_path).endswith(".txt"):
            chunk_raw_path = Path(str(chunk_raw_path) + ".txt")

        try:
            output_text = run_webui(
                beats=chunk,
                system_prompt=system_prompt,
                rules_text=rules_text,
                schema_text=schema_text,
                raw_output_path=chunk_raw_path,
                webui_app=args.webui_app,
                cdp_url=args.webui_cdp_url,
                page_url=args.webui_url,
                timeout_ms=args.webui_timeout_ms,
                start_order=start_order,
                start_page=start_page,
                start_panel_on_page=1,
                total_beats=total_beats,
                is_last_chunk=is_last_chunk,
                previous_chunk_panels=previous_chunk_panels,
            )

            # Repair/Parse immediately
            from api_panel.repair_webui_panel_output import parse_chunk_content, normalize_combined_panels
            print(f"Parsing and repairing Chunk {chunk_num} output immediately...")
            chunk_panels_raw = parse_chunk_content(output_text, chunk_num)
            if not chunk_panels_raw:
                print(f"WARNING: No panels parsed from Chunk {chunk_num} raw output!")
                chunk_panels_repaired = []
            else:
                chunk_panels_repaired = normalize_combined_panels(
                    [chunk_panels_raw],
                    start_order=start_order,
                    start_page=start_page,
                    previous_panel_id=last_panel_id_of_previous_chunk,
                )
                print(f"Successfully repaired {len(chunk_panels_repaired)} panels for Chunk {chunk_num}")

            # Save the repaired chunk panels to its own yaml file
            chunk_repaired_path = input_path.parent / f"{output_stem}_step4_panels_chunk_{chunk_num}_repaired.yaml"
            chunk_repaired_path.write_text(
                yaml.safe_dump({"panels": chunk_panels_repaired}, allow_unicode=True, sort_keys=False, width=120),
                encoding="utf-8"
            )

            # Update loop state for next chunk
            if chunk_panels_repaired:
                previous_chunk_panels = chunk_panels_repaired
                last_panel = chunk_panels_repaired[-1]
                start_order = last_panel.get("order", 0) + 1
                start_page = last_panel.get("page_number", 1) + 1
                last_panel_id_of_previous_chunk = last_panel.get("panel_id")
            else:
                previous_chunk_panels = None
                last_panel_id_of_previous_chunk = None
                start_order += chunk_size * 3
                start_page += 3

        except Exception as exc:
            print(f"ERROR Chunk {chunk_num} failed: {exc}")
            print(f"You can resume later with: --start-chunk {chunk_num}")
            raise

    # Combine all raw chunk files
    print(f"\nCombining all raw chunk files...")
    combined_parts = []
    for i in range(1, total_chunks + 1):
        chunk_file = input_path.parent / f"{output_stem}_step4_panels_raw_chunk_{i}.txt"
        if chunk_file.exists():
            content = chunk_file.read_text(encoding="utf-8")
            combined_parts.append(f"=== CHUNK {i} RAW OUTPUT ===\n{content}\n")
        else:
            combined_parts.append(f"=== CHUNK {i} RAW OUTPUT ===\n[NOT FOUND]\n")

    raw_output_path.write_text("\n".join(combined_parts), encoding="utf-8")
    print(f"OK All done. Combined raw output: {raw_output_path}")

    # Combine all repaired chunk files into final unified panels.yaml
    print(f"\nCombining all repaired chunk files into unified YAML...")
    all_repaired_panels = []
    for i in range(1, total_chunks + 1):
        chunk_repaired_file = input_path.parent / f"{output_stem}_step4_panels_chunk_{i}_repaired.yaml"
        if chunk_repaired_file.exists():
            try:
                content = yaml.safe_load(chunk_repaired_file.read_text(encoding="utf-8"))
                if isinstance(content, dict) and "panels" in content:
                    all_repaired_panels.extend(content["panels"])
            except Exception as e:
                print(f"WARNING: Could not parse repaired chunk file {chunk_repaired_file.name}: {e}")
        else:
            print(f"WARNING: Repaired chunk file {chunk_repaired_file.name} not found.")

    # Set consecutive previous_panel_id / next_panel_id globally across all combined panels
    n_total = len(all_repaired_panels)
    for idx, panel in enumerate(all_repaired_panels):
        cont = panel.get("continuity")
        if isinstance(cont, dict):
            cont["previous_panel_id"] = all_repaired_panels[idx - 1]["panel_id"] if idx > 0 else None
            cont["next_panel_id"] = all_repaired_panels[idx + 1]["panel_id"] if idx + 1 < n_total else None

    final_yaml_path = input_path.parent / f"{output_stem}_step4_panels.yaml"
    final_yaml_path.write_text(
        yaml.safe_dump({"panels": all_repaired_panels}, allow_unicode=True, sort_keys=False, width=120),
        encoding="utf-8"
    )
    print(f"OK Repaired final unified panels saved to: {final_yaml_path}")


if __name__ == "__main__":
    main()
