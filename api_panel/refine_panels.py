#!/usr/bin/env python3
"""
Step 5 — Panel Prompt Refinement Pipeline.

Reads ch_1_step4_panels.yaml + character_cards.yaml, applies 12 rule-based
refinement passes, and writes ch_1_step5_panels_refined.yaml.

Usage:
    python api_panel/refine_panels.py \
        --input  output/co_chan_nhan/chuong_1/ch_1_step4_panels.yaml \
        --characters output/co_chan_nhan/character_cards.yaml \
        --output output/co_chan_nhan/chuong_1/ch_1_step5_panels_refined.yaml

    # Audit only (no write):
    python api_panel/refine_panels.py --input ... --audit-only

    # Enable LoRA in assembled_prompt:
    python api_panel/refine_panels.py --input ... --enable-lora
"""

import argparse
import re
import sys
from pathlib import Path
from typing import Any

import yaml


# ---------------------------------------------------------------------------
# CONSTANTS
# ---------------------------------------------------------------------------

# Step 1 — Name normalization map (all prompt aliases → canonical prompt name)
NAME_MAP: dict[str, str] = {
    "Fang Yuan":       "Phuong Nguyen",
    "Fang yuan":       "Phuong Nguyen",
    "fang yuan":       "Phuong Nguyen",
    "Fang Zheng":      "Phuong Chinh",
    "Fang zheng":      "Phuong Chinh",
    "fang zheng":      "Phuong Chinh",
    "Phuong Chin":     "Phuong Chinh",   # fix typo
    "Phuong Zheng":    "Phuong Chinh",
    "Phương Nguyên":   "Phuong Nguyen",
    "Phương Chính":    "Phuong Chinh",
}

# Step 2 — Age fix: these character_ids in current timeline → force 15
CURRENT_TIMELINE_CHAR_IDS = {
    "Phương Nguyên",
    "Phương Nguyên giả định",
    "Phương Nguyên thiếu niên",
    "Phương Chính",
    "Phương Chính tương lai",
}

FLASHBACK_CHAR_IDS = {
    "Phương Chính tuổi nhỏ",
    "Phương Nguyên nhỏ tuổi",
}

# Step 4 — Negative prompt 3-tier system (QWEN2512 Rule 14)
NEGATIVE_GLOBAL = (
    "low quality, blurry, pixelated, distorted, watermark, text overlay, "
    "oversaturated, plastic-looking, airbrushed, "
    "extra fingers, deformed hands, fused fingers, mutated limbs, "
    "unnatural body proportions, missing limbs, floating limbs, "
    "disconnected body parts, ugly face, asymmetrical eyes"
)

NEGATIVE_MANHUA = (
    "western comic style, 3D render, photorealistic, photo-realistic skin, "
    "western facial features, modern clothing, contemporary hairstyle, "
    "anachronistic objects, generic anime style, flat shading, "
    "inconsistent style, amateur art"
)

NEGATIVE_BY_ROLE: dict[str, str] = {
    "establishing_shot":  "characters in sharp focus, close-up, interior details",
    "impact_shot":        "static pose, calm background, soft lighting",
    "action_init":        "blurry motion, static pose, peaceful scene",
    "action_peak":        "blurry motion, deformed limbs, calm expression",
    "dialogue_speaker":   "empty room, missing character, wrong mouth shape",
    "dialogue_listener":  "empty room, exaggerated expression, wrong eye direction",
    "visual_metaphor":    "realistic background, literal interpretation, modern elements",
    "atmosphere":         "characters in focus, bright colors, action scene",
    "transition":         "complex details, multiple characters, action",
    "closing_panel":      "bright happy colors, action scene, text bubbles, narration boxes",
    "silent_beat":        "text overlay, speech bubbles, narration caption boxes",
    "exposition":         "action scene, dynamic pose, bright colors",
}

# Step 5 — Lighting direction keywords → enum
DIRECTION_KEYWORDS: dict[str, list[str]] = {
    "top":          ["top", "above", "overhead", "from above", "downward"],
    "bottom":       ["bottom", "below", "underlit", "under-lighting", "from below", "upward"],
    "left":         ["left", "from the left", "left side"],
    "right":        ["right", "from the right", "right side", "top-right"],
    "front":        ["front", "frontal", "facing", "head-on"],
    "back":         ["back", "behind", "backlit", "backlighting", "rear"],
    "ambient":      ["ambient", "diffused", "soft", "bioluminescent", "inner glow", "internal"],
    "side":         ["side", "lateral", "rim", "side light"],
}

# Step 7 — CFG mapping (QWEN2512 Rule 11)
CFG_MAP: dict[str, float] = {
    "visual_metaphor":    4.5,
    "atmosphere":         4.5,
    "silent_beat":        5.0,
    "establishing_shot":  5.0,
    "transition":         5.0,
    "closing_panel":      5.0,
    "exposition":         5.0,
    "dialogue_speaker":   5.5,
    "dialogue_listener":  5.5,
    "impact_shot":        5.5,
    "action_init":        5.5,
    "action_peak":        6.0,
}

# Step 8 — Position hint templates
NARRATION_POSITION: dict[str, str] = {
    "extreme_wide":  "top-left corner, covering 40% panel width",
    "wide":          "top-left corner, covering 40% panel width",
    "medium":        "bottom-center, covering 50% panel width",
    "close":         "bottom-center, covering 45% panel width",
    "extreme_close": "bottom-right corner, covering 35% panel width",
}

SFX_POSITION: dict[str, str] = {
    "extreme_wide":  "center, large bold text across panel",
    "wide":          "center-right, medium bold text",
    "medium":        "center, bold text following action direction",
    "close":         "top-center, large impactful text",
    "extreme_close": "center, filling available space, bold text",
}

# Step 11 — Page layout
MAX_WEIGHT_PER_PAGE = 10

# Resolution map for Qwen Image 2512
RESOLUTION_MAP: dict[str, dict[str, int]] = {
    "9:16": {"width": 576,  "height": 1024},
    "16:9": {"width": 1024, "height": 576},
    "4:5":  {"width": 640,  "height": 800},
    "5:4":  {"width": 800,  "height": 640},
    "3:4":  {"width": 600,  "height": 800},
    "4:3":  {"width": 800,  "height": 600},
    "1:1":  {"width": 768,  "height": 768},
    "16:5": {"width": 1024, "height": 320},
    "5:16": {"width": 320,  "height": 1024},
}


# ---------------------------------------------------------------------------
# STEP 1 — Character name normalization
# ---------------------------------------------------------------------------

def step1_normalize_names(panels: list[dict]) -> int:
    """Replace all name variants in subject_block with canonical prompt names."""
    fixes = 0
    # Sort by length descending to avoid partial matches
    sorted_names = sorted(NAME_MAP.keys(), key=len, reverse=True)

    for panel in panels:
        pp = panel.get("image_gen", {}).get("positive_prompt", {})
        for field in ("subject_block", "assembled_prompt", "environment_block"):
            text = pp.get(field, "")
            if not text:
                continue
            for old_name in sorted_names:
                if old_name in text:
                    new_name = NAME_MAP[old_name]
                    text = text.replace(old_name, new_name)
                    fixes += 1
            pp[field] = text
    return fixes


# ---------------------------------------------------------------------------
# STEP 2 — Age consistency fix
# ---------------------------------------------------------------------------

def step2_fix_ages(panels: list[dict]) -> int:
    """Fix age_appearance: current timeline → 15, keep flashback ages."""
    fixes = 0
    age_18_pattern = re.compile(r"18[- ]year[- ]old", re.IGNORECASE)

    for panel in panels:
        for char in panel.get("characters", []):
            cid = str(char.get("character_id", ""))
            age = str(char.get("appearance", {}).get("age_appearance", ""))

            if cid in CURRENT_TIMELINE_CHAR_IDS:
                if age_18_pattern.search(age):
                    new_age = age_18_pattern.sub("15-year-old", age)
                    char["appearance"]["age_appearance"] = new_age
                    fixes += 1

        # Also fix in subject_block
        pp = panel.get("image_gen", {}).get("positive_prompt", {})
        for field in ("subject_block", "assembled_prompt"):
            text = pp.get(field, "")
            if text and age_18_pattern.search(text):
                pp[field] = age_18_pattern.sub("15-year-old", text)
                fixes += 1
    return fixes


# ---------------------------------------------------------------------------
# STEP 3 — LoRA deduplication
# ---------------------------------------------------------------------------

def step3_dedup_lora(panels: list[dict]) -> int:
    """Remove LoRA references from quality_block (keep only in lora_block)."""
    fixes = 0
    lora_pattern = re.compile(r",?\s*lora:[a-zA-Z0-9_]+:\d+\.?\d*", re.IGNORECASE)

    for panel in panels:
        pp = panel.get("image_gen", {}).get("positive_prompt", {})
        qb = pp.get("quality_block", "")
        if qb and "lora:" in qb.lower():
            cleaned = lora_pattern.sub("", qb).strip().rstrip(",").strip()
            pp["quality_block"] = cleaned
            fixes += 1
    return fixes


# ---------------------------------------------------------------------------
# STEP 4 — Negative prompt standardization
# ---------------------------------------------------------------------------

def step4_standardize_negative(panels: list[dict]) -> int:
    """Build 3-tier negative prompt for each panel."""
    fixes = 0
    for panel in panels:
        role = panel.get("panel_role", {}).get("primary", "")
        role_neg = NEGATIVE_BY_ROLE.get(role, "")

        parts = [NEGATIVE_GLOBAL, NEGATIVE_MANHUA]
        if role_neg:
            parts.append(role_neg)

        new_neg = ", ".join(parts)
        old_neg = panel.get("image_gen", {}).get("negative_prompt", "")
        if old_neg != new_neg:
            panel["image_gen"]["negative_prompt"] = new_neg
            fixes += 1
    return fixes


# ---------------------------------------------------------------------------
# STEP 5 — Lighting direction inference
# ---------------------------------------------------------------------------

def infer_direction(prompt_phrase: str) -> str:
    """Extract lighting direction from prompt_lighting_phrase text."""
    if not prompt_phrase:
        return "ambient"
    lower = prompt_phrase.lower()
    # Check each direction keyword set
    scores: dict[str, int] = {}
    for direction, keywords in DIRECTION_KEYWORDS.items():
        for kw in keywords:
            if kw in lower:
                scores[direction] = scores.get(direction, 0) + 1
    if not scores:
        return "ambient"
    return max(scores, key=scores.get)


def step5_fill_lighting_direction(panels: list[dict]) -> int:
    """Infer lighting.direction from prompt_lighting_phrase."""
    fixes = 0
    for panel in panels:
        lighting = panel.get("environment", {}).get("lighting", {})
        current = lighting.get("direction", "")
        if not current:
            phrase = lighting.get("prompt_lighting_phrase", "")
            lighting["direction"] = infer_direction(phrase)
            fixes += 1
    return fixes


# ---------------------------------------------------------------------------
# STEP 6 — Scene cluster ID rebuild
# ---------------------------------------------------------------------------

def step6_rebuild_clusters(panels: list[dict]) -> int:
    """Rebuild scene_cluster_id by detecting scene transitions."""
    fixes = 0
    cluster_id = 1
    for i, panel in enumerate(panels):
        cont = panel.get("continuity", {})
        if i == 0:
            if cont.get("scene_cluster_id", 0) != cluster_id:
                fixes += 1
            cont["scene_cluster_id"] = cluster_id
            continue

        if not cont.get("same_scene_as_previous", False):
            cluster_id += 1

        if cont.get("scene_cluster_id", 0) != cluster_id:
            fixes += 1
        cont["scene_cluster_id"] = cluster_id
    return fixes


# ---------------------------------------------------------------------------
# STEP 7 — CFG / Steps mapping
# ---------------------------------------------------------------------------

def step7_map_cfg_steps(panels: list[dict]) -> int:
    """Apply consistent CFG and steps based on panel role."""
    fixes = 0
    for panel in panels:
        role = panel.get("panel_role", {}).get("primary", "")
        gen_params = panel.get("image_gen", {}).get("generation_params", {})

        # CFG mapping
        target_cfg = CFG_MAP.get(role, 5.0)

        # Check if any SFX needs text rendering → bump CFG
        sfx_list = panel.get("text_elements", {}).get("sfx", [])
        has_rendered_sfx = any(
            not s.get("is_post_processing", True) for s in sfx_list
        )
        if has_rendered_sfx:
            target_cfg = max(target_cfg, 6.0)

        old_cfg = gen_params.get("cfg_scale")
        if old_cfg != target_cfg:
            gen_params["cfg_scale"] = target_cfg
            fixes += 1

        # Steps: 50 standard (Qwen golden), 60 for closing/splash
        layout = panel.get("geometry", {}).get("layout_hint", "")
        if role == "closing_panel" or layout == "full_bleed":
            target_steps = 60
        else:
            target_steps = 50

        old_steps = gen_params.get("steps")
        if old_steps != target_steps:
            gen_params["steps"] = target_steps
            fixes += 1

        # Map resolution from aspect_ratio
        ar = gen_params.get("aspect_ratio", "")
        if ar in RESOLUTION_MAP:
            gen_params["width"] = RESOLUTION_MAP[ar]["width"]
            gen_params["height"] = RESOLUTION_MAP[ar]["height"]
    return fixes


# ---------------------------------------------------------------------------
# STEP 8 — Position hint auto-fill
# ---------------------------------------------------------------------------

def step8_fill_position_hints(panels: list[dict]) -> int:
    """Auto-fill position_hint for narration boxes, dialogue bubbles, and SFX."""
    fixes = 0
    for panel in panels:
        shot = panel.get("camera", {}).get("shot_size", "medium")
        te = panel.get("text_elements", {})

        # Narration boxes
        for nb in te.get("narration_boxes", []):
            if not nb.get("position_hint"):
                nb["position_hint"] = NARRATION_POSITION.get(shot, "bottom-center, covering 45% panel width")
                fixes += 1

        # Dialogue bubbles
        char_positions = {}
        for c in panel.get("characters", []):
            char_positions[c.get("character_id", "")] = c.get("position_in_panel", "center")

        for db in te.get("dialogue_bubbles", []):
            if not db.get("position_hint"):
                speaker = db.get("speaker_character_id", "")
                pos = char_positions.get(speaker, "center")
                if "left" in str(pos):
                    db["position_hint"] = "upper-left sector, near speaker"
                elif "right" in str(pos):
                    db["position_hint"] = "upper-right sector, near speaker"
                else:
                    db["position_hint"] = "top-center, above speaker"
                fixes += 1

        # SFX
        for sx in te.get("sfx", []):
            if not sx.get("position_hint"):
                sx["position_hint"] = SFX_POSITION.get(shot, "center, bold text")
                fixes += 1
    return fixes


# ---------------------------------------------------------------------------
# STEP 9 — Prompt injection populate
# ---------------------------------------------------------------------------

def step9_populate_prompt_injection(panels: list[dict]) -> int:
    """
    For each special_rendering_directive with empty prompt_injection,
    generate a concise injection phrase from description.
    """
    fixes = 0
    for panel in panels:
        directives = panel.get("image_gen", {}).get("special_rendering_directives", [])
        for d in directives:
            if not d.get("prompt_injection") and d.get("description"):
                desc = d["description"]
                dtype = d.get("directive_type", "")

                # Build injection from directive type + description keywords
                if dtype == "visual_metaphor_mode":
                    d["prompt_injection"] = f"stylized abstract visual metaphor, {_summarize(desc)}"
                elif dtype == "dual_layer_emotion":
                    d["prompt_injection"] = f"layered emotional rendering, double exposure effect, {_summarize(desc)}"
                elif dtype == "impact_effects":
                    d["prompt_injection"] = f"dramatic impact effects, shockwave, {_summarize(desc)}"
                elif dtype == "motion_lines":
                    d["prompt_injection"] = f"speed lines, motion blur trails, {_summarize(desc)}"
                elif dtype == "spiritual_aura":
                    d["prompt_injection"] = f"glowing spiritual aura, energy effects, {_summarize(desc)}"
                elif dtype == "flashback_filter":
                    d["prompt_injection"] = f"flashback desaturation filter, vignette, {_summarize(desc)}"
                elif dtype == "split_screen":
                    d["prompt_injection"] = f"split composition, contrasting halves, {_summarize(desc)}"
                else:
                    d["prompt_injection"] = _summarize(desc)
                fixes += 1
    return fixes


def _summarize(text: str, max_words: int = 12) -> str:
    """Extract first N words from description as a concise summary."""
    words = text.split()[:max_words]
    result = " ".join(words)
    # Remove trailing punctuation
    return result.rstrip(".,;:")


# ---------------------------------------------------------------------------
# STEP 10 — Assembled prompt rebuild
# ---------------------------------------------------------------------------

def step10_rebuild_assembled(panels: list[dict], enable_lora: bool = False) -> int:
    """Rebuild assembled_prompt from component blocks, following QWEN2512 Rule 01-03."""
    fixes = 0
    for panel in panels:
        pp = panel.get("image_gen", {}).get("positive_prompt", {})
        blocks = [
            pp.get("style_block", ""),
            pp.get("shot_block", ""),
            pp.get("subject_block", ""),
            pp.get("environment_block", ""),
            pp.get("lighting_block", ""),
            pp.get("quality_block", ""),
        ]
        if enable_lora:
            lora = pp.get("lora_block", "")
            if lora:
                blocks.append(lora)

        # Filter empty, join with comma-space
        assembled = ", ".join(b.strip() for b in blocks if b and b.strip())
        old = pp.get("assembled_prompt", "")
        if old != assembled:
            pp["assembled_prompt"] = assembled
            fixes += 1
    return fixes


# ---------------------------------------------------------------------------
# STEP 11 — Page re-layout
# ---------------------------------------------------------------------------

def step11_relayout_pages(panels: list[dict]) -> int:
    """Re-assign page_number and panel_number_on_page based on size_weight budget."""
    fixes = 0
    current_page = 1
    current_weight = 0
    panel_idx_on_page = 0

    for panel in panels:
        sw = panel.get("geometry", {}).get("size_weight", 2)
        lh = panel.get("geometry", {}).get("layout_hint", "")

        # Splash/full_bleed with high weight → own page
        if lh in ("single_splash", "full_bleed") and sw >= 4:
            if current_weight > 0:
                current_page += 1
            panel_idx_on_page = 1
            old_pg = panel.get("page_number")
            old_pn = panel.get("panel_number_on_page")
            panel["page_number"] = current_page
            panel["panel_number_on_page"] = panel_idx_on_page
            if old_pg != current_page or old_pn != panel_idx_on_page:
                fixes += 1
            current_page += 1
            current_weight = 0
            panel_idx_on_page = 0
            continue

        # Check if adding this panel exceeds budget
        if current_weight + sw > MAX_WEIGHT_PER_PAGE:
            current_page += 1
            current_weight = 0
            panel_idx_on_page = 0

        panel_idx_on_page += 1
        old_pg = panel.get("page_number")
        old_pn = panel.get("panel_number_on_page")
        panel["page_number"] = current_page
        panel["panel_number_on_page"] = panel_idx_on_page
        if old_pg != current_page or old_pn != panel_idx_on_page:
            fixes += 1
        current_weight += sw
    return fixes


# ---------------------------------------------------------------------------
# STEP 12 — Gutter width hint fill
# ---------------------------------------------------------------------------

def step12_fill_gutter(panels: list[dict]) -> int:
    """Fill gutter_width_hint based on scene continuity."""
    fixes = 0
    for i, panel in enumerate(panels):
        cont = panel.get("continuity", {})
        current = cont.get("gutter_width_hint", "")
        if current:
            continue

        if i == 0:
            cont["gutter_width_hint"] = "none"
            fixes += 1
            continue

        same_scene = cont.get("same_scene_as_previous", False)
        same_location = cont.get("same_location_as_previous", False)

        if same_scene and same_location:
            cont["gutter_width_hint"] = "narrow"
        elif same_scene:
            cont["gutter_width_hint"] = "standard"
        else:
            cont["gutter_width_hint"] = "wide"
        fixes += 1
    return fixes


# ---------------------------------------------------------------------------
# AUDIT — Count remaining issues
# ---------------------------------------------------------------------------

def audit(panels: list[dict]) -> dict[str, int]:
    """Count remaining issues across all panels."""
    issues: dict[str, int] = {}

    lora_in_quality = 0
    empty_direction = 0
    zero_cluster = 0
    empty_position = 0
    empty_injection = 0
    empty_studio = 0
    name_mismatch = 0

    for panel in panels:
        pp = panel.get("image_gen", {}).get("positive_prompt", {})
        qb = pp.get("quality_block", "")
        if "lora:" in qb.lower():
            lora_in_quality += 1

        if not panel.get("environment", {}).get("lighting", {}).get("direction"):
            empty_direction += 1

        if panel.get("continuity", {}).get("scene_cluster_id", 0) == 0:
            zero_cluster += 1

        te = panel.get("text_elements", {})
        for nb in te.get("narration_boxes", []):
            if not nb.get("position_hint"):
                empty_position += 1
        for db in te.get("dialogue_bubbles", []):
            if not db.get("position_hint"):
                empty_position += 1
        for sx in te.get("sfx", []):
            if not sx.get("position_hint"):
                empty_position += 1

        for d in panel.get("image_gen", {}).get("special_rendering_directives", []):
            if not d.get("prompt_injection"):
                empty_injection += 1

        sd = panel.get("studio_decision", {})
        if not sd.get("purpose") and not sd.get("rule_applied"):
            empty_studio += 1

        sb = pp.get("subject_block", "")
        for old_name in NAME_MAP:
            # Use word boundary to avoid partial matches (e.g. "Phuong Chin" inside "Phuong Chinh")
            if re.search(r'\b' + re.escape(old_name) + r'\b', sb):
                name_mismatch += 1
                break

    issues["lora_in_quality_block"] = lora_in_quality
    issues["empty_lighting_direction"] = empty_direction
    issues["zero_scene_cluster_id"] = zero_cluster
    issues["empty_position_hint"] = empty_position
    issues["empty_prompt_injection"] = empty_injection
    issues["empty_studio_decision"] = empty_studio
    issues["name_mismatch_in_prompt"] = name_mismatch
    return issues


# ---------------------------------------------------------------------------
# MAIN
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description="Step 5 — Panel Prompt Refinement")
    parser.add_argument("--input", required=True, help="Path to step4 panels YAML")
    parser.add_argument("--characters", default=None, help="Path to character_cards.yaml")
    parser.add_argument("--output", default=None, help="Output YAML path")
    parser.add_argument("--enable-lora", action="store_true",
                        help="Include LoRA block in assembled_prompt")
    parser.add_argument("--audit-only", action="store_true",
                        help="Only print audit report, do not write output")
    args = parser.parse_args()

    sys.stdout.reconfigure(encoding="utf-8")

    input_path = Path(args.input)
    data = yaml.safe_load(input_path.read_text(encoding="utf-8"))
    panels = data.get("panels", [])
    n = len(panels)

    if args.audit_only:
        print(f"=== AUDIT REPORT for {input_path.name} ({n} panels) ===\n")
        issues = audit(panels)
        total = 0
        for k, v in issues.items():
            status = "✅" if v == 0 else "❌"
            print(f"  {status} {k}: {v}")
            total += v
        print(f"\n  Total remaining issues: {total}")
        return

    print(f"Refining {n} panels from {input_path.name}...")

    # Execute refinement steps
    r1 = step1_normalize_names(panels)
    print(f"  Step 1 — Name normalization: {r1} fixes")

    r2 = step2_fix_ages(panels)
    print(f"  Step 2 — Age consistency: {r2} fixes")

    r3 = step3_dedup_lora(panels)
    print(f"  Step 3 — LoRA dedup: {r3} fixes")

    r4 = step4_standardize_negative(panels)
    print(f"  Step 4 — Negative prompt: {r4} fixes")

    r5 = step5_fill_lighting_direction(panels)
    print(f"  Step 5 — Lighting direction: {r5} fixes")

    r6 = step6_rebuild_clusters(panels)
    print(f"  Step 6 — Scene cluster rebuild: {r6} fixes")

    r7 = step7_map_cfg_steps(panels)
    print(f"  Step 7 — CFG/Steps mapping: {r7} fixes")

    r8 = step8_fill_position_hints(panels)
    print(f"  Step 8 — Position hints: {r8} fixes")

    r9 = step9_populate_prompt_injection(panels)
    print(f"  Step 9 — Prompt injection: {r9} fixes")

    r10 = step10_rebuild_assembled(panels, enable_lora=args.enable_lora)
    print(f"  Step 10 — Assembled prompt rebuild: {r10} fixes")

    r11 = step11_relayout_pages(panels)
    print(f"  Step 11 — Page relayout: {r11} fixes")

    r12 = step12_fill_gutter(panels)
    print(f"  Step 12 — Gutter hints: {r12} fixes")

    total = r1 + r2 + r3 + r4 + r5 + r6 + r7 + r8 + r9 + r10 + r11 + r12
    print(f"\n  Total fixes applied: {total}")

    # Post-refinement audit
    print(f"\n=== POST-REFINEMENT AUDIT ===")
    issues = audit(panels)
    remaining = 0
    for k, v in issues.items():
        status = "✅" if v == 0 else "⚠️"
        print(f"  {status} {k}: {v}")
        remaining += v
    print(f"\n  Remaining issues: {remaining}")
    if remaining > 0:
        print("  Note: studio_decision empty panels are from LLM model fatigue — these need manual review or re-generation.")

    # Write output
    if args.output:
        out_path = Path(args.output)
    else:
        stem = input_path.stem.replace("step4", "step5").rstrip("_panels")
        out_path = input_path.with_name(f"{stem}_panels_refined.yaml")

    out_path.write_text(
        yaml.safe_dump({"panels": panels}, allow_unicode=True, sort_keys=False, width=120),
        encoding="utf-8",
    )
    print(f"\nOK Output saved to: {out_path}")
    print(f"OK {n} panels refined successfully")


if __name__ == "__main__":
    main()
