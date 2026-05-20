#!/usr/bin/env python3
"""
Repair Web UI JSON-like output into valid JSON.

The browser UI may return segment objects where dialogue quotes inside text_vi
are not escaped, so the raw text is readable but not valid JSON.
"""

import argparse
import json
import re
from pathlib import Path


SEGMENT_RE = re.compile(
    r'\{\s*"id"\s*:\s*"(?P<id>[^"]+)"\s*,\s*"text_vi"\s*:\s*"(?P<text>.*?)"\s*\}',
    re.DOTALL,
)


def decode_jsonish_escapes(text: str) -> str:
    """Decode common JSON escapes without requiring inner quotes to be escaped."""
    result: list[str] = []
    i = 0
    while i < len(text):
        char = text[i]
        if char != "\\" or i + 1 >= len(text):
            result.append(char)
            i += 1
            continue

        nxt = text[i + 1]
        if nxt == "n":
            result.append("\n")
            i += 2
        elif nxt == "r":
            result.append("\r")
            i += 2
        elif nxt == "t":
            result.append("\t")
            i += 2
        elif nxt == "b":
            result.append("\b")
            i += 2
        elif nxt == "f":
            result.append("\f")
            i += 2
        elif nxt in {'"', "\\", "/"}:
            result.append(nxt)
            i += 2
        elif nxt == "u" and i + 5 < len(text):
            hex_value = text[i + 2:i + 6]
            try:
                result.append(chr(int(hex_value, 16)))
                i += 6
            except ValueError:
                result.append(char)
                i += 1
        else:
            result.append(char)
            i += 1

    return "".join(result)


def default_output_path(raw_path: Path) -> Path:
    if raw_path.name.endswith("_raw.txt"):
        return raw_path.with_name(raw_path.name[:-8] + ".json")
    return raw_path.with_suffix(".json")


def infer_source_path(raw_path: Path) -> Path | None:
    if "_step" not in raw_path.name:
        return None
    source_name = raw_path.name.split("_step", 1)[0] + ".txt"
    source_path = raw_path.with_name(source_name)
    return source_path if source_path.exists() else None


def repair_raw_output(raw_text: str) -> list[dict[str, str]]:
    segments = []
    for match in SEGMENT_RE.finditer(raw_text):
        segments.append(
            {
                "id": match.group("id"),
                "text_vi": decode_jsonish_escapes(match.group("text")),
            }
        )

    if not segments:
        raise ValueError("No segment objects found in raw output")

    return segments


def align_segments_to_source(
    segments: list[dict[str, str]],
    source_text: str,
) -> tuple[list[dict[str, str]], int]:
    aligned = [{"id": seg["id"], "text_vi": seg["text_vi"]} for seg in segments]
    pos = 0
    gap_count = 0

    for index, seg in enumerate(aligned):
        text = seg["text_vi"]
        found_at = source_text.find(text, pos)
        if found_at == -1:
            raise ValueError(f"Segment text not found in source: {seg['id']}")

        if found_at > pos:
            gap = source_text[pos:found_at]
            gap_count += 1
            if index == 0:
                seg["text_vi"] = gap + seg["text_vi"]
            else:
                aligned[index - 1]["text_vi"] += gap

        pos = found_at + len(text)

    if pos < len(source_text):
        aligned[-1]["text_vi"] += source_text[pos:]
        gap_count += 1

    combined = "".join(seg["text_vi"] for seg in aligned)
    if combined != source_text:
        raise ValueError("Aligned segments do not reconstruct the source text exactly")

    return aligned, gap_count


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Repair Web UI raw segment output into valid JSON"
    )
    parser.add_argument("raw_path", help="Path to *_raw.txt returned by webui provider")
    parser.add_argument("--output", help="Output JSON path")
    parser.add_argument(
        "--source",
        help="Original chapter text path. If omitted, tries to infer ch_N.txt beside raw file.",
    )
    parser.add_argument(
        "--no-source-align",
        action="store_true",
        help="Do not align repaired segments back to the original source text.",
    )
    args = parser.parse_args()

    raw_path = Path(args.raw_path)
    output_path = Path(args.output) if args.output else default_output_path(raw_path)
    source_path = Path(args.source) if args.source else infer_source_path(raw_path)

    raw_text = raw_path.read_text(encoding="utf-8")
    segments = repair_raw_output(raw_text)
    gap_count = 0

    if source_path and not args.no_source_align:
        source_text = source_path.read_text(encoding="utf-8")
        segments, gap_count = align_segments_to_source(segments, source_text)

    output_path.write_text(
        json.dumps(segments, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print(f"OK Repaired {len(segments)} segments")
    if source_path and not args.no_source_align:
        print(f"OK Source aligned with {gap_count} recovered gaps: {source_path}")
    print(f"OK Output saved to: {output_path}")


if __name__ == "__main__":
    main()
