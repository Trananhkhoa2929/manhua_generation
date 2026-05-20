#!/usr/bin/env python3
"""
Chapter Beat Wrapper — run from api_beat/ directory or repo root.

Usage:
  python run_chapter_beats.py --input ..\output\co_chan_nhan\chuong_1\ch_1_step2_enriched.json --provider webui-gemini
"""

import argparse
import subprocess
import sys
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description="Run beat generation for a chapter")
    parser.add_argument("--input", required=True, help="Path to *_step2_enriched.json")
    parser.add_argument(
        "--provider",
        choices=["webui", "webui-gemini"],
        default="webui-gemini",
    )
    parser.add_argument("--webui-cdp-url", default=None)
    parser.add_argument("--webui-url", default=None)
    parser.add_argument("--webui-app", choices=["chatgpt", "gemini"], default=None)
    parser.add_argument("--webui-timeout-ms", type=int, default=None)
    args = parser.parse_args()

    script = Path(__file__).parent / "run_beat_generation.py"
    input_path = Path(args.input)
    if not input_path.is_absolute():
        input_path = Path.cwd() / input_path
    if not input_path.exists():
        print(f"ERROR Input file not found: {input_path}")
        sys.exit(1)

    cmd = [
        sys.executable,
        str(script),
        "--input",
        str(input_path),
        "--provider",
        args.provider,
    ]
    if args.webui_cdp_url:
        cmd.extend(["--webui-cdp-url", args.webui_cdp_url])
    if args.webui_url:
        cmd.extend(["--webui-url", args.webui_url])
    if args.webui_app:
        cmd.extend(["--webui-app", args.webui_app])
    if args.webui_timeout_ms:
        cmd.extend(["--webui-timeout-ms", str(args.webui_timeout_ms)])

    print(f"Running beat generation: {input_path}")
    print(f"Provider: {args.provider}")
    result = subprocess.run(cmd)
    sys.exit(result.returncode)


if __name__ == "__main__":
    main()
