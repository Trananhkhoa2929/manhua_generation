#!/usr/bin/env python3
"""
Chapter Panel Wrapper — run from api_panel/ directory or repo root.

Usage:
  python run_chapter_panels.py --input ..\output\co_chan_nhan\chuong_1\ch_1_step3_beats.yaml --provider webui-gemini
"""

import argparse
import subprocess
import sys
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description="Run panel generation for a chapter")
    parser.add_argument("--input", required=True, help="Path to *_step3_beats.yaml")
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

    script = Path(__file__).parent / "run_panel_generation.py"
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

    print(f"Running panel generation: {input_path}")
    print(f"Provider: {args.provider}")
    result = subprocess.run(cmd)
    sys.exit(result.returncode)


if __name__ == "__main__":
    main()
