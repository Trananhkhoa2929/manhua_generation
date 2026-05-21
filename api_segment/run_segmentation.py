#!/usr/bin/env python3
"""
Manhua Chapter Segmentation — Multi-Provider Support

Supports:
  - Anthropic (Claude 3.5 Sonnet) — Better quality + prefix caching
  - Google Gemini (Gemini Flash Latest) — Faster, cheaper, already have API key
  - NVIDIA (Kimi K2.6) — Best instruction following, new option
  - Web UI (ChatGPT/Gemini in Chrome via CDP port 9222)

Usage:
  # With Google Gemini (using existing GEMINI_API_KEY)
  python run_segmentation.py --input ch_1.txt --step 1 --provider gemini

  # With NVIDIA Kimi K2.6 (using NVIDIA_API_KEY)
  python run_segmentation.py --input ch_1.txt --step 1 --provider nvidia

  # With a web LLM UI in Chrome started with --remote-debugging-port=9222
  python run_segmentation.py --input ch_1.txt --step 1 --provider webui
  python run_segmentation.py --input ch_1.txt --step 1 --provider webui-gemini

  # With Anthropic (after adding ANTHROPIC_API_KEY to .env)
  python run_segmentation.py --input ch_1.txt --step 1 --provider anthropic

Output files are saved in the same directory as input:
  - {basename}_step1_boundaries.json (from Call 1)
  - {basename}_step2_enriched.json (from Call 2)
"""

import json
import os
import sys
import re
import time
from pathlib import Path
from typing import Optional
import argparse
from dotenv import load_dotenv


NVIDIA_KIMI_MAX_TOKENS = 65536
WEBUI_DEFAULT_CDP_URL = "http://localhost:9222"
WEBUI_DEFAULT_TIMEOUT_MS = 1200000
WEBUI_DEFAULT_APP = "chatgpt"
WEBUI_APP_PRESETS = {
    "chatgpt": {
        "url": "https://chatgpt.com",
        "prompt_selector": (
            "#prompt-textarea, textarea#prompt-textarea, "
            "div#prompt-textarea[contenteditable='true'], "
            "[contenteditable='true'][id='prompt-textarea']"
        ),
        "submit_selector": (
            "button[data-testid='send-button'], "
            "button[aria-label*='Send'], "
            "button[aria-label*='Gửi']"
        ),
        "response_selector": "[data-message-author-role='assistant']",
        "stop_selector": (
            "button[data-testid='stop-button'], "
            "button[aria-label*='Stop'], "
            "button[aria-label*='Dừng']"
        ),
    },
    "gemini": {
        "url": "https://gemini.google.com/app",
        "prompt_selector": (
            "div.ql-editor[contenteditable='true'], "
            "rich-textarea div[contenteditable='true'], "
            "[contenteditable='true'][aria-label*='Enter a prompt'], "
            "[contenteditable='true'][aria-label*='Nhập câu lệnh'], "
            "textarea"
        ),
        "submit_selector": (
            "button[aria-label*='Send message'], "
            "button[aria-label*='Send'], "
            "button[aria-label*='Gửi'], "
            "button[data-test-id*='send'], "
            "button.send-button"
        ),
        "response_selector": (
            "message-content.model-response-text, "
            "message-content, "
            ".model-response-text, "
            "[data-response-index], "
            ".markdown"
        ),
        "stop_selector": (
            "button[aria-label*='Stop'], "
            "button[aria-label*='Dừng'], "
            "button[aria-label*='Cancel']"
        ),
    },
}
WEBUI_DEFAULT_URL = WEBUI_APP_PRESETS[WEBUI_DEFAULT_APP]["url"]


def load_env():
    """Load environment variables from .env file."""
    env_path = Path(__file__).parent.parent / ".env"
    if env_path.exists():
        load_dotenv(env_path)
        print(f"✓ Loaded .env from {env_path}")
    else:
        print(f"⚠️  .env not found at {env_path}, using existing env vars")


def load_system_prompts(api_dir: Path = Path(__file__).parent) -> tuple[str, str]:
    """Load system prompts from markdown files."""
    call1_file = api_dir / "CALL_1_SEGMENT_BOUNDARY_DETECTION.md"
    call2_file = api_dir / "CALL_2_ATTRIBUTE_ENRICHMENT.md"
    
    if not call1_file.exists() or not call2_file.exists():
        raise FileNotFoundError(
            f"System prompt files not found in {api_dir}"
        )
    
    def extract_section(markdown: str, section_name: str) -> str:
        """Extract a markdown section, preferring a fenced block under the heading."""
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
    
    prompt1 = extract_section(call1_file.read_text(encoding="utf-8"), "SYSTEM PROMPT")
    prompt2 = extract_section(call2_file.read_text(encoding="utf-8"), "SYSTEM PROMPT")
    
    return prompt1, prompt2


def extract_json_from_response(text: str) -> str:
    """Extract JSON array from response (handles extra text, markdown fences)."""
    text = text.strip()
    
    # Find first opening bracket
    start = text.find("[")
    if start == -1:
        raise ValueError("No JSON array found in response")
    
    # Find matching closing bracket with proper nesting
    bracket_count = 0
    in_string = False
    escape_next = False
    end = -1
    
    for i in range(start, len(text)):
        char = text[i]
        
        if escape_next:
            escape_next = False
            continue
        
        if char == "\\":
            escape_next = True
            continue
        
        if char == '"' and not escape_next:
            in_string = not in_string
            continue
        
        if not in_string:
            if char == "[":
                bracket_count += 1
            elif char == "]":
                bracket_count -= 1
                if bracket_count == 0:
                    end = i + 1
                    break
    
    if end == -1:
        raise ValueError("Unmatched brackets in JSON response")
    
    return text[start:end]


def run_call_1_anthropic(
    chapter_text: str,
    system_prompt: str,
    api_key: str,
    verbose: bool = True
) -> list[dict]:
    """Call 1 with Anthropic Claude."""
    import anthropic
    
    if verbose:
        print("\n" + "=" * 60)
        print("STEP 1 — SEGMENT BOUNDARY DETECTION (Anthropic)")
        print("=" * 60)
        print(f"Input: {len(chapter_text)} characters")
    
    client = anthropic.Anthropic(api_key=api_key)
    
    response = client.messages.create(
        model="claude-3-5-sonnet-20241022",
        max_tokens=4096,
        system=[
            {
                "type": "text",
                "text": system_prompt,
                "cache_control": {"type": "ephemeral"}
            }
        ],
        messages=[
            {
                "role": "user",
                "content": chapter_text,
            }
        ],
    )
    
    output_text = response.content[0].text
    json_str = extract_json_from_response(output_text)
    segments = json.loads(json_str)
    
    # Validate
    for seg in segments:
        if "id" not in seg or "text_vi" not in seg:
            raise ValueError(f"Invalid segment: {seg}")
    
    if verbose:
        print(f"✓ Found {len(segments)} segments")
        print(f"  Input tokens: {response.usage.input_tokens}")
        print(f"  Output tokens: {response.usage.output_tokens}")
        for seg in segments[:3]:
            preview = seg["text_vi"][:80].replace("\n", " ")
            print(f"    - {seg['id']}: {preview}...")
    
    return segments


def run_call_1_gemini(
    chapter_text: str,
    system_prompt: str,
    api_key: str,
    verbose: bool = True
) -> list[dict]:
    """Call 1 with Google Gemini (using new google.genai package with JSON mode)."""
    try:
        import google.genai as genai
    except ImportError:
        print("❌ Error: google-genai not installed")
        print("   Run: pip install google-genai")
        sys.exit(1)
    
    if verbose:
        print("\n" + "=" * 60)
        print("STEP 1 — SEGMENT BOUNDARY DETECTION (Google Gemini)")
        print("=" * 60)
        print(f"Input: {len(chapter_text)} characters")
    
    # Configure with new client
    client = genai.Client(api_key=api_key)
    
    response = client.models.generate_content(
        model="gemini-flash-latest",
        contents=chapter_text,
        config=genai.types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=0.1,  # Very low for consistency
            response_mime_type="application/json",  # Force JSON output
        )
    )
    
    output_text = response.text
    
    # DEBUG: Print first 500 chars of response
    print(f"\n[DEBUG] Response (first 500 chars):\n{output_text[:500]}\n")
    
    json_str = extract_json_from_response(output_text)
    segments = json.loads(json_str)
    
    # Validate
    for seg in segments:
        if "id" not in seg or "text_vi" not in seg:
            raise ValueError(f"Invalid segment: {seg}")
    
    if verbose:
        print(f"✓ Found {len(segments)} segments")
        print(f"  Input characters: {len(chapter_text)}")
        print(f"  Output tokens (approx): {len(json_str.split())}")
        for seg in segments[:3]:
            preview = seg["text_vi"][:80].replace("\n", " ")
            print(f"    - {seg['id']}: {preview}...")
    
    return segments


def run_call_2_anthropic(
    segments: list[dict],
    system_prompt: str,
    api_key: str,
    verbose: bool = True
) -> list[dict]:
    """Call 2 with Anthropic Claude."""
    import anthropic
    
    if verbose:
        print("\n" + "=" * 60)
        print("STEP 2 — ATTRIBUTE ENRICHMENT (Anthropic)")
        print("=" * 60)
        print(f"Input: {len(segments)} segments")
    
    client = anthropic.Anthropic(api_key=api_key)
    
    response = client.messages.create(
        model="claude-3-5-sonnet-20241022",
        max_tokens=8192,
        system=[
            {
                "type": "text",
                "text": system_prompt,
                "cache_control": {"type": "ephemeral"}
            }
        ],
        messages=[
            {
                "role": "user",
                "content": json.dumps(segments, ensure_ascii=False, indent=2),
            }
        ],
    )
    
    output_text = response.content[0].text
    json_str = extract_json_from_response(output_text)
    enriched = json.loads(json_str)
    
    if verbose:
        print(f"✓ Enriched {len(enriched)} segments")
        print(f"  Input tokens: {response.usage.input_tokens}")
        print(f"  Output tokens: {response.usage.output_tokens}")
        print(f"  Total tokens: {response.usage.input_tokens + response.usage.output_tokens}")
        for seg in enriched[:3]:
            print(f"    - {seg['id']}: tone={seg.get('emotional_tone', '?')}, "
                  f"mode={seg.get('narrative_mode', '?')}")
    
    return enriched


def run_call_2_gemini(
    segments: list[dict],
    system_prompt: str,
    api_key: str,
    verbose: bool = True
) -> list[dict]:
    """Call 2 with Google Gemini (using new google.genai package with JSON mode)."""
    try:
        import google.genai as genai
    except ImportError:
        print("❌ Error: google-genai not installed")
        print("   Run: pip install google-genai")
        sys.exit(1)
    
    if verbose:
        print("\n" + "=" * 60)
        print("STEP 2 — ATTRIBUTE ENRICHMENT (Google Gemini)")
        print("=" * 60)
        print(f"Input: {len(segments)} segments")
    
    # Configure with new client
    client = genai.Client(api_key=api_key)
    
    user_content = json.dumps(segments, ensure_ascii=False, indent=2)
    
    response = client.models.generate_content(
        model="gemini-flash-latest",
        contents=user_content,
        config=genai.types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=0.1,  # Very low for consistency
            response_mime_type="application/json",  # Force JSON output
        )
    )
    
    output_text = response.text
    json_str = extract_json_from_response(output_text)
    enriched = json.loads(json_str)
    
    if verbose:
        print(f"✓ Enriched {len(enriched)} segments")
        for seg in enriched[:3]:
            print(f"    - {seg['id']}: tone={seg.get('emotional_tone', '?')}, "
                  f"mode={seg.get('narrative_mode', '?')}")
    
    return enriched


def run_call_1_nvidia(
    chapter_text: str,
    system_prompt: str,
    api_key: str,
    verbose: bool = True
) -> list[dict]:
    """Call 1 with NVIDIA Kimi K2.6 model (via NVIDIA API Gateway)."""
    import requests
    
    if verbose:
        print("\n" + "=" * 60)
        print("STEP 1 — SEGMENT BOUNDARY DETECTION (NVIDIA Kimi K2.6)")
        print("=" * 60)
        print(f"Input: {len(chapter_text)} characters")
    
    # Load schema
    schema_path = Path(__file__).parent / "CALL_1_SCHEMA.yaml"
    schema_text = schema_path.read_text(encoding="utf-8") if schema_path.exists() else ""
    
    invoke_url = "https://integrate.api.nvidia.com/v1/chat/completions"
    
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Accept": "application/json",
        "Content-Type": "application/json"
    }
    
    payload = {
        "model": "moonshotai/kimi-k2.6",
        "messages": [
            {
                "role": "user",
                "content": f"""
{system_prompt}

---

SCHEMA FOR OUTPUT:
{schema_text}

---

CHAPTER TEXT TO SEGMENT:

{chapter_text}
"""
            }
        ],
        "max_tokens": NVIDIA_KIMI_MAX_TOKENS,
        "temperature": 0.1,
        "top_p": 1.0,
        "stream": False,
    }
    
    try:
        response = requests.post(invoke_url, headers=headers, json=payload, timeout=180)
        response.raise_for_status()
        
        result = response.json()
        output_text = result.get("choices", [{}])[0].get("message", {}).get("content", "")
        
        if not output_text:
            raise ValueError("Empty response from NVIDIA API")
        
        # DEBUG: Print first 500 chars
        print(f"\n[DEBUG] Response (first 500 chars):\n{output_text[:500]}\n")
        
        json_str = extract_json_from_response(output_text)
        segments = json.loads(json_str)
        
        # Validate
        for seg in segments:
            if "id" not in seg or "text_vi" not in seg:
                raise ValueError(f"Invalid segment: {seg}")
        
        if verbose:
            print(f"✓ Found {len(segments)} segments")
            for seg in segments[:3]:
                preview = seg["text_vi"][:80].replace("\n", " ")
                print(f"    - {seg['id']}: {preview}...")
        
        return segments
        
    except requests.exceptions.RequestException as e:
        print(f"❌ Error: NVIDIA API request failed: {e}")
        sys.exit(1)


def run_call_2_nvidia(
    segments: list[dict],
    system_prompt: str,
    api_key: str,
    verbose: bool = True
) -> list[dict]:
    """Call 2 with NVIDIA Kimi K2.6 model (via NVIDIA API Gateway)."""
    import requests
    
    if verbose:
        print("\n" + "=" * 60)
        print("STEP 2 — ATTRIBUTE ENRICHMENT (NVIDIA Kimi K2.6)")
        print("=" * 60)
        print(f"Input: {len(segments)} segments")
    
    # Load schema
    schema_path = Path(__file__).parent / "CALL_2_SCHEMA.yaml"
    schema_text = schema_path.read_text(encoding="utf-8") if schema_path.exists() else ""
    
    invoke_url = "https://integrate.api.nvidia.com/v1/chat/completions"
    
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Accept": "application/json",
        "Content-Type": "application/json"
    }
    
    user_content = json.dumps(segments, ensure_ascii=False, indent=2)
    
    payload = {
        "model": "moonshotai/kimi-k2.6",
        "messages": [
            {
                "role": "user",
                "content": f"""
{system_prompt}

---

SCHEMA FOR OUTPUT:
{schema_text}

---

SEGMENTS TO ENRICH:

{user_content}
"""
            }
        ],
        "max_tokens": NVIDIA_KIMI_MAX_TOKENS,
        "temperature": 0.1,
        "top_p": 1.0,
        "stream": False,
    }
    
    try:
        response = requests.post(invoke_url, headers=headers, json=payload, timeout=180)
        response.raise_for_status()
        
        result = response.json()
        output_text = result.get("choices", [{}])[0].get("message", {}).get("content", "")
        
        if not output_text:
            raise ValueError("Empty response from NVIDIA API")
        
        json_str = extract_json_from_response(output_text)
        enriched = json.loads(json_str)
        
        if verbose:
            print(f"✓ Enriched {len(enriched)} segments")
            for seg in enriched[:3]:
                print(f"    - {seg['id']}: tone={seg.get('emotional_tone', '?')}, "
                      f"mode={seg.get('narrative_mode', '?')}")
        
        return enriched
        
    except requests.exceptions.RequestException as e:
        print(f"❌ Error: NVIDIA API request failed: {e}")
        sys.exit(1)


def send_prompt_to_web_ui(
    prompt_text: str,
    cdp_url: str = WEBUI_DEFAULT_CDP_URL,
    page_url: str | None = None,
    timeout_ms: int = WEBUI_DEFAULT_TIMEOUT_MS,
    webui_app: str = WEBUI_DEFAULT_APP,
    prompt_selector: str | None = None,
    submit_selector: str | None = None,
    response_selector: str | None = None,
) -> str:
    """Send a prompt to a browser-based LLM UI via Chrome DevTools Protocol."""
    try:
        from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("❌ Error: playwright not installed")
        print("   Run: pip install playwright")
        print("   Then: playwright install chromium")
        sys.exit(1)

    if webui_app not in WEBUI_APP_PRESETS:
        raise ValueError(f"Unknown webui_app: {webui_app}")

    preset = WEBUI_APP_PRESETS[webui_app]
    env_prefix = f"WEBUI_{webui_app.upper()}_"
    page_url = page_url or os.getenv(f"{env_prefix}URL") or os.getenv("WEBUI_URL") or preset["url"]
    prompt_selector = prompt_selector or os.getenv(
        "WEBUI_PROMPT_SELECTOR",
        os.getenv(f"{env_prefix}PROMPT_SELECTOR", preset["prompt_selector"]),
    )
    submit_selector = submit_selector or os.getenv(
        "WEBUI_SUBMIT_SELECTOR",
        os.getenv(f"{env_prefix}SUBMIT_SELECTOR", preset["submit_selector"]),
    )
    response_selector = response_selector or os.getenv(
        "WEBUI_RESPONSE_SELECTOR",
        os.getenv(f"{env_prefix}RESPONSE_SELECTOR", preset["response_selector"]),
    )
    stop_selector = os.getenv(
        "WEBUI_STOP_SELECTOR",
        os.getenv(f"{env_prefix}STOP_SELECTOR", preset["stop_selector"]),
    )

    def visible_count(page, selector: str) -> int:
        try:
            return page.locator(selector).count()
        except Exception:
            return 0

    def has_visible(page, selector: str) -> bool:
        try:
            locator = page.locator(selector)
            count = locator.count()
            return any(locator.nth(i).is_visible(timeout=250) for i in range(count))
        except Exception:
            return False

    with sync_playwright() as p:
        try:
            browser = p.chromium.connect_over_cdp(cdp_url)
        except Exception as exc:
            raise RuntimeError(
                f"Could not connect to Chrome CDP at {cdp_url}. "
                "Start Chrome with --remote-debugging-port=9222 first."
            ) from exc

        context = browser.contexts[0] if browser.contexts else browser.new_context()
        page = context.pages[0] if context.pages else context.new_page()

        page.goto(page_url, wait_until="domcontentloaded", timeout=timeout_ms)
        prompt_box = page.locator(prompt_selector).first
        try:
            prompt_box.wait_for(state="visible", timeout=timeout_ms)
        except PlaywrightTimeoutError as exc:
            raise RuntimeError(
                f"Could not find prompt input using selector: {prompt_selector}"
            ) from exc

        # Wait for page to fully stabilize after load
        time.sleep(5)

        previous_response_count = visible_count(page, response_selector)

        prompt_box.click(timeout=timeout_ms)
        try:
            prompt_box.fill(prompt_text, timeout=timeout_ms)
        except Exception:
            page.keyboard.press("Control+A")
            page.keyboard.press("Backspace")
            page.keyboard.insert_text(prompt_text)

        # Wait after filling prompt before submitting
        time.sleep(10)

        submit_button = page.locator(submit_selector).first
        try:
            submit_button.wait_for(state="visible", timeout=5000)
            submit_button.click(timeout=5000)
        except Exception:
            page.keyboard.press("Enter")

        deadline = time.monotonic() + (timeout_ms / 1000)
        last_response = ""
        stable_since = None
        min_stable_seconds = 8

        while time.monotonic() < deadline:
            response_locator = page.locator(response_selector)
            response_count = response_locator.count()

            if response_count > previous_response_count:
                try:
                    current_response = response_locator.nth(response_count - 1).inner_text(
                        timeout=1000
                    ).strip()
                except Exception:
                    current_response = ""

                if current_response:
                    if current_response != last_response:
                        last_response = current_response
                        stable_since = time.monotonic()
                    elif (
                        stable_since is not None
                        and time.monotonic() - stable_since >= min_stable_seconds
                        and not has_visible(page, stop_selector)
                    ):
                        return last_response

            time.sleep(1)

        if last_response:
            return last_response
        raise TimeoutError("Timed out waiting for Web UI response")


def run_call_1_webui(
    chapter_text: str,
    system_prompt: str,
    verbose: bool = True,
    cdp_url: str = WEBUI_DEFAULT_CDP_URL,
    page_url: str | None = None,
    timeout_ms: int = WEBUI_DEFAULT_TIMEOUT_MS,
    webui_app: str = WEBUI_DEFAULT_APP,
    raw_output_path: Path | None = None,
) -> list[dict]:
    """Call 1 through a browser-based LLM UI."""
    display_url = page_url or WEBUI_APP_PRESETS[webui_app]["url"]
    if verbose:
        print("\n" + "=" * 60)
        print("STEP 1 — SEGMENT BOUNDARY DETECTION (Web UI)")
        print("=" * 60)
        print(f"Input: {len(chapter_text)} characters")
        print(f"Web UI: {webui_app} at {display_url} via {cdp_url}")

    schema_path = Path(__file__).parent / "CALL_1_SCHEMA.yaml"
    schema_text = schema_path.read_text(encoding="utf-8") if schema_path.exists() else ""
    prompt_text = f"""
{system_prompt}

---

SCHEMA FOR OUTPUT:
{schema_text}

---

CHAPTER TEXT TO SEGMENT:

{chapter_text}
"""

    output_text = send_prompt_to_web_ui(
        prompt_text,
        cdp_url=cdp_url,
        page_url=page_url,
        timeout_ms=timeout_ms,
        webui_app=webui_app,
    )
    if raw_output_path:
        raw_output_path.write_text(output_text, encoding="utf-8")
        if verbose:
            print(f"✓ Raw Web UI output saved to: {raw_output_path}")

    json_str = extract_json_from_response(output_text)
    segments = json.loads(json_str)

    for seg in segments:
        if "id" not in seg or "text_vi" not in seg:
            raise ValueError(f"Invalid segment: {seg}")

    if verbose:
        print(f"✓ Found {len(segments)} segments")
        for seg in segments[:3]:
            preview = seg["text_vi"][:80].replace("\n", " ")
            print(f"    - {seg['id']}: {preview}...")

    return segments


def run_call_2_webui(
    segments: list[dict],
    system_prompt: str,
    verbose: bool = True,
    cdp_url: str = WEBUI_DEFAULT_CDP_URL,
    page_url: str | None = None,
    timeout_ms: int = WEBUI_DEFAULT_TIMEOUT_MS,
    webui_app: str = WEBUI_DEFAULT_APP,
    raw_output_path: Path | None = None,
) -> list[dict]:
    """Call 2 through a browser-based LLM UI."""
    display_url = page_url or WEBUI_APP_PRESETS[webui_app]["url"]
    if verbose:
        print("\n" + "=" * 60)
        print("STEP 2 — ATTRIBUTE ENRICHMENT (Web UI)")
        print("=" * 60)
        print(f"Input: {len(segments)} segments")
        print(f"Web UI: {webui_app} at {display_url} via {cdp_url}")

    schema_path = Path(__file__).parent / "CALL_2_SCHEMA.yaml"
    schema_text = schema_path.read_text(encoding="utf-8") if schema_path.exists() else ""
    user_content = json.dumps(segments, ensure_ascii=False, indent=2)
    prompt_text = f"""
{system_prompt}

---

SCHEMA FOR OUTPUT:
{schema_text}

---

SEGMENTS TO ENRICH:

{user_content}
"""

    output_text = send_prompt_to_web_ui(
        prompt_text,
        cdp_url=cdp_url,
        page_url=page_url,
        timeout_ms=timeout_ms,
        webui_app=webui_app,
    )
    if raw_output_path:
        raw_output_path.write_text(output_text, encoding="utf-8")
        if verbose:
            print(f"✓ Raw Web UI output saved to: {raw_output_path}")

    json_str = extract_json_from_response(output_text)
    enriched = json.loads(json_str)

    if verbose:
        print(f"✓ Enriched {len(enriched)} segments")
        for seg in enriched[:3]:
            print(f"    - {seg['id']}: tone={seg.get('emotional_tone', '?')}, "
                  f"mode={seg.get('narrative_mode', '?')}")

    return enriched


def main():
    parser = argparse.ArgumentParser(
        description="Run manhua segmentation pipeline step-by-step"
    )
    parser.add_argument(
        "--input",
        required=True,
        help="Input file: ch_1.txt or ch_1_step1_boundaries.json"
    )
    parser.add_argument(
        "--step",
        type=int,
        choices=[1, 2],
        required=True,
        help="Step: 1 (boundary detection) or 2 (enrichment)"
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
        default=os.getenv("WEBUI_CDP_URL", WEBUI_DEFAULT_CDP_URL),
        help=f"Chrome CDP URL for --provider webui (default: {WEBUI_DEFAULT_CDP_URL})"
    )
    parser.add_argument(
        "--webui-url",
        default=None,
        help="Web LLM URL for --provider webui (defaults by --webui-app)"
    )
    parser.add_argument(
        "--webui-app",
        choices=["chatgpt", "gemini"],
        default=os.getenv("WEBUI_APP", WEBUI_DEFAULT_APP),
        help="Web UI preset for selectors and default URL"
    )
    parser.add_argument(
        "--webui-timeout-ms",
        type=int,
        default=int(os.getenv("WEBUI_TIMEOUT_MS", str(WEBUI_DEFAULT_TIMEOUT_MS))),
        help="Timeout for web UI generation in milliseconds"
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        default=True,
        help="Print detailed output"
    )
    
    args = parser.parse_args()
    if args.provider == "webui-gemini":
        args.webui_app = "gemini"
    is_webui_provider = args.provider in {"webui", "webui-gemini"}
    
    # Load environment
    load_env()
    
    # Get API key based on provider
    if args.api_key:
        api_key = args.api_key
    elif args.provider == "anthropic":
        api_key = os.getenv("ANTHROPIC_API_KEY")
        if not api_key:
            print("❌ Error: ANTHROPIC_API_KEY not found in .env or arguments")
            print("   Add to d:\\Create_Image\\.env:")
            print("   ANTHROPIC_API_KEY=sk-ant-xxxxx")
            sys.exit(1)
    elif args.provider == "nvidia":
        api_key = os.getenv("NVIDIA_API_KEY")
        if not api_key:
            print("❌ Error: NVIDIA_API_KEY not found in .env or arguments")
            print("   Add to d:\\Create_Image\\.env:")
            print("   NVIDIA_API_KEY=nvapi-xxxxx")
            sys.exit(1)
    elif is_webui_provider:
        api_key = None
    else:  # gemini
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            print("❌ Error: GEMINI_API_KEY not found in .env or arguments")
            sys.exit(1)
    
    # Resolve input path
    input_path = Path(args.input)
    if not input_path.is_absolute():
        input_path = Path.cwd() / input_path
    
    if not input_path.exists():
        print(f"❌ Error: Input file not found: {input_path}")
        sys.exit(1)
    
    # Load system prompts
    try:
        system_prompt_1, system_prompt_2 = load_system_prompts()
    except FileNotFoundError as e:
        print(f"❌ Error: {e}")
        sys.exit(1)
    
    # Determine output file name
    input_stem = input_path.stem
    if input_stem.endswith("_step1_boundaries"):
        input_stem = input_stem.replace("_step1_boundaries", "")
    
    output_path = input_path.parent / f"{input_stem}_step{args.step}_{'boundaries' if args.step == 1 else 'enriched'}.json"
    raw_output_path = output_path.with_name(f"{output_path.stem}_raw.txt")
    
    try:
        # Select provider
        if args.provider == "anthropic":
            if args.step == 1:
                segments = run_call_1_anthropic(
                    input_path.read_text(encoding="utf-8"),
                    system_prompt_1,
                    api_key,
                    verbose=args.verbose
                )
            else:
                segments_input = json.loads(input_path.read_text(encoding="utf-8"))
                segments = run_call_2_anthropic(
                    segments_input,
                    system_prompt_2,
                    api_key,
                    verbose=args.verbose
                )
        elif args.provider == "nvidia":
            if args.step == 1:
                segments = run_call_1_nvidia(
                    input_path.read_text(encoding="utf-8"),
                    system_prompt_1,
                    api_key,
                    verbose=args.verbose
                )
            else:
                segments_input = json.loads(input_path.read_text(encoding="utf-8"))
                segments = run_call_2_nvidia(
                    segments_input,
                    system_prompt_2,
                    api_key,
                    verbose=args.verbose
                )
        elif is_webui_provider:
            if args.step == 1:
                segments = run_call_1_webui(
                    input_path.read_text(encoding="utf-8"),
                    system_prompt_1,
                    verbose=args.verbose,
                    cdp_url=args.webui_cdp_url,
                    page_url=args.webui_url,
                    timeout_ms=args.webui_timeout_ms,
                    webui_app=args.webui_app,
                    raw_output_path=raw_output_path,
                )
            else:
                segments_input = json.loads(input_path.read_text(encoding="utf-8"))
                segments = run_call_2_webui(
                    segments_input,
                    system_prompt_2,
                    verbose=args.verbose,
                    cdp_url=args.webui_cdp_url,
                    page_url=args.webui_url,
                    timeout_ms=args.webui_timeout_ms,
                    webui_app=args.webui_app,
                    raw_output_path=raw_output_path,
                )
        else:  # gemini
            if args.step == 1:
                segments = run_call_1_gemini(
                    input_path.read_text(encoding="utf-8"),
                    system_prompt_1,
                    api_key,
                    verbose=args.verbose
                )
            else:
                segments_input = json.loads(input_path.read_text(encoding="utf-8"))
                segments = run_call_2_gemini(
                    segments_input,
                    system_prompt_2,
                    api_key,
                    verbose=args.verbose
                )
        
        # Save output
        output_path.write_text(
            json.dumps(segments, ensure_ascii=False, indent=2),
            encoding="utf-8"
        )
        
        print("\n" + "=" * 60)
        print(f"✓ Step {args.step} complete!")
        print(f"✓ Provider: {args.provider}")
        print(f"✓ Output saved to: {output_path}")
        if is_webui_provider:
            print(f"✓ Raw Web UI output saved to: {raw_output_path}")
        print("=" * 60 + "\n")
        
        if args.step == 1:
            print(f"Next: python run_segmentation.py --input {output_path.name} --step 2 --provider {args.provider}\n")
    
    except json.JSONDecodeError as e:
        print(f"❌ Error: Failed to parse JSON: {e}")
        sys.exit(1)
    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
