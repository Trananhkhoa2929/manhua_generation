import os
from PIL import Image
from pathlib import Path
import argparse

def resize_images(input_folder):
    input_path = Path(input_folder)
    valid_exts = {'.jpg', '.jpeg', '.png', '.webp', '.bmp'}
    
    files = [f for f in input_path.iterdir() if f.suffix.lower() in valid_exts]
    print(f"🔍 Found {len(files)} images. Starting optimization...")
    
    count = 0
    for img_file in files:
        try:
            with Image.open(img_file) as img:
                w, h = img.size
                if w >= 1000 or h >= 1000:
                    new_size = (w // 2, h // 2)
                    # Giữ nguyên chất lượng tốt nhất
                    img_resized = img.resize(new_size, Image.LANCZOS)
                    img_resized.save(img_file, quality=95, subsampling=0)
                    print(f"  ✅ Resized: {img_file.name} ({w}x{h} -> {new_size[0]}x{new_size[1]})")
                    count += 1
        except Exception as e:
            print(f"  ❌ Error processing {img_file.name}: {e}")
            
    print(f"\n✨ Done! Optimized {count} images.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--folder", required=True, help="Path to images folder")
    args = parser.parse_args()
    resize_images(args.folder)
