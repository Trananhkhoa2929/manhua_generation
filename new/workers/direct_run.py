import os
import io
import time
import glob
import sys
import warnings
from PIL import Image, ImageDraw, ImageFilter

# Ẩn các cảnh báo rác
warnings.filterwarnings("ignore")

# ==============================================================================
# BẢN VÁ LỖI RUNTIME V15 - THE PERFECT FIX (KHẮC PHỤC REQUIRES_GRAD)
# ==============================================================================
import torch
try:
    import torch._library.infer_schema
    original_error_fn = getattr(torch._library.infer_schema, "error_fn", None)
    if original_error_fn:
        def safe_error_fn(msg):
            if "Parameter q has unsupported type" in msg: pass 
            else: original_error_fn(msg)
        torch._library.infer_schema.error_fn = safe_error_fn
except: pass

try:
    import transformers.utils
    if not hasattr(transformers.utils, "FLAX_WEIGHTS_NAME"):
        transformers.utils.FLAX_WEIGHTS_NAME = "flax_model.msgpack"
except: pass

os.environ["DIFFUSERS_DISABLE_FLASH_ATTN_3"] = "1"

try:
    from diffusers.pipelines.z_image.pipeline_z_image_inpaint import ZImageInpaintPipeline
except ImportError:
    from diffusers import ZImageInpaintPipeline
# ==============================================================================

# --- Cấu hình đường dẫn ---
MODELS_DIR = "/workspace/models" 
TURBO_PATH = os.path.join(MODELS_DIR, "Z-Image-Turbo")
LORA_DIR = "/workspace/loras/nsfw"

def make_multiple_of_16(n):
    return (n // 16) * 16

def clear_screen():
    os.system('cls' if os.name == 'nt' else 'clear')

def blend_images(original, generated, mask_factor=0.25):
    w, h = original.size
    mask = Image.new("L", (w, h), 0)
    draw = ImageDraw.Draw(mask)
    gradient_start = int(h * (mask_factor - 0.05))
    gradient_end = int(h * (mask_factor + 0.05))
    for y in range(h):
        if y < gradient_start: alpha = 0
        elif y > gradient_end: alpha = 255
        else: alpha = int(255 * (y - gradient_start) / (gradient_end - gradient_start))
        draw.line([(0, y), (w, y)], fill=alpha)
    mask = mask.filter(ImageFilter.GaussianBlur(10))
    return Image.composite(generated, original, mask)

def start_standard_session():
    clear_screen()
    print("============================================================")
    print("   UNCENSORED DIGITAL DARKROOM - V15 (THE PERFECT FIX)")
    print("============================================================")
    
    print("\n--- [1/1] Đang nạp model Z-Image-Turbo... ---")
    
    try:
        pipe = ZImageInpaintPipeline.from_pretrained(TURBO_PATH, torch_dtype=torch.bfloat16)
        pipe.enable_model_cpu_offload()
        print("✅ Nạp model thành công!")
    except Exception as e:
        print(f"❌ Lỗi nạp model: {e}")
        return

    lora_files = glob.glob(os.path.join(LORA_DIR, "*.safetensors"))
    available_loras = [os.path.basename(f).replace(".safetensors", "") for f in lora_files]
    for name in available_loras:
        try: pipe.load_lora_weights(os.path.join(LORA_DIR, name + ".safetensors"), adapter_name=name)
        except: pass

    while True:
        print("\n" + "="*60 + "\n PHIÊN LÀM VIỆC MỚI\n" + "="*60)
        ref_path = input("\n👉 Đường dẫn ảnh gốc: ").strip().replace("'", "").replace('"', "")
        if not os.path.exists(ref_path): continue

        keep_face = input("❓ Giữ mặt Pixel-Perfect? (y/n) [y]: ").lower() != 'n'
        
        active_loras = {}
        if available_loras:
            print("\n--- DANH SÁCH LORA NSFW ---")
            for name in available_loras:
                use = input(f"   [+] Dùng '{name}'? (y/n) [n]: ").lower() == 'y'
                if use:
                    weight = input(f"       -> Trọng số (0.85): ")
                    active_loras[name] = float(weight) if weight.strip() else 0.85
        
        prompt = input("\n👉 Prompt (English): ")
        strength = input("👉 Strength (0.85): ")
        strength = float(strength) if strength.strip() else 0.85

        start_time = time.time()
        raw_img = Image.open(ref_path).convert("RGB")
        w, h = raw_img.size
        new_w, new_h = make_multiple_of_16(w), make_multiple_of_16(h)
        init_image = raw_img.resize((new_w, new_h))

        mask = Image.new("L", (new_w, new_h), 0)
        draw = ImageDraw.Draw(mask)
        draw.rectangle([0, int(new_h * 0.25), new_w, new_h], fill=255)

        print("\n⏳ Đang xử lý bẻ khóa lớp Pixel...")
        with torch.no_grad(): # Sử dụng no_grad để tránh lỗi requires_grad của Torch 2.5
            if active_loras:
                pipe.set_adapters(list(active_loras.keys()), adapter_weights=list(active_loras.values()))
            else:
                pipe.set_adapters([])

            generated_img = pipe(
                prompt=str(prompt),
                image=init_image,
                mask_image=mask,
                strength=strength,
                width=new_w,
                height=new_h,
                num_inference_steps=18,
                guidance_scale=0.0
            ).images[0]

        if keep_face:
            final_result = blend_images(init_image, generated_img, mask_factor=0.25)
        else:
            final_result = generated_img

        filename = f"Perfect_Result_{int(time.time())}.png"
        final_result.save(filename)
        print(f"\n✅ XONG! File lưu tại: {filename}")
        input("\nNhấn Enter để tiếp tục phiên mới...")
        clear_screen()

if __name__ == "__main__":
    try: start_standard_session()
    except KeyboardInterrupt: print("\nĐã thoát.")
