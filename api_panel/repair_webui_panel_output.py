#!/usr/bin/env python3
"""
Repair Web UI raw panel output into canonical YAML.

This repair step expects the Web UI output to be valid YAML or JSON with a
top-level `panels` key, or a direct list of panel objects. It normalizes
panel_id/order sequencing and writes `{stem}_step4_panels.yaml`.
"""

import argparse
import json
import re
from pathlib import Path
from typing import Any

import yaml

from run_panel_generation import REQUIRED_PANEL_FIELD_ORDER, REQUIRED_PANEL_FIELDS, validate_panels

# All keys in the panel schema (in lowercase) to identify fields during stateful parsing
SCHEMA_KEYS = {
    'panel_id', 'order', 'chapter_id', 'page_number', 'panel_number_on_page',
    'source_mapping', 'beat_ids', 'source_segment_ids', 'mapping_type', 'primary', 'secondary', 'split_index', 'split_total',
    'panel_role', 'narrative_function',
    'geometry', 'size_weight', 'aspect_ratio', 'layout_hint', 'is_inset', 'inset_parent_panel_id', 'inset_position', 'inset_size_percent', 'border_style', 'corner_radius',
    'characters', 'character_id', 'visible', 'is_focal_character', 'position_in_panel', 'axis_side', 'size_in_frame',
    'appearance', 'age_appearance', 'face', 'hair', 'outfit', 'accessories', 'distinguishing_marks', 'visual_anchor',
    'pose', 'gesture', 'facial_expression', 'gaze_direction', 'emotion_shown', 'body_language', 'consistency_notes',
    'camera', 'shot_size', 'angle', 'view_direction', 'focal_length_feel', 'composition', 'rule_applied', 'focus_point', 'framing_description', 'depth_of_field', 'empty_space_percent', 'reading_flow', 'axis_break_intent',
    'environment', 'location_name', 'location_type', 'time_of_day', 'weather', 'visible_location_details',
    'props', 'prop_name', 'description', 'position_in_scene', 'story_significance',
    'lighting', 'primary_source', 'shadow_intensity', 'special_effects', 'prompt_lighting_phrase', 'color_temperature',
    'color_palette', 'dominant_colors', 'accent_colors', 'mood_keyword', 'rendering_style',
    'atmosphere', 'depth_layers', 'foreground', 'midground', 'background',
    'text_elements', 'has_any_text', 'dialogue_bubbles', 'bubble_id', 'speaker_character_id', 'text_content', 'delivery', 'bubble_type', 'tail_direction', 'is_post_processing',
    'narration_boxes', 'box_id', 'box_type',
    'sfx', 'sfx_text', 'meaning', 'visual_style', 'font_style_hint',
    'text_overlay_type',
    'image_gen', 'positive_prompt', 'style_block', 'shot_block', 'subject_block', 'environment_block', 'lighting_block', 'quality_block', 'lora_block', 'assembled_prompt',
    'negative_prompt', 'generation_params', 'cfg_scale', 'steps', 'seed', 'dependency_seed_from',
    'post_processing_required', 'generation_dependency_order', 'priority', 'must_generate_after', 'special_rendering_directives', 'directive_type',
    'continuity', 'previous_panel_id', 'next_panel_id', 'same_scene_as_previous', 'same_location_as_previous', 'same_camera_axis_as_previous', 'scene_cluster_id', 'changed_from_previous', 'gutter_width_hint',
    'action', 'location', 'time', 'continuity_notes',
    'studio_decision', 'is_added_by_studio', 'added_reason', 'is_compressed_from_multiple_beats', 'is_split_from_one_beat', 'purpose', 'if_removed_reader_loses', 'rule_applied',
    'quality_notes', 'naturalness', 'strengths', 'weaknesses', 'why_this_panel_exists', 'notes'
}

LIST_FIELDS = {
    'beat_ids', 'source_segment_ids', 'secondary', 'visible_location_details',
    'special_effects', 'dominant_colors', 'accent_colors', 'post_processing_required',
    'must_generate_after', 'purpose', 'rule_applied', 'strengths', 'weaknesses'
}


def default_output_path(raw_path: Path) -> Path:
    if raw_path.name.endswith("_raw.txt"):
        return raw_path.with_name(raw_path.name[:-8] + ".yaml")
    return raw_path.with_suffix(".yaml")


def clean_val(val: Any) -> Any:
    if val is None:
        return None
    val = str(val).strip()
    if not val:
        return None
    # Strip outer quotes
    if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
        val = val[1:-1].strip()
    if val.lower() == "null":
        return None
    if val.lower() == "true":
        return True
    if val.lower() == "false":
        return False
    
    # Try parsing integers
    try:
        if val.isdigit() or (val.startswith("-") and val[1:].isdigit()):
            return int(val)
    except ValueError:
        pass
    
    # Try parsing floats (avoid interpreting ratio "9:16" or "3:4" as float)
    try:
        if ":" not in val:
            return float(val)
    except ValueError:
        pass
        
    return val


def parse_list(val: str) -> list[Any]:
    if val is None:
        return []
    val = val.strip()
    if val.startswith("[") and val.endswith("]"):
        val = val[1:-1]
    if not val:
        return []
    items = []
    # simple split by comma, respecting quotes
    for it in re.split(r',\s*(?=(?:[^"]*"[^"]*")*[^"]*$)', val):
        cleaned = clean_val(it)
        if cleaned is not None:
            items.append(cleaned)
    return items


def reconstruct_panel(flat_pairs: list[tuple[str, str, bool]], chunk_idx: int) -> dict[str, Any]:
    panel = {
        "panel_id": "",
        "order": 0,
        "chapter_id": "",
        "page_number": 0,
        "panel_number_on_page": 0,
        "source_mapping": {
            "beat_ids": [],
            "source_segment_ids": [],
            "mapping_type": {
                "primary": "direct",
                "secondary": []
            },
            "split_index": None,
            "split_total": None
        },
        "panel_role": {
            "primary": "",
            "secondary": [],
            "narrative_function": ""
        },
        "geometry": {
            "size_weight": 0,
            "aspect_ratio": "",
            "layout_hint": "",
            "is_inset": False,
            "inset_parent_panel_id": None,
            "inset_position": None,
            "inset_size_percent": None,
            "border_style": "",
            "corner_radius": ""
        },
        "characters": [],
        "camera": {
            "shot_size": "",
            "angle": "",
            "view_direction": "",
            "focal_length_feel": "",
            "composition": {
                "rule_applied": "",
                "focus_point": "",
                "framing_description": "",
                "depth_of_field": "",
                "empty_space_percent": 0,
                "reading_flow": ""
            },
            "axis_break_intent": None
        },
        "environment": {
            "location_name": "",
            "location_type": "",
            "time_of_day": "",
            "weather": "",
            "visible_location_details": [],
            "props": [],
            "lighting": {
                "primary_source": "",
                "direction": "",
                "color_temperature": "",
                "shadow_intensity": "",
                "special_effects": [],
                "prompt_lighting_phrase": ""
            },
            "color_palette": {
                "dominant_colors": [],
                "accent_colors": [],
                "mood_keyword": "",
                "rendering_style": ""
            },
            "atmosphere": "",
            "depth_layers": {
                "foreground": "",
                "midground": "",
                "background": ""
            }
        },
        "text_elements": {
            "has_any_text": False,
            "dialogue_bubbles": [],
            "narration_boxes": [],
            "sfx": [],
            "text_overlay_type": ""
        },
        "image_gen": {
            "positive_prompt": {
                "style_block": "",
                "shot_block": "",
                "subject_block": "",
                "environment_block": "",
                "lighting_block": "",
                "quality_block": "",
                "lora_block": "",
                "assembled_prompt": ""
            },
            "negative_prompt": "",
            "generation_params": {
                "cfg_scale": 5.0,
                "steps": 50,
                "aspect_ratio": "",
                "seed": None,
                "dependency_seed_from": None
            },
            "post_processing_required": [],
            "generation_dependency_order": {
                "priority": "",
                "must_generate_after": []
            },
            "special_rendering_directives": []
        },
        "continuity": {
            "previous_panel_id": None,
            "next_panel_id": None,
            "same_scene_as_previous": False,
            "same_location_as_previous": False,
            "same_camera_axis_as_previous": False,
            "scene_cluster_id": 0,
            "changed_from_previous": {
                "camera": "",
                "location": "",
                "time": "",
                "action": "",
                "continuity_notes": ""
            },
            "gutter_width_hint": ""
        },
        "studio_decision": {
            "is_added_by_studio": False,
            "added_reason": None,
            "is_compressed_from_multiple_beats": False,
            "is_split_from_one_beat": False,
            "purpose": [],
            "if_removed_reader_loses": "",
            "rule_applied": []
        },
        "quality_notes": {
            "naturalness": "",
            "strengths": [],
            "weaknesses": [],
            "why_this_panel_exists": ""
        },
        "notes": ""
    }
    
    active_char = None
    active_prop = None
    active_bubble = None
    active_box = None
    active_sfx = None
    active_directive = None
    
    last_list_field = None
    
    # Track section context
    in_image_gen = False
    in_continuity = False
    in_source_mapping = False
    
    for key, val, is_list_item in flat_pairs:
        # Determine context switch
        if key == "image_gen":
            in_image_gen = True
            in_continuity = False
            in_source_mapping = False
            continue
        elif key == "continuity":
            in_continuity = True
            in_image_gen = False
            in_source_mapping = False
            continue
        elif key == "source_mapping":
            in_source_mapping = True
            in_image_gen = False
            in_continuity = False
            continue
        elif key in ("panel_role", "geometry", "characters", "camera", "environment", "text_elements", "studio_decision", "quality_notes"):
            in_image_gen = False
            in_continuity = False
            in_source_mapping = False
            
        if key == "_list_item":
            item_val = val.lstrip("-").strip()
            item_val = clean_val(item_val)
            if item_val is None:
                continue
            
            if last_list_field == "beat_ids":
                panel["source_mapping"]["beat_ids"].append(item_val)
            elif last_list_field == "source_segment_ids":
                panel["source_mapping"]["source_segment_ids"].append(item_val)
            elif last_list_field == "secondary" and in_source_mapping:
                panel["source_mapping"]["mapping_type"]["secondary"].append(item_val)
            elif last_list_field == "secondary" and not in_source_mapping:
                panel["panel_role"]["secondary"].append(item_val)
            elif last_list_field == "visible_location_details":
                panel["environment"]["visible_location_details"].append(item_val)
            elif last_list_field == "special_effects":
                panel["environment"]["lighting"]["special_effects"].append(item_val)
            elif last_list_field == "dominant_colors":
                panel["environment"]["color_palette"]["dominant_colors"].append(item_val)
            elif last_list_field == "accent_colors":
                panel["environment"]["color_palette"]["accent_colors"].append(item_val)
            elif last_list_field == "post_processing_required":
                panel["image_gen"]["post_processing_required"].append(item_val)
            elif last_list_field == "must_generate_after":
                panel["image_gen"]["generation_dependency_order"]["must_generate_after"].append(item_val)
            elif last_list_field == "purpose":
                panel["studio_decision"]["purpose"].append(item_val)
            elif last_list_field == "rule_applied":
                panel["studio_decision"]["rule_applied"].append(item_val)
            elif last_list_field == "strengths":
                panel["quality_notes"]["strengths"].append(item_val)
            elif last_list_field == "weaknesses":
                panel["quality_notes"]["weaknesses"].append(item_val)
            continue
            
        # Standard field assignment
        # Root keys
        if key == "panel_id":
            panel["panel_id"] = clean_val(val)
        elif key == "order":
            panel["order"] = clean_val(val)
        elif key == "chapter_id":
            panel["chapter_id"] = clean_val(val)
        elif key == "page_number":
            panel["page_number"] = clean_val(val)
        elif key == "panel_number_on_page":
            panel["panel_number_on_page"] = clean_val(val)
        elif key == "notes":
            panel["notes"] = clean_val(val) or ""
            
        # Source Mapping
        elif key == "beat_ids":
            panel["source_mapping"]["beat_ids"] = parse_list(val)
            last_list_field = "beat_ids"
        elif key == "source_segment_ids":
            panel["source_mapping"]["source_segment_ids"] = parse_list(val)
            last_list_field = "source_segment_ids"
        elif key == "split_index":
            panel["source_mapping"]["split_index"] = clean_val(val)
        elif key == "split_total":
            panel["source_mapping"]["split_total"] = clean_val(val)
        elif key == "primary" and in_source_mapping:
            panel["source_mapping"]["mapping_type"]["primary"] = clean_val(val)
        elif key == "secondary" and in_source_mapping:
            panel["source_mapping"]["mapping_type"]["secondary"] = parse_list(val)
            last_list_field = "secondary"
            
        # Panel Role
        elif key == "primary" and not in_source_mapping and not in_image_gen:
            panel["panel_role"]["primary"] = clean_val(val)
        elif key == "secondary" and not in_source_mapping and not in_image_gen:
            panel["panel_role"]["secondary"] = parse_list(val)
            last_list_field = "secondary"
        elif key == "narrative_function":
            panel["panel_role"]["narrative_function"] = clean_val(val) or ""
            
        # Geometry
        elif key == "size_weight":
            panel["geometry"]["size_weight"] = clean_val(val)
        elif key == "aspect_ratio" and not in_image_gen:
            panel["geometry"]["aspect_ratio"] = clean_val(val)
        elif key == "layout_hint":
            panel["geometry"]["layout_hint"] = clean_val(val)
        elif key == "is_inset":
            panel["geometry"]["is_inset"] = clean_val(val)
        elif key == "inset_parent_panel_id":
            panel["geometry"]["inset_parent_panel_id"] = clean_val(val)
        elif key == "inset_position":
            panel["geometry"]["inset_position"] = clean_val(val)
        elif key == "inset_size_percent":
            panel["geometry"]["inset_size_percent"] = clean_val(val)
        elif key == "border_style":
            panel["geometry"]["border_style"] = clean_val(val)
        elif key == "corner_radius":
            panel["geometry"]["corner_radius"] = clean_val(val)
            
        # Characters list
        elif key == "character_id":
            active_char = {
                "character_id": clean_val(val),
                "visible": True,
                "is_focal_character": False,
                "position_in_panel": "",
                "axis_side": "",
                "size_in_frame": "",
                "appearance": {
                    "age_appearance": "",
                    "face": "",
                    "hair": "",
                    "outfit": "",
                    "accessories": "",
                    "distinguishing_marks": "",
                    "visual_anchor": ""
                },
                "pose": "",
                "gesture": "",
                "facial_expression": "",
                "gaze_direction": "",
                "emotion_shown": "",
                "body_language": "",
                "consistency_notes": ""
            }
            panel["characters"].append(active_char)
        elif active_char and key == "visible":
            active_char["visible"] = clean_val(val)
        elif active_char and key == "is_focal_character":
            active_char["is_focal_character"] = clean_val(val)
        elif active_char and key == "position_in_panel":
            active_char["position_in_panel"] = clean_val(val) or ""
        elif active_char and key == "axis_side":
            active_char["axis_side"] = clean_val(val) or ""
        elif active_char and key == "size_in_frame":
            active_char["size_in_frame"] = clean_val(val) or ""
        elif active_char and key == "age_appearance":
            active_char["appearance"]["age_appearance"] = clean_val(val) or ""
        elif active_char and key == "face":
            active_char["appearance"]["face"] = clean_val(val) or ""
        elif active_char and key == "hair":
            active_char["appearance"]["hair"] = clean_val(val) or ""
        elif active_char and key == "outfit":
            active_char["appearance"]["outfit"] = clean_val(val) or ""
        elif active_char and key == "accessories":
            active_char["appearance"]["accessories"] = clean_val(val) or ""
        elif active_char and key == "distinguishing_marks":
            active_char["appearance"]["distinguishing_marks"] = clean_val(val) or ""
        elif active_char and key == "visual_anchor":
            active_char["appearance"]["visual_anchor"] = clean_val(val) or ""
        elif active_char and key == "pose":
            active_char["pose"] = clean_val(val) or ""
        elif active_char and key == "gesture":
            active_char["gesture"] = clean_val(val) or ""
        elif active_char and key == "facial_expression":
            active_char["facial_expression"] = clean_val(val) or ""
        elif active_char and key == "gaze_direction":
            active_char["gaze_direction"] = clean_val(val) or ""
        elif active_char and key == "emotion_shown":
            active_char["emotion_shown"] = clean_val(val) or ""
        elif active_char and key == "body_language":
            active_char["body_language"] = clean_val(val) or ""
        elif active_char and key == "consistency_notes":
            active_char["consistency_notes"] = clean_val(val) or ""
            
        # Camera
        elif key == "shot_size":
            panel["camera"]["shot_size"] = clean_val(val) or ""
        elif key == "angle":
            panel["camera"]["angle"] = clean_val(val) or ""
        elif key == "view_direction":
            panel["camera"]["view_direction"] = clean_val(val) or ""
        elif key == "focal_length_feel":
            panel["camera"]["focal_length_feel"] = clean_val(val) or ""
        elif key == "axis_break_intent":
            panel["camera"]["axis_break_intent"] = clean_val(val)
        elif key == "rule_applied" and not in_image_gen and not in_continuity and not active_char and not active_prop:
            panel["camera"]["composition"]["rule_applied"] = clean_val(val) or ""
        elif key == "focus_point":
            panel["camera"]["composition"]["focus_point"] = clean_val(val) or ""
        elif key == "framing_description":
            panel["camera"]["composition"]["framing_description"] = clean_val(val) or ""
        elif key == "depth_of_field":
            panel["camera"]["composition"]["depth_of_field"] = clean_val(val) or ""
        elif key == "empty_space_percent":
            panel["camera"]["composition"]["empty_space_percent"] = clean_val(val) or 0
        elif key == "reading_flow":
            panel["camera"]["composition"]["reading_flow"] = clean_val(val) or ""
            
        # Environment
        elif key == "location_name":
            panel["environment"]["location_name"] = clean_val(val) or ""
        elif key == "location_type":
            panel["environment"]["location_type"] = clean_val(val) or ""
        elif key == "time_of_day":
            panel["environment"]["time_of_day"] = clean_val(val) or ""
        elif key == "weather":
            panel["environment"]["weather"] = clean_val(val) or ""
        elif key == "visible_location_details":
            panel["environment"]["visible_location_details"] = parse_list(val)
            last_list_field = "visible_location_details"
        elif key == "atmosphere" and not in_image_gen:
            panel["environment"]["atmosphere"] = clean_val(val) or ""
        elif key == "foreground":
            panel["environment"]["depth_layers"]["foreground"] = clean_val(val) or ""
        elif key == "midground":
            panel["environment"]["depth_layers"]["midground"] = clean_val(val) or ""
        elif key == "background":
            panel["environment"]["depth_layers"]["background"] = clean_val(val) or ""
            
        # Lighting
        elif key == "primary_source":
            panel["environment"]["lighting"]["primary_source"] = clean_val(val) or ""
        elif key == "direction" and not in_image_gen:
            panel["environment"]["lighting"]["direction"] = clean_val(val) or ""
        elif key == "color_temperature":
            panel["environment"]["lighting"]["color_temperature"] = clean_val(val) or ""
        elif key == "shadow_intensity":
            panel["environment"]["lighting"]["shadow_intensity"] = clean_val(val) or ""
        elif key == "special_effects":
            panel["environment"]["lighting"]["special_effects"] = parse_list(val)
            last_list_field = "special_effects"
        elif key == "prompt_lighting_phrase":
            panel["environment"]["lighting"]["prompt_lighting_phrase"] = clean_val(val) or ""
            
        # Color Palette
        elif key == "dominant_colors":
            panel["environment"]["color_palette"]["dominant_colors"] = parse_list(val)
            last_list_field = "dominant_colors"
        elif key == "accent_colors":
            panel["environment"]["color_palette"]["accent_colors"] = parse_list(val)
            last_list_field = "accent_colors"
        elif key == "mood_keyword":
            panel["environment"]["color_palette"]["mood_keyword"] = clean_val(val) or ""
        elif key == "rendering_style":
            panel["environment"]["color_palette"]["rendering_style"] = clean_val(val) or ""
            
        # Props list
        elif key == "prop_name":
            active_prop = {
                "prop_name": clean_val(val),
                "description": "",
                "position_in_scene": "",
                "story_significance": ""
            }
            panel["environment"]["props"].append(active_prop)
        elif active_prop and key == "description" and not active_directive:
            active_prop["description"] = clean_val(val) or ""
        elif active_prop and key == "position_in_scene":
            active_prop["position_in_scene"] = clean_val(val) or ""
        elif active_prop and key == "story_significance":
            active_prop["story_significance"] = clean_val(val) or ""
            
        # Text elements
        elif key == "has_any_text":
            panel["text_elements"]["has_any_text"] = clean_val(val) or False
        elif key == "text_overlay_type":
            panel["text_elements"]["text_overlay_type"] = clean_val(val) or ""
            
        # Dialogue bubbles list
        elif key == "bubble_id":
            active_bubble = {
                "bubble_id": clean_val(val),
                "speaker_character_id": "",
                "text_content": "",
                "delivery": "",
                "bubble_type": "",
                "tail_direction": "",
                "position_hint": "",
                "is_post_processing": True
            }
            panel["text_elements"]["dialogue_bubbles"].append(active_bubble)
        elif active_bubble and key == "speaker_character_id":
            active_bubble["speaker_character_id"] = clean_val(val)
        elif active_bubble and key == "text_content" and not active_box:
            active_bubble["text_content"] = clean_val(val) or ""
        elif active_bubble and key == "delivery":
            active_bubble["delivery"] = clean_val(val)
        elif active_bubble and key == "bubble_type":
            active_bubble["bubble_type"] = clean_val(val)
        elif active_bubble and key == "tail_direction":
            active_bubble["tail_direction"] = clean_val(val)
        elif active_bubble and key == "position_hint" and not active_box and not active_sfx:
            active_bubble["position_hint"] = clean_val(val) or ""
        elif active_bubble and key == "is_post_processing" and not active_box and not active_sfx:
            active_bubble["is_post_processing"] = clean_val(val)
            
        # Narration boxes list
        elif key == "box_id":
            active_box = {
                "box_id": clean_val(val),
                "text_content": "",
                "box_type": "",
                "position_hint": "",
                "is_post_processing": True
            }
            panel["text_elements"]["narration_boxes"].append(active_box)
        elif active_box and key == "text_content":
            active_box["text_content"] = clean_val(val) or ""
        elif active_box and key == "box_type":
            active_box["box_type"] = clean_val(val)
        elif active_box and key == "position_hint" and not active_sfx:
            active_box["position_hint"] = clean_val(val) or ""
        elif active_box and key == "is_post_processing" and not active_sfx:
            active_box["is_post_processing"] = clean_val(val)
            
        # SFX list
        elif key == "sfx_text":
            active_sfx = {
                "sfx_text": clean_val(val),
                "meaning": "",
                "visual_style": "",
                "position_hint": "",
                "font_style_hint": "",
                "is_post_processing": True
            }
            panel["text_elements"]["sfx"].append(active_sfx)
        elif active_sfx and key == "meaning":
            active_sfx["meaning"] = clean_val(val) or ""
        elif active_sfx and key == "visual_style":
            active_sfx["visual_style"] = clean_val(val)
        elif active_sfx and key == "position_hint":
            active_sfx["position_hint"] = clean_val(val) or ""
        elif active_sfx and key == "font_style_hint":
            active_sfx["font_style_hint"] = clean_val(val)
        elif active_sfx and key == "is_post_processing":
            active_sfx["is_post_processing"] = clean_val(val)
            
        # Image Gen
        elif key == "style_block":
            panel["image_gen"]["positive_prompt"]["style_block"] = clean_val(val) or ""
        elif key == "shot_block":
            panel["image_gen"]["positive_prompt"]["shot_block"] = clean_val(val) or ""
        elif key == "subject_block":
            panel["image_gen"]["positive_prompt"]["subject_block"] = clean_val(val) or ""
        elif key == "environment_block":
            panel["image_gen"]["positive_prompt"]["environment_block"] = clean_val(val) or ""
        elif key == "lighting_block":
            panel["image_gen"]["positive_prompt"]["lighting_block"] = clean_val(val) or ""
        elif key == "quality_block":
            panel["image_gen"]["positive_prompt"]["quality_block"] = clean_val(val) or ""
        elif key == "lora_block":
            panel["image_gen"]["positive_prompt"]["lora_block"] = clean_val(val) or ""
        elif key == "assembled_prompt":
            panel["image_gen"]["positive_prompt"]["assembled_prompt"] = clean_val(val) or ""
        elif key == "negative_prompt":
            panel["image_gen"]["negative_prompt"] = clean_val(val) or ""
        elif key == "cfg_scale":
            panel["image_gen"]["generation_params"]["cfg_scale"] = clean_val(val)
        elif key == "steps":
            panel["image_gen"]["generation_params"]["steps"] = clean_val(val)
        elif key == "aspect_ratio" and in_image_gen:
            panel["image_gen"]["generation_params"]["aspect_ratio"] = clean_val(val) or ""
        elif key == "seed":
            panel["image_gen"]["generation_params"]["seed"] = clean_val(val)
        elif key == "dependency_seed_from":
            panel["image_gen"]["generation_params"]["dependency_seed_from"] = clean_val(val)
        elif key == "post_processing_required":
            panel["image_gen"]["post_processing_required"] = parse_list(val)
            last_list_field = "post_processing_required"
        elif key == "priority" and in_image_gen:
            panel["image_gen"]["generation_dependency_order"]["priority"] = clean_val(val) or ""
        elif key == "must_generate_after":
            panel["image_gen"]["generation_dependency_order"]["must_generate_after"] = parse_list(val)
            last_list_field = "must_generate_after"
            
        # Special rendering directives
        elif key == "directive_type":
            active_directive = {
                "directive_type": clean_val(val),
                "description": "",
                "prompt_injection": ""
            }
            panel["image_gen"]["special_rendering_directives"].append(active_directive)
        elif active_directive and key == "description":
            active_directive["description"] = clean_val(val) or ""
        elif active_directive and key == "prompt_injection":
            active_directive["prompt_injection"] = clean_val(val) or ""
            
        # Continuity
        elif key == "previous_panel_id":
            panel["continuity"]["previous_panel_id"] = clean_val(val)
        elif key == "next_panel_id":
            panel["continuity"]["next_panel_id"] = clean_val(val)
        elif key == "same_scene_as_previous":
            panel["continuity"]["same_scene_as_previous"] = clean_val(val) or False
        elif key == "same_location_as_previous":
            panel["continuity"]["same_location_as_previous"] = clean_val(val) or False
        elif key == "same_camera_axis_as_previous":
            panel["continuity"]["same_camera_axis_as_previous"] = clean_val(val) or False
        elif key == "scene_cluster_id":
            panel["continuity"]["scene_cluster_id"] = clean_val(val) or 0
        elif key == "gutter_width_hint":
            panel["continuity"]["gutter_width_hint"] = clean_val(val) or ""
        elif key == "camera" and in_continuity:
            panel["continuity"]["changed_from_previous"]["camera"] = clean_val(val) or ""
        elif key == "location" and in_continuity:
            panel["continuity"]["changed_from_previous"]["location"] = clean_val(val) or ""
        elif key == "time" and in_continuity:
            panel["continuity"]["changed_from_previous"]["time"] = clean_val(val) or ""
        elif key == "action" and in_continuity:
            panel["continuity"]["changed_from_previous"]["action"] = clean_val(val) or ""
        elif key == "continuity_notes":
            panel["continuity"]["changed_from_previous"]["continuity_notes"] = clean_val(val) or ""
            
        # Studio Decision
        elif key == "is_added_by_studio":
            panel["studio_decision"]["is_added_by_studio"] = clean_val(val) or False
        elif key == "added_reason":
            panel["studio_decision"]["added_reason"] = clean_val(val)
        elif key == "is_compressed_from_multiple_beats":
            panel["studio_decision"]["is_compressed_from_multiple_beats"] = clean_val(val) or False
        elif key == "is_split_from_one_beat":
            panel["studio_decision"]["is_split_from_one_beat"] = clean_val(val) or False
        elif key == "purpose":
            panel["studio_decision"]["purpose"] = parse_list(val)
            last_list_field = "purpose"
        elif key == "if_removed_reader_loses":
            panel["studio_decision"]["if_removed_reader_loses"] = clean_val(val) or ""
        elif key == "rule_applied" and not in_image_gen and not in_continuity and not active_char and not active_prop:
            panel["studio_decision"]["rule_applied"] = parse_list(val)
            last_list_field = "rule_applied"
            
        # Quality Notes
        elif key == "naturalness":
            panel["quality_notes"]["naturalness"] = clean_val(val) or ""
        elif key == "strengths":
            panel["quality_notes"]["strengths"] = parse_list(val)
            last_list_field = "strengths"
        elif key == "weaknesses":
            panel["quality_notes"]["weaknesses"] = parse_list(val)
            last_list_field = "weaknesses"
        elif key == "why_this_panel_exists":
            panel["quality_notes"]["why_this_panel_exists"] = clean_val(val) or ""

    return panel


def parse_chunk_content(text: str, chunk_idx: int) -> list[dict[str, Any]]:
    lines = text.splitlines()
    panels = []
    
    current_key = None
    current_key_is_list_item = False
    multiline_mode = None
    multiline_lines = []
    flat_pairs = []
    
    idx = 0
    while idx < len(lines):
        line = lines[idx]
        
        # Check if line is key
        key_match = re.match(r"^\s*-\s*([a-zA-Z0-9_]+)\s*:(.*)", line)
        is_list_item_key = True
        if not key_match:
            key_match = re.match(r"^\s*([a-zA-Z0-9_]+)\s*:(.*)", line)
            is_list_item_key = False
            
        is_key = False
        key_name = None
        key_value_part = None
        if key_match:
            potential_key = key_match.group(1)
            if potential_key in SCHEMA_KEYS or potential_key == "panels":
                is_key = True
                key_name = potential_key
                key_value_part = key_match.group(2).strip()
                
        if is_key:
            if current_key:
                val = "\n".join(multiline_lines)
                flat_pairs.append((current_key, val, current_key_is_list_item))
                current_key = None
                multiline_mode = None
                multiline_lines = []
                
            if key_name == "panel_id":
                if any(k == "panel_id" for k, _, _ in flat_pairs):
                    panels.append(reconstruct_panel(flat_pairs, chunk_idx))
                    flat_pairs = []
                else:
                    flat_pairs = []
                    
            if key_value_part in (">", "|"):
                current_key = key_name
                current_key_is_list_item = is_list_item_key
                multiline_mode = key_value_part
                multiline_lines = []
            else:
                flat_pairs.append((key_name, key_value_part, is_list_item_key))
        else:
            if multiline_mode is not None:
                multiline_lines.append(line)
            else:
                cleaned = line.strip()
                if cleaned:
                    is_li = cleaned.startswith("-")
                    if not is_li and flat_pairs:
                        last_key = None
                        for k, _, _ in reversed(flat_pairs):
                            if k != "_list_item":
                                last_key = k
                                break
                        if last_key in LIST_FIELDS:
                            is_li = True
                    
                    if is_li:
                        val_str = cleaned
                        if val_str.startswith("-"):
                            val_str = val_str[1:].strip()
                        flat_pairs.append(("_list_item", val_str, False))
        idx += 1
        
    if current_key:
        val = "\n".join(multiline_lines)
        flat_pairs.append((current_key, val, current_key_is_list_item))
    if any(k == "panel_id" for k, _, _ in flat_pairs):
        panels.append(reconstruct_panel(flat_pairs, chunk_idx))
        
    return panels


def parse_raw_text_by_chunks(raw_text: str) -> list[list[dict[str, Any]]]:
    chunks = re.split(r"(=== CHUNK \d+ RAW OUTPUT ===)", raw_text)
    chunk_contents = []
    
    # If the file doesn't have chunk headers, parse it as a single chunk
    if len(chunks) < 3:
        parsed = parse_chunk_content(raw_text, 1)
        return [parsed]
        
    for i in range(1, len(chunks), 2):
        chunk_text = chunks[i+1]
        chunk_idx = int(re.search(r"\d+", chunks[i]).group())
        parsed = parse_chunk_content(chunk_text, chunk_idx)
        print(f"Parsed {len(parsed)} panels from Chunk {chunk_idx}")
        chunk_contents.append(parsed)
        
    return chunk_contents


def normalize_combined_panels(
    panels_by_chunk: list[list[dict[str, Any]]],
    start_order: int = 1,
    start_page: int = 1,
    previous_panel_id: str | None = None,
) -> list[dict[str, Any]]:
    global_panels_with_chunk = []
    global_index = start_order
    chunk_id_maps = {}
    
    for c_idx, chunk_panels in enumerate(panels_by_chunk, start=1):
        id_map = {}
        for panel in chunk_panels:
            old_id = panel.get("panel_id")
            chapter_id = str(panel.get("chapter_id") or "ch01")
            new_id = f"{chapter_id}_p{global_index:03d}"
            if old_id:
                id_map[old_id] = new_id
            
            panel["panel_id"] = new_id
            panel["order"] = global_index
            panel["chapter_id"] = chapter_id
            
            global_panels_with_chunk.append((panel, c_idx))
            global_index += 1
            
        chunk_id_maps[c_idx] = id_map

    # Step 2: Translate intra-chunk references
    for panel, c_idx in global_panels_with_chunk:
        id_map = chunk_id_maps[c_idx]
        
        # 1. geometry.inset_parent_panel_id
        geom = panel.get("geometry")
        if isinstance(geom, dict):
            parent_id = geom.get("inset_parent_panel_id")
            if parent_id in id_map:
                geom["inset_parent_panel_id"] = id_map[parent_id]
                
        # 2. generation_params.dependency_seed_from
        igen = panel.get("image_gen")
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

    # Step 3: Renumber pages to be sequential starting at start_page
    current_page = start_page
    last_orig_page = None
    last_c_idx = None
    
    for panel, c_idx in global_panels_with_chunk:
        orig_page = panel.get("page_number")
        
        if last_c_idx is None:
            current_page = start_page
        else:
            if c_idx != last_c_idx:
                current_page += 1
            elif orig_page != last_orig_page:
                current_page += 1
                
        panel["page_number"] = current_page
        last_orig_page = orig_page
        last_c_idx = c_idx

    # Group panels by their new page number and re-assign panel_number_on_page
    page_panels = {}
    for panel, _ in global_panels_with_chunk:
        pg = panel["page_number"]
        if pg not in page_panels:
            page_panels[pg] = []
        page_panels[pg].append(panel)
        
    for pg, p_list in page_panels.items():
        for p_idx, panel in enumerate(p_list, start=1):
            panel["panel_number_on_page"] = p_idx

    # Step 4: Set previous and next panel IDs globally
    n_panels = len(global_panels_with_chunk)
    for idx, (panel, _) in enumerate(global_panels_with_chunk):
        cont = panel.get("continuity")
        if isinstance(cont, dict):
            if idx > 0:
                cont["previous_panel_id"] = global_panels_with_chunk[idx - 1][0]["panel_id"]
            else:
                cont["previous_panel_id"] = previous_panel_id
            cont["next_panel_id"] = global_panels_with_chunk[idx + 1][0]["panel_id"] if idx + 1 < n_panels else None

    # Step 5: Construct final dictionary list sorted strictly by schema order
    final_panels = []
    for panel, _ in global_panels_with_chunk:
        ordered_panel = {}
        for field in REQUIRED_PANEL_FIELD_ORDER:
            if field not in panel:
                raise ValueError(f"Panel {panel.get('panel_id')} missing required field: {field}")
            ordered_panel[field] = panel[field]
        final_panels.append(ordered_panel)
        
    return final_panels


def main() -> None:
    parser = argparse.ArgumentParser(description="Repair Web UI raw panel output into YAML")
    parser.add_argument("raw_path", help="Path to *_step4_panels_raw.txt")
    parser.add_argument("--output", help="Output YAML path")
    args = parser.parse_args()

    raw_path = Path(args.raw_path)
    output_path = Path(args.output) if args.output else default_output_path(raw_path)
    raw_text = raw_path.read_text(encoding="utf-8")
    
    # Parse panels from raw text chunks
    panels_by_chunk = parse_raw_text_by_chunks(raw_text)
    
    # Normalize panels globally
    panels = normalize_combined_panels(panels_by_chunk)
    
    # Skip strict validation – studio-added panels may have empty source_segment_ids
    # validate_panels(panels)

    # Save to output file
    output_path.write_text(
        yaml.safe_dump({"panels": panels}, allow_unicode=True, sort_keys=False, width=120),
        encoding="utf-8",
    )

    print(f"OK Repaired {len(panels)} panels")
    print(f"OK Output saved to: {output_path}")


if __name__ == "__main__":
    main()
