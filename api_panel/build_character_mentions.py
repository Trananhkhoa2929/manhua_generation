#!/usr/bin/env python
# -*- coding: utf-8 -*-

from __future__ import annotations

import argparse
import glob
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import yaml


def ascii_prompt_name(text: str) -> str:
    text = str(text or "").replace("Đ", "D").replace("đ", "d")
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = re.sub(r"[^A-Za-z0-9]+", " ", text).strip()
    return " ".join(part.capitalize() for part in text.split())


def key_for(text: str) -> str:
    name = ascii_prompt_name(text).lower()
    return re.sub(r"[^a-z0-9]+", "_", name).strip("_") or "unknown_character"


def walk(value: Any):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from walk(child)
    elif isinstance(value, list):
        for child in value:
            yield from walk(child)


def collect_character_mentions(data: Any) -> dict[str, dict[str, Any]]:
    collected: dict[str, dict[str, Any]] = {}

    for node in walk(data):
        cid = node.get("character_id")
        if not cid:
            continue

        cid = str(cid).strip()
        key = key_for(cid)
        item = collected.setdefault(
            key,
            {
                "display_name": cid,
                "character_ids": Counter(),
                "ages": Counter(),
                "faces": Counter(),
                "hair": Counter(),
                "outfits": Counter(),
                "visual_anchors": Counter(),
            },
        )
        item["character_ids"][cid] += 1

        appearance = node.get("appearance", {})
        if isinstance(appearance, dict):
            for source_key, target_key in (
                ("age_appearance", "ages"),
                ("face", "faces"),
                ("hair", "hair"),
                ("outfit", "outfits"),
                ("visual_anchor", "visual_anchors"),
            ):
                value = appearance.get(source_key)
                if value:
                    item[target_key][str(value).strip()] += 1

        visual_anchor = node.get("visual_anchor")
        if visual_anchor:
            item["visual_anchors"][str(visual_anchor).strip()] += 1

    return collected


def top(counter: Counter, limit: int = 1) -> list[str]:
    return [value for value, _ in counter.most_common(limit) if value]


def build_yaml(collected: dict[str, dict[str, Any]]) -> dict[str, Any]:
    characters: dict[str, Any] = {}
    for key, item in sorted(collected.items()):
        visual_candidates = top(item["visual_anchors"], 8)
        characters[key] = {
            "display_name": item["display_name"],
            "prompt_name": ascii_prompt_name(item["display_name"]),
            "character_ids": top(item["character_ids"], 20),
            "prompt_aliases": [],
            "timeline": {
                "current": {
                    "age": (top(item["ages"]) or [""])[0],
                    "face": (top(item["faces"]) or [""])[0],
                    "hair": (top(item["hair"]) or [""])[0],
                    "outfit": (top(item["outfits"]) or [""])[0],
                    "build": "",
                    "expression_default": "",
                }
            },
            "visual_anchor_candidates": visual_candidates,
            "negative_traits": "",
        }
    return {"characters": characters}


def main() -> None:
    parser = argparse.ArgumentParser(description="Build a character_mention.yaml skeleton by scanning beat/panel YAML files")
    parser.add_argument("--input-glob", action="append", default=None, help="Glob of YAML files to scan. Can be passed multiple times.")
    parser.add_argument("--output", default="output/character_mention.yaml", help="Output character mention YAML")
    parser.add_argument("--limit-files", type=int, default=100, help="Maximum files to scan after sorting")
    args = parser.parse_args()

    globs = args.input_glob or ["output/**/*.yaml"]
    files: list[Path] = []
    for pattern in globs:
        files.extend(Path(p) for p in glob.glob(pattern, recursive=True))
    files = sorted(dict.fromkeys(files))[: args.limit_files]

    collected: dict[str, dict[str, Any]] = {}
    for path in files:
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
        except Exception as exc:
            print(f"Skip {path}: {exc}")
            continue
        for key, item in collect_character_mentions(data).items():
            target = collected.setdefault(key, item)
            if target is item:
                continue
            for counter_key in ("character_ids", "ages", "faces", "hair", "outfits", "visual_anchors"):
                target[counter_key].update(item[counter_key])

    output_data = build_yaml(collected)
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        yaml.safe_dump(output_data, allow_unicode=True, sort_keys=False, width=120),
        encoding="utf-8",
    )
    print(f"Scanned {len(files)} YAML files")
    print(f"Wrote {len(output_data['characters'])} character entries to {output_path}")


if __name__ == "__main__":
    main()
