"""
Layout Engine Service — Phase 3: Storyboarding & ControlNet Control.

Handles:
1. Page layout composition (panel placement on pages)
2. ControlNet selection based on camera angles
3. Regional prompting for multi-character panels
4. Pose template library management
5. Background consistency via cached depth/canny maps
"""

import logging
import uuid
from typing import Optional
from enum import Enum

from ..schemas_manga import (
    Panel,
    PanelScript,
    PanelLayout,
    CameraAngle,
    CharacterInFrame,
    MangaStyle,
)

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────
# ControlNet Types & Mapping
# ─────────────────────────────────────────────

class ControlNetType(str, Enum):
    OPENPOSE = "openpose"
    CANNY = "canny"
    DEPTH = "depth"
    LINEART = "lineart"
    SOFTEDGE = "softedge"
    NONE = "none"


# Camera angle → which ControlNets to use + weights
CAMERA_CONTROLNET_MAP: dict[CameraAngle, list[dict]] = {
    CameraAngle.CLOSE_UP: [
        # Close-ups: no pose needed, optional lineart for face detail
        {"type": ControlNetType.NONE, "weight": 0.0},
    ],
    CameraAngle.MEDIUM_SHOT: [
        {"type": ControlNetType.OPENPOSE, "weight": 0.7, "note": "upper body pose"},
    ],
    CameraAngle.WIDE_SHOT: [
        {"type": ControlNetType.OPENPOSE, "weight": 0.6, "note": "full body pose"},
        {"type": ControlNetType.DEPTH, "weight": 0.4, "note": "scene depth"},
    ],
    CameraAngle.BIRD_EYE: [
        {"type": ControlNetType.DEPTH, "weight": 0.7, "note": "overhead depth map"},
    ],
    CameraAngle.LOW_ANGLE: [
        {"type": ControlNetType.OPENPOSE, "weight": 0.6, "note": "low perspective pose"},
    ],
    CameraAngle.OVER_SHOULDER: [
        {"type": ControlNetType.OPENPOSE, "weight": 0.7, "note": "two-person pose"},
    ],
    CameraAngle.DUTCH_ANGLE: [
        {"type": ControlNetType.OPENPOSE, "weight": 0.5, "note": "tilted pose"},
        {"type": ControlNetType.LINEART, "weight": 0.3, "note": "tilted composition"},
    ],
}


# ─────────────────────────────────────────────
# Pose Template Library
# ─────────────────────────────────────────────

# Pre-built pose templates for common manga scenarios.
# In production, these reference actual OpenPose skeleton images
# stored on the RunPod volume.
POSE_TEMPLATES: dict[str, dict] = {
    # Single character poses
    "standing_neutral": {
        "id": "pose_stand_neutral",
        "description": "Standing upright, arms at sides",
        "characters": 1,
        "camera": ["medium_shot", "wide_shot"],
        "skeleton_path": "/runpod-volume/poses/standing_neutral.png",
    },
    "sitting_table": {
        "id": "pose_sit_table",
        "description": "Sitting at a table, hands on surface",
        "characters": 1,
        "camera": ["medium_shot"],
        "skeleton_path": "/runpod-volume/poses/sitting_table.png",
    },
    "running": {
        "id": "pose_running",
        "description": "Running forward, dynamic pose",
        "characters": 1,
        "camera": ["wide_shot", "medium_shot"],
        "skeleton_path": "/runpod-volume/poses/running.png",
    },
    "fighting_punch": {
        "id": "pose_fight_punch",
        "description": "Throwing a punch, combat stance",
        "characters": 1,
        "camera": ["medium_shot", "low_angle"],
        "skeleton_path": "/runpod-volume/poses/fighting_punch.png",
    },
    "looking_away": {
        "id": "pose_look_away",
        "description": "Standing, looking to the side pensively",
        "characters": 1,
        "camera": ["medium_shot", "close_up"],
        "skeleton_path": "/runpod-volume/poses/looking_away.png",
    },
    # Two character poses
    "conversation_facing": {
        "id": "pose_convo_face",
        "description": "Two people facing each other, talking",
        "characters": 2,
        "camera": ["medium_shot", "wide_shot"],
        "skeleton_path": "/runpod-volume/poses/conversation_facing.png",
    },
    "conversation_side": {
        "id": "pose_convo_side",
        "description": "Two people side by side",
        "characters": 2,
        "camera": ["medium_shot", "wide_shot"],
        "skeleton_path": "/runpod-volume/poses/conversation_side.png",
    },
    "confrontation": {
        "id": "pose_confront",
        "description": "Two people in tense standoff",
        "characters": 2,
        "camera": ["wide_shot", "dutch_angle"],
        "skeleton_path": "/runpod-volume/poses/confrontation.png",
    },
    # Expression close-ups (no skeleton needed)
    "face_neutral": {
        "id": "pose_face_neutral",
        "description": "Neutral face close-up",
        "characters": 1,
        "camera": ["close_up"],
        "skeleton_path": None,
    },
    "face_angry": {
        "id": "pose_face_angry",
        "description": "Angry expression close-up",
        "characters": 1,
        "camera": ["close_up"],
        "skeleton_path": None,
    },
    "face_surprised": {
        "id": "pose_face_surprised",
        "description": "Shocked/surprised expression",
        "characters": 1,
        "camera": ["close_up"],
        "skeleton_path": None,
    },
}


# ─────────────────────────────────────────────
# Background Cache (location consistency)
# ─────────────────────────────────────────────

# Stores cached depth/canny maps per location so backgrounds
# stay consistent across panels in the same scene.
_bg_cache: dict[str, dict] = {}  # location_id -> {"depth_b64": ..., "canny_b64": ...}


def cache_background(location_id: str, depth_b64: str = None, canny_b64: str = None):
    """Cache background control maps for a location."""
    entry = _bg_cache.get(location_id, {})
    if depth_b64:
        entry["depth_b64"] = depth_b64
    if canny_b64:
        entry["canny_b64"] = canny_b64
    _bg_cache[location_id] = entry
    logger.info(f"Cached background maps for location {location_id}")


def get_cached_background(location_id: str) -> Optional[dict]:
    """Get cached background maps for a location."""
    return _bg_cache.get(location_id)


def clear_background_cache(location_id: str = None):
    """Clear background cache for a location or all."""
    if location_id:
        _bg_cache.pop(location_id, None)
    else:
        _bg_cache.clear()


# ─────────────────────────────────────────────
# Regional Prompting
# ─────────────────────────────────────────────

def build_regional_prompts(characters: list[CharacterInFrame], width: int, height: int) -> list[dict]:
    """
    Build regional prompt masks for multi-character panels.
    Splits the frame into regions based on character positions
    to prevent AI from mixing character features.

    Returns list of regions with masks and per-region prompts.
    """
    if len(characters) <= 1:
        return []  # No regional prompting needed for single character

    regions = []
    position_map = {
        "left": (0, 0, width // 2, height),
        "right": (width // 2, 0, width, height),
        "center": (width // 4, 0, 3 * width // 4, height),
        "background": (0, 0, width, height),  # Full frame, lower weight
    }

    for char in characters:
        pos = char.position if char.position in position_map else "center"
        bbox = position_map[pos]

        regions.append({
            "char_id": char.id,
            "position": pos,
            "bbox": {"x1": bbox[0], "y1": bbox[1], "x2": bbox[2], "y2": bbox[3]},
            "prompt_suffix": f"{char.action}, {char.expression} expression",
            "weight": 0.5 if pos == "background" else 1.0,
        })

    return regions


# ─────────────────────────────────────────────
# Panel Layout on Page
# ─────────────────────────────────────────────

# Standard page dimensions (pixels)
PAGE_CONFIGS = {
    "webtoon": {"width": 800, "height": None, "scroll": True, "gutter": 20},
    "manga_2col": {"width": 1200, "height": 1800, "scroll": False, "gutter": 15},
    "manga_4panel": {"width": 1200, "height": 1800, "scroll": False, "gutter": 15},
}

# Panel size multipliers relative to page width
LAYOUT_SIZES = {
    PanelLayout.WIDE:  {"w_ratio": 1.0,  "h_ratio": 0.4},
    PanelLayout.HALF:  {"w_ratio": 0.5,  "h_ratio": 0.35},
    PanelLayout.THIRD: {"w_ratio": 0.333, "h_ratio": 0.35},
    PanelLayout.TALL:  {"w_ratio": 0.5,  "h_ratio": 0.6},
    PanelLayout.SMALL: {"w_ratio": 0.333, "h_ratio": 0.25},
}


def compute_panel_dimensions(layout_hint: PanelLayout, page_width: int = 800) -> dict:
    """Compute pixel dimensions for a panel based on layout hint."""
    sizes = LAYOUT_SIZES.get(layout_hint, LAYOUT_SIZES[PanelLayout.HALF])
    w = int(page_width * sizes["w_ratio"])
    h = int(page_width * sizes["h_ratio"])
    # Round to nearest 64 for SD compatibility
    w = max(256, (w // 64) * 64)
    h = max(256, (h // 64) * 64)
    return {"width": w, "height": h}


def compute_page_layout(panels: list[Panel], layout_type: str = "webtoon") -> list[dict]:
    """
    Compute absolute positions for all panels on their pages.

    Returns list of panel placement dicts:
    [{"panel_id": 1, "page": 1, "x": 0, "y": 0, "width": 800, "height": 320, ...}]
    """
    config = PAGE_CONFIGS.get(layout_type, PAGE_CONFIGS["webtoon"])
    page_width = config["width"]
    gutter = config["gutter"]

    placements = []
    current_y = gutter
    current_x = gutter
    row_height = 0
    current_page = 1

    for panel in panels:
        if panel.page != current_page:
            current_page = panel.page
            current_y = gutter
            current_x = gutter
            row_height = 0

        dims = compute_panel_dimensions(panel.layout_hint, page_width - 2 * gutter)

        # Check if panel fits in current row
        if current_x + dims["width"] > page_width - gutter:
            # Move to next row
            current_y += row_height + gutter
            current_x = gutter
            row_height = 0

        # Wide panels always start a new row
        if panel.layout_hint == PanelLayout.WIDE and current_x > gutter:
            current_y += row_height + gutter
            current_x = gutter
            row_height = 0
            dims["width"] = page_width - 2 * gutter

        placement = {
            "panel_id": panel.panel_id,
            "page": panel.page,
            "x": current_x,
            "y": current_y,
            "width": dims["width"],
            "height": dims["height"],
            "layout_hint": panel.layout_hint.value,
        }
        placements.append(placement)

        current_x += dims["width"] + gutter
        row_height = max(row_height, dims["height"])

    return placements


# ─────────────────────────────────────────────
# Main: Build Storyboard Config
# ─────────────────────────────────────────────

def select_pose_template(panel: Panel) -> Optional[dict]:
    """Auto-select a pose template based on panel content."""
    n_chars = len(panel.characters_in_frame)
    camera = panel.camera.angle.value if hasattr(panel.camera.angle, 'value') else str(panel.camera.angle)

    # Close-up: expression template
    if camera == "close_up" and n_chars >= 1:
        expr = panel.characters_in_frame[0].expression
        expr_map = {
            "angry": "face_angry",
            "surprised": "face_surprised",
            "shocked": "face_surprised",
        }
        key = expr_map.get(expr, "face_neutral")
        return POSE_TEMPLATES.get(key)

    # Multi-character
    if n_chars >= 2:
        actions = [c.action for c in panel.characters_in_frame]
        if any(a in ["fighting", "attacking", "punching"] for a in actions):
            return POSE_TEMPLATES.get("confrontation")
        return POSE_TEMPLATES.get("conversation_facing")

    # Single character
    if n_chars == 1:
        action = panel.characters_in_frame[0].action
        action_map = {
            "running": "running",
            "sitting": "sitting_table",
            "fighting": "fighting_punch",
            "punching": "fighting_punch",
            "looking": "looking_away",
        }
        key = action_map.get(action, "standing_neutral")
        return POSE_TEMPLATES.get(key)

    return None


def select_controlnets(panel: Panel) -> list[dict]:
    """Select ControlNet models and weights for a panel."""
    camera = panel.camera.angle if isinstance(panel.camera.angle, CameraAngle) else CameraAngle(panel.camera.angle)
    controlnets = CAMERA_CONTROLNET_MAP.get(camera, [{"type": ControlNetType.NONE, "weight": 0.0}])
    return [cn for cn in controlnets if cn["type"] != ControlNetType.NONE]


def build_storyboard_config(panel: Panel, page_width: int = 800) -> dict:
    """
    Build complete storyboard/layout config for a single panel.

    Combines:
    - Panel dimensions
    - ControlNet selection
    - Pose template
    - Regional prompts (for multi-char)
    - Background cache reference
    """
    dims = compute_panel_dimensions(panel.layout_hint, page_width)
    controlnets = select_controlnets(panel)
    pose = select_pose_template(panel)
    regions = build_regional_prompts(
        panel.characters_in_frame,
        dims["width"],
        dims["height"],
    )

    # Check for cached background
    bg_cache = get_cached_background(panel.scene.location) if panel.scene else None

    config = {
        "panel_id": panel.panel_id,
        "dimensions": dims,
        "controlnets": [
            {
                "type": cn["type"].value if isinstance(cn["type"], ControlNetType) else cn["type"],
                "weight": cn["weight"],
                "note": cn.get("note", ""),
                "skeleton_path": pose["skeleton_path"] if pose and cn.get("type") == ControlNetType.OPENPOSE else None,
            }
            for cn in controlnets
        ],
        "pose_template": {
            "id": pose["id"],
            "description": pose["description"],
            "skeleton_path": pose["skeleton_path"],
        } if pose else None,
        "regional_prompts": regions,
        "background_cache": {
            "location_id": panel.scene.location if panel.scene else None,
            "has_cached_depth": bool(bg_cache and bg_cache.get("depth_b64")),
            "has_cached_canny": bool(bg_cache and bg_cache.get("canny_b64")),
        },
        "camera": {
            "angle": panel.camera.angle.value if hasattr(panel.camera.angle, 'value') else str(panel.camera.angle),
            "perspective": panel.camera.perspective,
        },
    }

    return config


def build_chapter_storyboard(script: PanelScript, layout_type: str = "webtoon") -> dict:
    """
    Build complete storyboard for an entire chapter.

    Returns page layouts + per-panel ControlNet/pose/region configs.
    """
    config = PAGE_CONFIGS.get(layout_type, PAGE_CONFIGS["webtoon"])
    page_width = config["width"]

    # 1. Compute page layout (panel positions)
    page_layout = compute_page_layout(script.panels, layout_type)

    # 2. Build per-panel storyboard configs
    panel_configs = []
    for panel in script.panels:
        sb_config = build_storyboard_config(panel, page_width)
        panel_configs.append(sb_config)

    # 3. Summary stats
    controlnet_usage = {}
    for pc in panel_configs:
        for cn in pc.get("controlnets", []):
            cn_type = cn["type"]
            controlnet_usage[cn_type] = controlnet_usage.get(cn_type, 0) + 1

    return {
        "chapter_id": script.chapter_id,
        "layout_type": layout_type,
        "page_config": config,
        "total_panels": len(script.panels),
        "total_pages": script.total_pages,
        "page_layout": page_layout,
        "panel_configs": panel_configs,
        "controlnet_summary": controlnet_usage,
        "unique_locations": list(set(
            p.scene.location for p in script.panels if p.scene
        )),
    }


# ─────────────────────────────────────────────
# Pose & Template Management
# ─────────────────────────────────────────────

def list_pose_templates(characters: int = None, camera: str = None) -> list[dict]:
    """List available pose templates with optional filters."""
    templates = list(POSE_TEMPLATES.values())
    if characters is not None:
        templates = [t for t in templates if t["characters"] == characters]
    if camera:
        templates = [t for t in templates if camera in t["camera"]]
    return templates


def get_pose_template(template_id: str) -> Optional[dict]:
    """Get a pose template by ID."""
    for t in POSE_TEMPLATES.values():
        if t["id"] == template_id:
            return t
    return None
