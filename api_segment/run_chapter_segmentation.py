#!/usr/bin/env python3
"""
Chapter Segmentation Wrapper — run from api_segment/ directory

Runs segmentation for any chapter file in output structure.
Files only output to chapter directory, no code files.

Usage from d:\Create_Image\api_segment\:
  python run_chapter_segmentation.py --chapter ..\output\co_chan_nhan\chuong_1\ch_1.txt --step 1
  python run_chapter_segmentation.py --chapter ..\output\co_chan_nhan\chuong_1\ch_1.txt --step 2

  # With specific provider
  python run_chapter_segmentation.py --chapter ..\output\co_chan_nhan\chuong_1\ch_1.txt --step 1 --provider anthropic
  python run_chapter_segmentation.py --chapter ..\output\co_chan_nhan\chuong_1\ch_1.txt --step 1 --provider webui
  python run_chapter_segmentation.py --chapter ..\output\co_chan_nhan\chuong_1\ch_1.txt --step 1 --provider webui-gemini
"""

import sys
import os
from pathlib import Path
import argparse
import subprocess


def main():
    parser = argparse.ArgumentParser(
        description="Run segmentation for a chapter (run from api_segment directory)"
    )
    parser.add_argument(
        "--chapter",
        required=True,
        help="Path to chapter file (relative or absolute, e.g., ..\output\co_chan_nhan\chuong_1\ch_1.txt)"
    )
    parser.add_argument(
        "--step",
        type=int,
        choices=[1, 2],
        required=True,
        help="Step to run: 1 (boundaries) or 2 (enrichment)"
    )
    parser.add_argument(
        "--provider",
        choices=["anthropic", "gemini", "nvidia", "webui", "webui-gemini"],
        default="gemini",
        help="LLM provider (default: gemini, use webui/webui-gemini for Chrome CDP)"
    )
    parser.add_argument(
        "--api-key",
        help="API key (defaults to env var)"
    )
    parser.add_argument(
        "--webui-cdp-url",
        default=None,
        help="Chrome CDP URL for --provider webui (default: http://localhost:9222)"
    )
    parser.add_argument(
        "--webui-url",
        default=None,
        help="Web LLM URL for --provider webui (defaults by --webui-app)"
    )
    parser.add_argument(
        "--webui-app",
        choices=["chatgpt", "gemini"],
        default=None,
        help="Web UI preset for selectors and default URL"
    )
    parser.add_argument(
        "--webui-timeout-ms",
        type=int,
        default=None,
        help="Timeout for web UI generation in milliseconds"
    )
    
    args = parser.parse_args()
    
    # Find run_segmentation.py (should be in same directory as this script)
    api_script = Path(__file__).parent / "run_segmentation.py"
    
    if not api_script.exists():
        print(f"❌ Error: Could not find run_segmentation.py")
        print(f"  Expected at: {api_script}")
        sys.exit(1)
    
    # Resolve input file (allow both absolute and relative paths)
    input_path = Path(args.chapter)
    if not input_path.is_absolute():
        # Try relative to current working directory
        input_path = Path.cwd() / input_path
    
    if not input_path.exists():
        print(f"❌ Error: Chapter file not found: {input_path}")
        print(f"  Looked for: {args.chapter}")
        sys.exit(1)
    
    # Run the segmentation script
    cmd = [
        sys.executable,
        str(api_script),
        "--input", str(input_path),
        "--step", str(args.step),
        "--provider", args.provider,
    ]
    
    if args.api_key:
        cmd.extend(["--api-key", args.api_key])
    if args.webui_cdp_url:
        cmd.extend(["--webui-cdp-url", args.webui_cdp_url])
    if args.webui_url:
        cmd.extend(["--webui-url", args.webui_url])
    if args.webui_app:
        cmd.extend(["--webui-app", args.webui_app])
    if args.webui_timeout_ms:
        cmd.extend(["--webui-timeout-ms", str(args.webui_timeout_ms)])
    
    print(f"Running from: {Path(__file__).parent}")
    print(f"Chapter: {input_path}")
    print(f"Step: {args.step} | Provider: {args.provider}\n")
    result = subprocess.run(cmd)
    sys.exit(result.returncode)


if __name__ == "__main__":
    main()
