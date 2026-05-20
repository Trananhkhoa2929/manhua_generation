#!/usr/bin/env python3
"""
Merge over-segmented Call 1 boundaries into balanced manhua visual beats.

Use after repair_webui_raw_output.py if the LLM cuts too mechanically.
The script preserves exact source text by concatenating neighboring segment text
and rewrites ids sequentially.
"""

import argparse
import json
import re
from pathlib import Path


DEFAULT_TARGET_MAX = 45
DEFAULT_TARGET_MIN = 35
DEFAULT_MIN_WORDS = 20
DEFAULT_SOFT_MAX_WORDS = 95


def word_count(text: str) -> int:
    return len(re.findall(r"\S+", text))


def sentence_count(text: str) -> int:
    stripped = text.strip()
    if not stripped:
        return 0
    return max(1, len(re.findall(r"[.!?…]+(?:[\"”’']|\))*\s*|[。！？]+", stripped)))


def is_dialogue_or_reveal(text: str) -> bool:
    stripped = text.strip()
    if not stripped:
        return False
    if stripped.startswith('"') and stripped.endswith('"'):
        return True
    strong_markers = ["!", "?", "sống lại", "Giáp đẳng", "Bính đẳng"]
    return any(marker in stripped for marker in strong_markers)


def is_bridge_or_rhetorical(text: str) -> bool:
    stripped = text.strip()
    words = word_count(stripped)
    if words <= 12:
        return True
    bridge_markers = (
        "Dường như",
        "Ngộ nhỡ",
        "Chẳng qua",
        "Hơn nữa",
        "Còn có",
        "Có lẽ",
        "Vừa nghĩ",
        "Nghĩ vậy",
        "Suy tư",
        "Về phần",
        "Ha ha",
        "Vận mệnh",
        "Hận sao",
        "Phẫn hận",
        "Đây là",
        "Có điều",
        "Lâu ngày",
    )
    return words < 20 and stripped.startswith(bridge_markers)


def load_segments(path: Path) -> list[dict[str, str]]:
    segments = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(segments, list):
        raise ValueError("Input must be a JSON array")
    for index, seg in enumerate(segments, start=1):
        if set(seg.keys()) != {"id", "text_vi"}:
            raise ValueError(f"Segment #{index} must contain only id + text_vi")
    return segments


def renumber_segments(segments: list[dict[str, str]]) -> list[dict[str, str]]:
    if not segments:
        return []
    match = re.match(r"(ch\d{2})_seg_\d{2}", segments[0]["id"])
    chapter_id = match.group(1) if match else "ch01"
    return [
        {"id": f"{chapter_id}_seg_{index:02d}", "text_vi": seg["text_vi"]}
        for index, seg in enumerate(segments, start=1)
    ]


def merge_pair(segments: list[dict[str, str]], index: int) -> None:
    segments[index]["text_vi"] += segments[index + 1]["text_vi"]
    del segments[index + 1]


def score_merge_candidate(left: str, right: str) -> tuple[int, int]:
    combined_words = word_count(left + right)
    left_words = word_count(left)
    right_words = word_count(right)
    score = 0
    if left_words < DEFAULT_MIN_WORDS:
        score += 5
    if right_words < DEFAULT_MIN_WORDS:
        score += 4
    if is_bridge_or_rhetorical(left):
        score += 4
    if is_bridge_or_rhetorical(right):
        score += 3
    if combined_words <= DEFAULT_SOFT_MAX_WORDS:
        score += 3
    if is_dialogue_or_reveal(left) and left_words >= 15:
        score -= 2
    if is_dialogue_or_reveal(right) and right_words >= 15:
        score -= 2
    return score, -combined_words


def merge_short_segments(
    segments: list[dict[str, str]],
    min_words: int,
    soft_max_words: int,
) -> list[dict[str, str]]:
    segments = [dict(seg) for seg in segments]
    index = 0
    while index < len(segments):
        current_words = word_count(segments[index]["text_vi"])
        current_text = segments[index]["text_vi"]
        must_merge = (
            current_words < min_words
            and not (is_dialogue_or_reveal(current_text) and current_words >= 15)
        )
        bridge_merge = is_bridge_or_rhetorical(current_text)

        if not (must_merge or bridge_merge):
            index += 1
            continue

        candidates: list[tuple[tuple[int, int], int]] = []
        if index > 0:
            prev_words = word_count(segments[index - 1]["text_vi"])
            if prev_words + current_words <= soft_max_words:
                candidates.append(
                    (score_merge_candidate(segments[index - 1]["text_vi"], current_text), index - 1)
                )
        if index + 1 < len(segments):
            next_words = word_count(segments[index + 1]["text_vi"])
            if current_words + next_words <= soft_max_words:
                candidates.append(
                    (score_merge_candidate(current_text, segments[index + 1]["text_vi"]), index)
                )

        if candidates:
            _, merge_index = max(candidates, key=lambda item: item[0])
            merge_pair(segments, merge_index)
            index = max(0, merge_index - 1)
        else:
            index += 1

    return segments


def merge_to_target(
    segments: list[dict[str, str]],
    target_max: int,
    soft_max_words: int,
) -> list[dict[str, str]]:
    segments = [dict(seg) for seg in segments]
    while len(segments) > target_max:
        best_index = None
        best_score = None
        for index in range(len(segments) - 1):
            left = segments[index]["text_vi"]
            right = segments[index + 1]["text_vi"]
            combined_words = word_count(left + right)
            if combined_words > soft_max_words:
                continue
            score = score_merge_candidate(left, right)
            if best_score is None or score > best_score:
                best_score = score
                best_index = index

        if best_index is None:
            break
        merge_pair(segments, best_index)

    return segments


def validate_against_source(segments: list[dict[str, str]], source_path: Path | None) -> None:
    if not source_path:
        return
    source = source_path.read_text(encoding="utf-8")
    combined = "".join(seg["text_vi"] for seg in segments)
    if combined != source:
        raise ValueError("Merged segments do not reconstruct source text exactly")


def main() -> None:
    parser = argparse.ArgumentParser(description="Merge over-segmented Call 1 boundaries")
    parser.add_argument("input", help="Input repaired boundaries JSON")
    parser.add_argument("--output", help="Output JSON path. Defaults to overwriting input.")
    parser.add_argument("--source", help="Original source text path for exact reconstruction validation")
    parser.add_argument("--target-min", type=int, default=DEFAULT_TARGET_MIN)
    parser.add_argument("--target-max", type=int, default=DEFAULT_TARGET_MAX)
    parser.add_argument("--min-words", type=int, default=DEFAULT_MIN_WORDS)
    parser.add_argument("--soft-max-words", type=int, default=DEFAULT_SOFT_MAX_WORDS)
    args = parser.parse_args()

    input_path = Path(args.input)
    output_path = Path(args.output) if args.output else input_path
    source_path = Path(args.source) if args.source else None

    segments = load_segments(input_path)
    before = len(segments)
    merged = merge_short_segments(segments, args.min_words, args.soft_max_words)
    merged = merge_to_target(merged, args.target_max, args.soft_max_words)
    merged = renumber_segments(merged)
    validate_against_source(merged, source_path)

    output_path.write_text(
        json.dumps(merged, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    counts = [word_count(seg["text_vi"]) for seg in merged]
    short_count = sum(1 for count in counts if count < args.min_words)
    print(f"OK merged {before} -> {len(merged)} segments")
    print(f"OK short segments under {args.min_words} words: {short_count}")
    print(f"OK word range: {min(counts)}-{max(counts)}")
    print(f"OK output saved to: {output_path}")


if __name__ == "__main__":
    main()
