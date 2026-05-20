"""
Phase 5B: Compositing & Lettering Service — Real Pillow Renderer
"""

import os
import uuid
import math
import textwrap
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from PIL import Image, ImageDraw, ImageFont, ImageFilter

from .manga_store import get_project, get_panel_script
from .batch_renderer import get_render_job
from ..database import KVStore

from ..schemas_manga import (
    ComposeJob,
    ComposeChapterRequest,
    ComposeJobStatus,
    ComposedPage,
    BubblePlacement,
    RenderJobStatusEnum,
    RenderStatus,
    PanelScript,
    RenderJob,
    RenderedPanel,
    Panel,
    DialogueType,
)

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────────
# Constants
# ─────────────────────────────────────────────
OUTPUTS_DIR = Path(__file__).resolve().parent.parent / "outputs" / "compose"
OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)

# Root for resolving /outputs/... URLs to local disk paths
_API_ROOT = Path(__file__).resolve().parent.parent

MAX_WEBTOON_HEIGHT = 12000  # Split page if taller than this

# Layout configs
WEBTOON_WIDTH = 800
WEBTOON_GUTTER = 32
MANGA_4PANEL_SIZE = (800, 1200)
MANGA_4PANEL_GUTTER = 20
MANGA_2COL_SIZE = (1200, 1800)
MANGA_2COL_GUTTER = 20

# Bubble styling
BUBBLE_PAD_X = 14
BUBBLE_PAD_Y = 10
BUBBLE_MAX_AREA_RATIO = 0.35  # Max 35% of panel area
BUBBLE_CORNER_RADIUS = 16
CAPTION_BG = (20, 20, 20, 200)
CAPTION_FG = (255, 255, 255)
BUBBLE_BG = (255, 255, 255, 230)
BUBBLE_BORDER = (30, 30, 30)
SHOUT_BORDER = (200, 30, 30)
SFX_COLOR = (255, 60, 60, 180)

# ─────────────────────────────────────────────
# Font helpers
# ─────────────────────────────────────────────
_font_cache: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}


def _get_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    """Load Arial (or fallback) font with caching."""
    key = ("bold" if bold else "regular", size)
    if key in _font_cache:
        return _font_cache[key]

    candidates = [
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            try:
                font = ImageFont.truetype(path, size)
                _font_cache[key] = font
                return font
            except Exception:
                continue

    font = ImageFont.load_default()
    _font_cache[key] = font
    return font


# ─────────────────────────────────────────────
# Text wrapping
# ─────────────────────────────────────────────
def _wrap_text(text: str, font: ImageFont.FreeTypeFont, max_width: int) -> list[str]:
    """Word-wrap text to fit within max_width pixels."""
    words = text.split()
    if not words:
        return [""]
    lines = []
    current = words[0]
    for w in words[1:]:
        test = current + " " + w
        bbox = font.getbbox(test)
        if bbox[2] - bbox[0] <= max_width:
            current = test
        else:
            lines.append(current)
            current = w
    lines.append(current)
    return lines


def _text_block_size(lines: list[str], font: ImageFont.FreeTypeFont) -> tuple[int, int]:
    """Return (width, height) of a block of text lines."""
    if not lines:
        return (0, 0)
    max_w = 0
    total_h = 0
    for line in lines:
        bbox = font.getbbox(line)
        w = bbox[2] - bbox[0]
        h = bbox[3] - bbox[1]
        max_w = max(max_w, w)
        total_h += h + 4  # 4px line spacing
    return (max_w, total_h)


# ─────────────────────────────────────────────
# Placeholder panel image generator
# ─────────────────────────────────────────────
def _create_placeholder_panel(panel_id: int, width: int, height: int, prompt: str, layout_hint: str) -> Image.Image:
    """Create a visually distinct placeholder panel image for mock rendering."""
    # Use a unique color per panel
    hue_offset = (panel_id * 67) % 360
    r = int(40 + 30 * math.sin(math.radians(hue_offset)))
    g = int(40 + 30 * math.sin(math.radians(hue_offset + 120)))
    b = int(40 + 30 * math.sin(math.radians(hue_offset + 240)))
    bg_color = (r + 60, g + 60, b + 80)

    img = Image.new("RGB", (width, height), bg_color)
    draw = ImageDraw.Draw(img)

    # Diagonal hatching for visual distinction
    for i in range(-max(width, height), max(width, height), 40):
        draw.line([(i, 0), (i + height, height)], fill=(bg_color[0] + 15, bg_color[1] + 15, bg_color[2] + 15), width=1)

    # Panel ID label
    font_lg = _get_font(32, bold=True)
    font_sm = _get_font(14)
    label = f"Panel {panel_id}"
    bbox = font_lg.getbbox(label)
    lw, lh = bbox[2] - bbox[0], bbox[3] - bbox[1]
    draw.rectangle([(width // 2 - lw // 2 - 12, height // 2 - lh // 2 - 8),
                     (width // 2 + lw // 2 + 12, height // 2 + lh // 2 + 8)],
                    fill=(0, 0, 0, 160))
    draw.text((width // 2 - lw // 2, height // 2 - lh // 2), label, fill=(255, 255, 255), font=font_lg)

    # Prompt snippet at bottom
    short_prompt = prompt[:80] + "..." if len(prompt) > 80 else prompt
    draw.text((10, height - 30), short_prompt, fill=(200, 200, 200), font=font_sm)

    # Layout hint at top-left
    draw.text((10, 10), f"[{layout_hint}] {width}×{height}", fill=(180, 180, 200), font=font_sm)

    return img


# ─────────────────────────────────────────────
# Load panel image (real or placeholder)
# ─────────────────────────────────────────────
def _load_panel_image(rendered: RenderedPanel, script_panel: Panel) -> Image.Image:
    """Load panel image from disk, or create placeholder if it's a mock URL."""
    url = rendered.image_url or ""
    w = rendered.width or 512
    h = rendered.height or 768

    # Resolve /outputs/... URL to local disk path
    if url.startswith("/outputs/"):
        local_path = _API_ROOT / url.lstrip("/")
        if local_path.is_file():
            try:
                return Image.open(str(local_path)).convert("RGB")
            except Exception as e:
                logger.warning(f"Failed to load panel image {local_path}: {e}")
    # Absolute path on disk
    elif url and not url.startswith("/mock/") and os.path.isfile(url):
        try:
            return Image.open(url).convert("RGB")
        except Exception as e:
            logger.warning(f"Failed to load panel image {url}: {e}")

    # Fallback: create placeholder
    return _create_placeholder_panel(
        rendered.panel_id, w, h,
        script_panel.sd_prompt,
        script_panel.layout_hint.value if hasattr(script_panel.layout_hint, 'value') else str(script_panel.layout_hint)
    )


# ─────────────────────────────────────────────
# Drawing helpers
# ─────────────────────────────────────────────
def _draw_panel_border(draw: ImageDraw.ImageDraw, box: tuple[int, int, int, int], width: int = 2):
    """Draw a dark border around a panel region."""
    x1, y1, x2, y2 = box
    draw.rectangle([x1, y1, x2, y2], outline=(20, 20, 20), width=width)


def _draw_speech_bubble(draw: ImageDraw.ImageDraw, x: int, y: int, text: str, dtype: str, max_w: int):
    """Draw a speech bubble with text at (x, y), returns (bw, bh)."""
    font = _get_font(16, bold=(dtype == "shout"))
    lines = _wrap_text(text, font, max_w - BUBBLE_PAD_X * 2)
    tw, th = _text_block_size(lines, font)

    bw = tw + BUBBLE_PAD_X * 2
    bh = th + BUBBLE_PAD_Y * 2

    if dtype in ("caption", "narrator"):
        # Solid dark box
        draw.rectangle([x, y, x + bw, y + bh], fill=(20, 20, 20, 220))
        text_color = (255, 255, 255)
    elif dtype == "shout":
        draw.rounded_rectangle([x, y, x + bw, y + bh], radius=BUBBLE_CORNER_RADIUS,
                                fill=(255, 255, 255, 240), outline=(200, 30, 30), width=3)
        text_color = (30, 30, 30)
    elif dtype == "thought":
        draw.rounded_rectangle([x, y, x + bw, y + bh], radius=BUBBLE_CORNER_RADIUS,
                                fill=(240, 240, 255, 220), outline=(150, 150, 180), width=1)
        text_color = (50, 50, 70)
    else:  # speech
        draw.rounded_rectangle([x, y, x + bw, y + bh], radius=BUBBLE_CORNER_RADIUS,
                                fill=(255, 255, 255, 230), outline=(30, 30, 30), width=2)
        text_color = (20, 20, 20)

    # Render text lines
    cy = y + BUBBLE_PAD_Y
    for line in lines:
        draw.text((x + BUBBLE_PAD_X, cy), line, fill=text_color, font=font)
        bbox = font.getbbox(line)
        cy += (bbox[3] - bbox[1]) + 4

    return bw, bh


def _draw_sfx(draw: ImageDraw.ImageDraw, cx: int, cy: int, text: str):
    """Draw SFX text with a bold outline effect."""
    font = _get_font(28, bold=True)
    bbox = font.getbbox(text)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    tx = cx - tw // 2
    ty = cy - th // 2

    # Outline
    for dx in (-2, 0, 2):
        for dy in (-2, 0, 2):
            draw.text((tx + dx, ty + dy), text, fill=(255, 255, 255), font=font)
    draw.text((tx, ty), text, fill=(220, 40, 40), font=font)


# ─────────────────────────────────────────────
# Layout renderers
# ─────────────────────────────────────────────
def _render_webtoon(
    panels: list[tuple[RenderedPanel, Panel, Image.Image]],
    bubbles_enabled: bool,
    sfx_enabled: bool,
) -> list[tuple[Image.Image, list[int], list[BubblePlacement]]]:
    """Render panels as a vertical webtoon strip. Returns list of (image, panel_ids, bubbles)."""
    canvas_w = WEBTOON_WIDTH
    gutter = WEBTOON_GUTTER

    # Scale each panel to canvas width, accumulate heights
    scaled: list[tuple[Image.Image, RenderedPanel, Panel]] = []
    for rendered, script_p, img in panels:
        ratio = canvas_w / img.width
        new_h = int(img.height * ratio)
        scaled.append((img.resize((canvas_w, new_h), Image.LANCZOS), rendered, script_p))

    # Split into pages if total height exceeds limit
    pages_data: list[list[tuple[Image.Image, RenderedPanel, Panel]]] = []
    current_page: list[tuple[Image.Image, RenderedPanel, Panel]] = []
    current_h = 0
    for item in scaled:
        panel_h = item[0].height + gutter
        if current_h + panel_h > MAX_WEBTOON_HEIGHT and current_page:
            pages_data.append(current_page)
            current_page = []
            current_h = 0
        current_page.append(item)
        current_h += panel_h
    if current_page:
        pages_data.append(current_page)

    results = []
    for page_panels in pages_data:
        total_h = sum(img.height for img, _, _ in page_panels) + gutter * (len(page_panels) + 1)
        canvas = Image.new("RGBA", (canvas_w, total_h), (245, 242, 238, 255))
        draw = ImageDraw.Draw(canvas)

        y_offset = gutter
        panel_ids = []
        bubble_placements = []

        for img, rendered, script_p in page_panels:
            # Paste panel
            canvas.paste(img, (0, y_offset))
            panel_box = (0, y_offset, canvas_w, y_offset + img.height)
            _draw_panel_border(draw, panel_box)
            panel_ids.append(rendered.panel_id)

            # Speech bubbles
            if bubbles_enabled:
                bx = 20
                by = y_offset + 16
                for i, dlg in enumerate(script_p.dialogue):
                    if i >= 2:
                        break  # Max 2 bubbles per panel MVP
                    max_bw = min(280, canvas_w - 40)
                    bw, bh = _draw_speech_bubble(draw, bx, by, dlg.text, dlg.type.value, max_bw)
                    bubble_placements.append(BubblePlacement(
                        panel_id=rendered.panel_id,
                        dialogue_index=i,
                        text=dlg.text,
                        type=dlg.type.value,
                        x=bx, y=by, width=bw, height=bh,
                    ))
                    # Alternate positions
                    if i == 0:
                        bx = canvas_w - max_bw - 20
                        by = y_offset + img.height - bh - 16
                    else:
                        by += bh + 8

            # SFX
            if sfx_enabled:
                for sfx_text in script_p.sfx:
                    _draw_sfx(draw, canvas_w // 2, y_offset + img.height // 2, sfx_text)

            y_offset += img.height + gutter

        results.append((canvas.convert("RGB"), panel_ids, bubble_placements))

    return results


def _render_grid(
    panels: list[tuple[RenderedPanel, Panel, Image.Image]],
    canvas_size: tuple[int, int],
    cols: int,
    rows: int,
    gutter: int,
    bubbles_enabled: bool,
    sfx_enabled: bool,
) -> list[tuple[Image.Image, list[int], list[BubblePlacement]]]:
    """Render panels in a grid layout across multiple pages."""
    panels_per_page = cols * rows
    cw, ch = canvas_size
    results = []

    for page_start in range(0, len(panels), panels_per_page):
        page_panels = panels[page_start:page_start + panels_per_page]
        canvas = Image.new("RGBA", (cw, ch), (245, 242, 238, 255))
        draw = ImageDraw.Draw(canvas)

        cell_w = (cw - gutter * (cols + 1)) // cols
        cell_h = (ch - gutter * (rows + 1)) // rows

        panel_ids = []
        bubble_placements = []

        for idx, (rendered, script_p, img) in enumerate(page_panels):
            col = idx % cols
            row = idx // cols
            cx = gutter + col * (cell_w + gutter)
            cy = gutter + row * (cell_h + gutter)

            # Fit image into cell (contain)
            ratio = min(cell_w / img.width, cell_h / img.height)
            new_w = int(img.width * ratio)
            new_h = int(img.height * ratio)
            resized = img.resize((new_w, new_h), Image.LANCZOS)

            # Center in cell
            px = cx + (cell_w - new_w) // 2
            py = cy + (cell_h - new_h) // 2
            canvas.paste(resized, (px, py))
            _draw_panel_border(draw, (cx, cy, cx + cell_w, cy + cell_h))
            panel_ids.append(rendered.panel_id)

            # Bubbles
            if bubbles_enabled:
                bx = cx + 10
                by = cy + 10
                for i, dlg in enumerate(script_p.dialogue):
                    if i >= 2:
                        break
                    max_bw = min(200, cell_w - 20)
                    bw, bh = _draw_speech_bubble(draw, bx, by, dlg.text, dlg.type.value, max_bw)
                    bubble_placements.append(BubblePlacement(
                        panel_id=rendered.panel_id,
                        dialogue_index=i,
                        text=dlg.text,
                        type=dlg.type.value,
                        x=bx, y=by, width=bw, height=bh,
                    ))
                    by += bh + 6

            # SFX
            if sfx_enabled:
                for sfx_text in script_p.sfx:
                    _draw_sfx(draw, cx + cell_w // 2, cy + cell_h // 2, sfx_text)

        results.append((canvas.convert("RGB"), panel_ids, bubble_placements))

    return results


# ─────────────────────────────────────────────
# Save helpers
# ─────────────────────────────────────────────
def _save_page(img: Image.Image, job_id: str, page_num: int, fmt: str, version: int = 1) -> str:
    """Save a composed page image and return its URL path."""
    job_dir = OUTPUTS_DIR / job_id
    job_dir.mkdir(parents=True, exist_ok=True)

    v_suffix = f"_v{version}" if version > 1 else ""
    filename = f"page_{page_num:03d}{v_suffix}.{fmt}"
    filepath = job_dir / filename
    
    save_kwargs = {}
    if fmt in ("jpg", "jpeg"):
        save_kwargs["quality"] = 92
        img = img.convert("RGB")
    elif fmt == "webp":
        save_kwargs["quality"] = 90

    img.save(str(filepath), **save_kwargs)
    logger.info(f"Saved composed page: {filepath}")

    return f"/outputs/compose/{job_id}/{filename}"


# ─────────────────────────────────────────────
# Main compose orchestration
# ─────────────────────────────────────────────
# Persistent KV store for compose jobs
_compose_jobs = KVStore("compose_jobs", ComposeJob)


def start_compose_job(project_id: str, chapter_id: str, req: ComposeChapterRequest) -> ComposeJob:
    """Start a new compose job — validates, renders, and saves real images."""
    # ── Validation ──
    project = get_project(project_id)
    if not project:
        raise ValueError(f"Project {project_id} not found")

    script = get_panel_script(chapter_id)
    if not script:
        raise ValueError(f"Chapter {chapter_id} not found")

    render_job = get_render_job(req.render_job_id)
    if not render_job:
        raise ValueError(f"Render job {req.render_job_id} not found")

    if render_job.project_id != project_id or render_job.chapter_id != chapter_id:
        raise ValueError("Render job does not belong to this project/chapter")

    if render_job.status != RenderJobStatusEnum.COMPLETED:
        raise ValueError(f"Render job must be COMPLETED, current status: {render_job.status}")

    for panel in render_job.panels:
        if panel.status != RenderStatus.DONE or not panel.image_url:
            raise ValueError(f"Panel {panel.panel_id} is not fully rendered yet")
        if panel.quality_score is None or panel.quality_score < 0.7:
            raise ValueError(f"Panel {panel.panel_id} does not meet quality threshold (score: {panel.quality_score})")

    # ── Build panel tuples (rendered, script_panel, image) ──
    script_map = {p.panel_id: p for p in script.panels}
    panel_tuples: list[tuple[RenderedPanel, Panel, Image.Image]] = []
    for rp in render_job.panels:
        sp = script_map.get(rp.panel_id)
        if not sp:
            raise ValueError(f"Script panel {rp.panel_id} not found")
        img = _load_panel_image(rp, sp)
        panel_tuples.append((rp, sp, img))

    # ── Render layout ──
    job_id = f"compose_{uuid.uuid4().hex[:8]}"
    ext = req.export_format
    bubbles = req.add_bubbles
    sfx = req.add_sfx

    if req.layout == "webtoon":
        page_results = _render_webtoon(panel_tuples, bubbles, sfx)
    elif req.layout == "manga_4panel":
        page_results = _render_grid(panel_tuples, MANGA_4PANEL_SIZE, 2, 2, MANGA_4PANEL_GUTTER, bubbles, sfx)
    elif req.layout == "manga_2col":
        page_results = _render_grid(panel_tuples, MANGA_2COL_SIZE, 2, 3, MANGA_2COL_GUTTER, bubbles, sfx)
    else:
        raise ValueError(f"Unknown layout: {req.layout}")

    # ── Save pages ──
    pages: list[ComposedPage] = []
    all_bubbles: list[BubblePlacement] = []
    for i, (img, panel_ids, page_bubbles) in enumerate(page_results, 1):
        url = _save_page(img, job_id, i, ext)
        pages.append(ComposedPage(
            page_number=i,
            image_url=url,
            width=img.width,
            height=img.height,
            panel_ids=panel_ids,
        ))
        all_bubbles.extend(page_bubbles)

    # ── Create job record ──
    now = datetime.now(timezone.utc).isoformat()
    job = ComposeJob(
        job_id=job_id,
        project_id=project_id,
        chapter_id=chapter_id,
        render_job_id=req.render_job_id,
        status=ComposeJobStatus.COMPLETED,
        pages=pages,
        bubble_placements=all_bubbles,
        created_at=now,
        completed_at=now,
        layout=req.layout,
        add_bubbles=req.add_bubbles,
        export_format=ext,
        language=req.language,
        add_sfx=req.add_sfx,
    )

    _compose_jobs[job_id] = job
    return job


def get_compose_job(job_id: str) -> Optional[ComposeJob]:
    return _compose_jobs.get(job_id)


def list_compose_jobs(project_id: Optional[str] = None) -> list[ComposeJob]:
    jobs = list(_compose_jobs.values())
    if project_id:
        jobs = [j for j in jobs if j.project_id == project_id]
    return jobs


def regenerate_compose_job(job_id: str) -> ComposeJob:
    """Re-compose using the same settings but increment version in filenames."""
    job = _compose_jobs.get(job_id)
    if not job:
        raise ValueError(f"Compose job {job_id} not found")

    # Re-load resources
    script = get_panel_script(job.chapter_id)
    render_job = get_render_job(job.render_job_id)
    if not script or not render_job:
        raise ValueError("Original script or render job no longer available")

    script_map = {p.panel_id: p for p in script.panels}
    panel_tuples = []
    for rp in render_job.panels:
        sp = script_map.get(rp.panel_id)
        if not sp:
            continue
        img = _load_panel_image(rp, sp)
        panel_tuples.append((rp, sp, img))

    # Use the original options stored in the job
    ext = job.export_format
    bubbles = job.add_bubbles
    sfx = job.add_sfx
    layout = job.layout.value if hasattr(job.layout, 'value') else str(job.layout)

    if layout == "webtoon":
        page_results = _render_webtoon(panel_tuples, bubbles, sfx)
    elif layout == "manga_4panel":
        page_results = _render_grid(panel_tuples, MANGA_4PANEL_SIZE, 2, 2, MANGA_4PANEL_GUTTER, bubbles, sfx)
    else:
        page_results = _render_grid(panel_tuples, MANGA_2COL_SIZE, 2, 3, MANGA_2COL_GUTTER, bubbles, sfx)

    # Save with incremented version
    job.version += 1
    
    pages = []
    all_bubbles = []
    for i, (img, panel_ids, page_bubbles) in enumerate(page_results, 1):
        url = _save_page(img, job_id, i, ext, version=job.version)
        pages.append(ComposedPage(
            page_number=i,
            image_url=url,
            width=img.width,
            height=img.height,
            panel_ids=panel_ids,
        ))
        all_bubbles.extend(page_bubbles)

    now = datetime.now(timezone.utc).isoformat()
    job.pages = pages
    job.bubble_placements = all_bubbles
    job.status = ComposeJobStatus.COMPLETED
    job.completed_at = now
    _compose_jobs[job_id] = job

    return job
