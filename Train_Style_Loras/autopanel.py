"""
Auto-Paneling: Cắt ảnh trang truyện dài thành các panel gần vuông.

Manga pages từ TruyenQQ thường là long strips (800x3000+).
AI (SDXL/Flux) học tốt nhất ở tỉ lệ gần vuông (1:1, 3:4, 4:3).

Logic:
  - Nếu ảnh đã gần vuông (ratio < 1.5) → giữ nguyên, resize về max 1024px
  - Nếu ảnh dài (ratio >= 1.5) → cắt thành nhiều panel theo chiều dọc
    Mỗi panel có chiều cao ~ chiều rộng * target_ratio (mặc định 4:3)
    Overlap 10% giữa các panel để không mất nội dung ở biên

Usage:
  python autopanel.py <input_folder> [output_folder]

Ví dụ:
  python autopanel.py datasets/co_chan_nhan
  python autopanel.py datasets/co_chan_nhan datasets/co_chan_nhan_panels
"""

import os
import sys
from pathlib import Path
from PIL import Image

# ─── Config ───────────────────────────────────────────────────
TARGET_RATIO = 4 / 3          # Tỉ lệ cao/rộng mong muốn cho mỗi panel
LONG_THRESHOLD = 1.5          # Ảnh có h/w >= ngưỡng này sẽ bị cắt
OVERLAP_PERCENT = 0.10        # 10% overlap giữa các panel
MAX_SIZE = 1024               # Resize cạnh dài nhất về max này
MIN_PANEL_HEIGHT = 300        # Panel nhỏ hơn giá trị này sẽ bị bỏ
SUPPORTED_EXT = {'.jpg', '.jpeg', '.png', '.webp', '.bmp'}


def split_long_image(img: Image.Image) -> list[Image.Image]:
    """Cắt ảnh dọc thành nhiều panel gần vuông."""
    w, h = img.size
    panel_h = int(w * TARGET_RATIO)
    step = int(panel_h * (1 - OVERLAP_PERCENT))

    panels = []
    y = 0
    while y < h:
        y_end = min(y + panel_h, h)
        # Nếu phần còn lại quá nhỏ, merge vào panel cuối
        if h - y_end < MIN_PANEL_HEIGHT and y_end < h:
            y_end = h
        crop = img.crop((0, y, w, y_end))
        # Chỉ giữ panel đủ lớn
        if crop.size[1] >= MIN_PANEL_HEIGHT:
            panels.append(crop)
        y += step
        if y_end == h:
            break

    return panels


def resize_to_max(img: Image.Image, max_px: int) -> Image.Image:
    """Resize giữ tỉ lệ, cạnh dài nhất = max_px."""
    w, h = img.size
    if max(w, h) <= max_px:
        return img
    if w >= h:
        new_w = max_px
        new_h = int(h * max_px / w)
    else:
        new_h = max_px
        new_w = int(w * max_px / h)
    return img.resize((new_w, new_h), Image.LANCZOS)


def process_folder(input_dir: str, output_dir: str):
    input_path = Path(input_dir)
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    files = sorted([
        f for f in input_path.iterdir()
        if f.is_file() and f.suffix.lower() in SUPPORTED_EXT
    ])

    if not files:
        print(f"❌ No images found in {input_dir}")
        return

    print(f"📂 Input:  {input_path} ({len(files)} images)")
    print(f"📂 Output: {output_path}")
    print(f"⚙️  Config: ratio={TARGET_RATIO:.2f}, overlap={OVERLAP_PERCENT:.0%}, max={MAX_SIZE}px")

    total_panels = 0
    kept_as_is = 0
    split_count = 0

    for file in files:
        try:
            img = Image.open(file).convert('RGB')
            w, h = img.size
            ratio = h / w

            if ratio < LONG_THRESHOLD:
                # Ảnh gần vuông → giữ nguyên, chỉ resize
                resized = resize_to_max(img, MAX_SIZE)
                out_name = f"{file.stem}_p0.jpg"
                resized.save(output_path / out_name, 'JPEG', quality=95)
                total_panels += 1
                kept_as_is += 1
            else:
                # Ảnh dài → cắt thành panels
                panels = split_long_image(img)
                for idx, panel in enumerate(panels):
                    resized = resize_to_max(panel, MAX_SIZE)
                    out_name = f"{file.stem}_p{idx}.jpg"
                    resized.save(output_path / out_name, 'JPEG', quality=95)
                total_panels += len(panels)
                split_count += 1

        except Exception as e:
            print(f"  ⚠️  Skip {file.name}: {e}")

    print(f"\n✨ DONE!")
    print(f"   📊 {len(files)} images → {total_panels} panels")
    print(f"   ✂️  {split_count} images split, {kept_as_is} kept as-is")
    print(f"   📁 Output: {output_path}")
    print(f"\n💡 Ready for LoRA training!")


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("Usage: python autopanel.py <input_folder> [output_folder]")
        print("Example: python autopanel.py datasets/co_chan_nhan")
        sys.exit(1)

    input_dir = sys.argv[1]
    if len(sys.argv) >= 3:
        output_dir = sys.argv[2]
    else:
        output_dir = input_dir + '_panels'

    process_folder(input_dir, output_dir)
