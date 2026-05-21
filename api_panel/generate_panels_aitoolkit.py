#!/usr/bin/env python
# -*- coding: utf-8 -*-

import os
import sys
import re
import argparse
import yaml
try:
    import torch
    HAS_TORCH = True
except ImportError:
    HAS_TORCH = False

# Add project and ai-toolkit-study to python path
ROOT_PATH = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
TOOLKIT_PATH = os.path.abspath(os.path.join(ROOT_PATH, "ai-toolkit-study"))
if ROOT_PATH not in sys.path:
    sys.path.insert(0, ROOT_PATH)
if TOOLKIT_PATH not in sys.path:
    sys.path.insert(0, TOOLKIT_PATH)

from api_panel.prompt_character_memory import (
    CharacterMemory,
    append_previous_panel_context,
    clean_prompt_text,
    find_default_character_path,
    normalize_header,
)

try:
    from toolkit.config_modules import ModelConfig, GenerateImageConfig
    from toolkit.util.get_model import get_model_class
    HAS_TOOLKIT = True
except ImportError:
    HAS_TOOLKIT = False
    class GenerateImageConfig:
        def __init__(self, **kwargs):
            for k, v in kwargs.items():
                setattr(self, k, v)
    class ModelConfig:
        pass
    def get_model_class(config):
        return None

def safe_print(text: str):
    try:
        print(text)
    except UnicodeEncodeError:
        encoding = sys.stdout.encoding or 'utf-8'
        print(text.encode(encoding, errors='backslashreplace').decode(encoding))

def process_prompt(prompt: str, character_memory: CharacterMemory | None = None) -> str:
    if not prompt or not isinstance(prompt, str):
        return prompt
    character_memory = character_memory or CharacterMemory()
    prompt = character_memory.normalize_aliases(prompt)

    # Helper function to inject anchors into a block text
    def inject_anchors(text: str) -> str:
        if character_memory.has_characters():
            return character_memory.inject_anchors(text)
        return clean_prompt_text(text)
        if not text:
            return ""
        
        # Strip LoRA tags
        text = re.sub(r'<?lora:[a-zA-Z0-9_-]+:[0-9.]+>?', '', text, flags=re.IGNORECASE)
        
        # Clean doubled prefixes (e.g. Environment: Environment: ...)
        text = re.sub(r'^\s*(subject|environment|lighting|camera|style|nhân vật|môi trường|chi tiết|góc máy|quality)\s*:\s*', '', text, flags=re.IGNORECASE)
        
        if not has_flashback_age:
            # To avoid recursive or duplicate expansion, check if the anchor details are already there
            if "sharp jawline" not in text:
                text = re.sub(r'\b\d+-year-old\s+Phuong\s+Nguyen\b', 'Phuong Nguyen', text, flags=re.IGNORECASE)
                text = re.sub(r'\bPhuong\s+Nguyen\b', phuong_nguyen_anchor, text, flags=re.IGNORECASE)
            
            if "slightly softer facial features" not in text:
                text = re.sub(r'\b\d+-year-old\s+Phuong\s+Chinh\b', 'Phuong Chinh', text, flags=re.IGNORECASE)
                text = re.sub(r'\bPhuong\s+Chinh\b', phuong_chinh_anchor, text, flags=re.IGNORECASE)
            
        # Clean multiple commas
        text = re.sub(r',\s*,+', ',', text)
        text = text.strip().strip(',').strip()
        text = re.sub(r'\s+', ' ', text)
        return text

    # 3. Detect if prompt is structured (contains known headers)
    known_headers = {
        'subject', 'character', 'clothing', 'pose', 'expression', 'environment', 
        'lighting', 'camera', 'style', 'mood', 'color tone', 'tông màu', 'môi trường', 
        'nhân vật', 'chi tiết', 'góc máy', 'quality', 'outfit', 'face', 'hair', 'accessories'
    }
    
    lines = prompt.split('\n')
    is_structured = False
    parsed_blocks = [] # List of (header, content)
    
    header_pattern = re.compile(r'^\s*\[?([A-Za-z0-9_ đĐđăâêôơưáàảãạấầẩẫậắằẳẵặéèẻẽẹếềểễệíìỉĩịóòỏõọốồổỗộớờởỡợúùủũụứừửữựýỳỷỹỵ\-]+)\]?\s*:\s*(.*)$', re.IGNORECASE)
    
    current_header = None
    current_content = []
    
    for line in lines:
        stripped_line = line.strip()
        if not stripped_line:
            continue
        match = header_pattern.match(stripped_line)
        if match:
            header_name = match.group(1).strip()
            header_val = match.group(2).strip()
            
            if header_name.lower() in known_headers or header_name.lower().replace('_block', '') in known_headers:
                is_structured = True
                if current_header:
                    parsed_blocks.append((current_header, " ".join(current_content)))
                current_header = header_name
                current_content = [header_val]
            else:
                if current_header:
                    current_content.append(stripped_line)
                else:
                    current_content.append(stripped_line)
        else:
            if current_header:
                current_content.append(stripped_line)
            else:
                current_content.append(stripped_line)
                
    if current_header:
        parsed_blocks.append((current_header, " ".join(current_content)))

    if is_structured and parsed_blocks:
        structured_lines = []
        for header, content in parsed_blocks:
            processed_content = inject_anchors(content)
            if processed_content:
                norm_header = normalize_header(header.strip())
                    
                structured_lines.append(f"{norm_header}: {processed_content}")
        return "\n".join(structured_lines)

    # 4. If prompt is flat / unstructured, parse into Subject, Environment, Lighting, Camera, Style
    cleaned_prompt = clean_prompt_text(prompt)
    phrases = re.split(r'[,;]\s*', cleaned_prompt)
    
    style_kw = ['manhua', 'illustration', 'linework', 'comic', 'art style', 'shading', 'drawing', 'painting', 'sketch', 'watercolor', 'ink wash', 'cel-shaded', '3d render', 'photorealistic', 'masterpiece', 'detailed lines', 'detailed linework', 'heavy ink', 'monochrome', 'color palette', 'tones', 'desaturated', 'highly detailed']
    camera_kw = ['shot', 'view', 'perspective', 'angle', 'close-up', 'closeup', 'portrait', 'full body', 'wide lens', 'diagonal', 'composition', 'focus', 'bokeh', 'depth of field', 'zoomed', 'macro', 'framing', 'camera']
    lighting_kw = ['lighting', 'light', 'glow', 'shadow', 'backlit', 'illuminated', 'rim light', 'sunlight', 'moonlight', 'volumetric', 'vignette', 'luminescent', 'ambient', 'underlit', 'side light', 'chiascuro', 'beams', 'rays']
    env_kw = ['environment', 'background', 'location', 'setting', 'sect', 'abyss', 'cliff', 'mountain', 'river', 'sky', 'clouds', 'palace', 'courtyard', 'forest', 'ruins', 'room', 'house', 'street', 'scenery', 'mist', 'fog', 'smoke', 'waterfall', 'nature', 'stone', 'tree', 'temple', 'outdoor', 'indoor', 'landscape', 'ocean', 'sea', 'lake', 'wood', 'garden', 'building', 'roof', 'void']
    dynamic_names = [str(c.get("prompt_name", "")).lower() for c in character_memory.characters]
    subject_kw = dynamic_names + ['he', 'she', 'they', 'twin', 'cultivator', 'protagonist', 'brother', 'boy', 'girl', 'man', 'woman', 'person', 'expression', 'face', 'eyes', 'hair', 'clothing', 'robes', 'robe', 'dress', 'sword', 'hand', 'pose', 'standing', 'sitting', 'looking', 'holding', 'resolute', 'cold', 'angry', 'calm', 'jawline', 'skin', 'body', 'limbs', 'fingers', 'garment', 'wear', 'wearing', 'outfit', 'accessories']

    blocks = {
        'Subject': [],
        'Environment': [],
        'Lighting': [],
        'Camera': [],
        'Style': []
    }
    
    for phrase in phrases:
        phrase_clean = phrase.strip()
        if not phrase_clean:
            continue
            
        phrase_lower = phrase_clean.lower()
        
        scores = {
            'Subject': 0,
            'Environment': 0,
            'Lighting': 0,
            'Camera': 0,
            'Style': 0
        }
        
        for kw in style_kw:
            if kw in phrase_lower:
                scores['Style'] += 2
        for kw in camera_kw:
            if kw in phrase_lower:
                scores['Camera'] += 2
        for kw in lighting_kw:
            if kw in phrase_lower:
                scores['Lighting'] += 2
        for kw in env_kw:
            if kw in phrase_lower:
                scores['Environment'] += 2
        for kw in subject_kw:
            if kw in phrase_lower:
                scores['Subject'] += 2
                
        if dynamic_names and any(name in phrase_lower for name in dynamic_names):
            scores['Subject'] += 10
                
        max_cat = max(scores, key=scores.get)
        if scores[max_cat] > 0:
            blocks[max_cat].append(phrase_clean)
        else:
            if any(p in phrase_lower for p in ['he', 'she', 'his', 'her', 'expression', 'face', 'hair', 'robe', 'dress', 'wearing', 'wear']):
                blocks['Subject'].append(phrase_clean)
            elif any(p in phrase_lower for p in ['mountain', 'cliff', 'river', 'abyss', 'sect', 'clouds', 'sky', 'ground', 'background', 'mist', 'fog']):
                blocks['Environment'].append(phrase_clean)
            else:
                blocks['Subject'].append(phrase_clean)
                
    # Reconstruct structured prompt
    structured_lines = []
    for header in ['Subject', 'Environment', 'Lighting', 'Camera', 'Style']:
        if blocks[header]:
            joined_content = ", ".join(blocks[header])
            processed_content = inject_anchors(joined_content)
            if processed_content:
                structured_lines.append(f"{header}: {processed_content}")
            
    return "\n".join(structured_lines)


def map_aspect_ratio(aspect_ratio_str: str) -> tuple:
    predefined = {
        '1:1': (1024, 1024),
        '4:5': (896, 1120),
        '3:4': (864, 1152),
        '16:9': (1152, 640),
        '9:16': (640, 1152),
        '16:5': (1280, 384)
    }
    if aspect_ratio_str in predefined:
        return predefined[aspect_ratio_str]
    
    try:
        w_part, h_part = map(float, aspect_ratio_str.split(':'))
        target_ratio = w_part / h_part
    except Exception:
        return (1024, 1024)
        
    import math
    target_area = 1024 * 1024
    h = math.sqrt(target_area / target_ratio)
    w = target_ratio * h
    
    w_32 = int(round(w / 32.0) * 32)
    h_32 = int(round(h / 32.0) * 32)
    
    w_32 = max(128, w_32)
    h_32 = max(128, h_32)
    
    return (w_32, h_32)

def main():
    parser = argparse.ArgumentParser(description="Generate comic panels using AI-Toolkit with Qwen-Image & LoRA")
    parser.add_argument("--input-yaml", type=str, default=os.path.join(ROOT_PATH, "ch_1_step4_panels.yaml"), help="Path to the panels YAML file")
    parser.add_argument("--output-dir", type=str, default=os.path.join(ROOT_PATH, "generated_images"), help="Directory to save generated images")
    parser.add_argument("--lora-path", type=str, default=os.getenv("QWEN_LORA_PATH", ""), help="Path or HuggingFace ID of the style LoRA")
    parser.add_argument("--base-model", type=str, default="Qwen/Qwen-Image", help="Base model name or path")
    parser.add_argument("--quantize", type=str, default="True", choices=["True", "False"], help="Quantize the base model (True/False)")
    parser.add_argument("--qtype", type=str, default="uint3", help="Quantization type")
    parser.add_argument("--device", type=str, default="cuda:0" if (HAS_TORCH and torch.cuda.is_available()) else "cpu", help="Device to run on")
    parser.add_argument("--steps", type=int, default=50, help="Number of inference steps")
    parser.add_argument("--cfg", type=float, default=5.0, help="CFG guidance scale")
    parser.add_argument("--dry-run", action="store_true", help="Perform a dry run to inspect prompts and sizes")
    parser.add_argument("--start-panel", type=str, default=None, help="Resume from this panel_id")
    parser.add_argument("--end-panel", type=str, default=None, help="Stop at this panel_id")
    parser.add_argument("--single-panel", type=str, default=None, help="Only generate this single panel_id")
    parser.add_argument("--characters-yaml", type=str, default=None, help="Path to character_mention.yaml or character_cards.yaml")
    parser.add_argument("--continuity-context", choices=["none", "previous"], default="previous", help="Add text-only previous panel memory to each prompt")
    
    args = parser.parse_args()
    
    # Load YAML
    if not os.path.exists(args.input_yaml):
        print(f"Error: Input YAML file not found at {args.input_yaml}")
        sys.exit(1)
        
    with open(args.input_yaml, 'r', encoding='utf-8') as f:
        data = yaml.safe_load(f)
        
    panels = data.get("panels", [])
    if not panels:
        print("Error: No panels found in the YAML file")
        sys.exit(1)

    characters_yaml = args.characters_yaml or find_default_character_path(args.input_yaml)
    character_memory = CharacterMemory.from_path(characters_yaml)
    if characters_yaml and character_memory.has_characters():
        os.environ["QWEN_CHARACTER_MENTION_YAML"] = characters_yaml
        os.environ["QWEN_DISABLE_MODEL_CHARACTER_INJECTION"] = "1"
        safe_print(f"Loaded character memory: {characters_yaml} ({len(character_memory.characters)} characters)")
    else:
        safe_print("No character memory YAML found; prompts will only be cleaned/structured.")
        
    # Filter panels if requested
    panel_by_id = {p.get("panel_id"): p for p in panels if p.get("panel_id")}
    panel_index = {id(p): idx for idx, p in enumerate(panels)}
    filtered_panels = []
    started = args.start_panel is None
    for p in panels:
        pid = p.get("panel_id")
        
        if args.single_panel is not None:
            if pid == args.single_panel:
                filtered_panels.append(p)
                break
            continue
            
        if not started:
            if pid == args.start_panel:
                started = True
            else:
                continue
                
        filtered_panels.append(p)
        
        if args.end_panel is not None and pid == args.end_panel:
            break
            
    if not filtered_panels:
        print("No panels matched the filtering criteria.")
        sys.exit(0)
        
    print(f"Processing {len(filtered_panels)} panels...")
    
    # Create output directory
    os.makedirs(args.output_dir, exist_ok=True)
    
    # Prepare generation configuration list
    image_configs = []
    for p in filtered_panels:
        pid = p.get("panel_id")
        aspect_ratio = p.get("geometry", {}).get("aspect_ratio", "1:1")
        w, h = map_aspect_ratio(aspect_ratio)
        
        pos_prompt_dict = p.get("image_gen", {}).get("positive_prompt", {})
        
        # Check if we have individual block components for a structured prompt
        style_block = pos_prompt_dict.get("style_block", "")
        shot_block = pos_prompt_dict.get("shot_block", "")
        subject_block = pos_prompt_dict.get("subject_block", "")
        environment_block = pos_prompt_dict.get("environment_block", "")
        lighting_block = pos_prompt_dict.get("lighting_block", "")
        quality_block = pos_prompt_dict.get("quality_block", "")
        
        blocks_text_list = []
        if subject_block:
            blocks_text_list.append(f"Subject: {subject_block}")
        if environment_block:
            blocks_text_list.append(f"Environment: {environment_block}")
        if lighting_block:
            blocks_text_list.append(f"Lighting: {lighting_block}")
        if shot_block:
            blocks_text_list.append(f"Camera: {shot_block}")
        
        style_parts = []
        if style_block:
            style_parts.append(style_block.strip())
        if quality_block:
            style_parts.append(quality_block.strip())
        if style_parts:
            blocks_text_list.append(f"Style: {', '.join(style_parts)}")
            
        if not blocks_text_list:
            raw_prompt = pos_prompt_dict.get("assembled_prompt", "")
            if not raw_prompt:
                raw_prompt = p.get("panel_role", {}).get("narrative_function", "")
        else:
            raw_prompt = "\n".join(blocks_text_list)
            
        processed_prompt = process_prompt(raw_prompt, character_memory)
        if args.continuity_context == "previous":
            previous_panel = None
            prev_id = p.get("continuity", {}).get("previous_panel_id")
            if prev_id:
                previous_panel = panel_by_id.get(prev_id)
            if previous_panel is None:
                current_index = panel_index.get(id(p))
                if current_index is not None and current_index > 0:
                    previous_panel = panels[current_index - 1]
            processed_prompt = append_previous_panel_context(processed_prompt, previous_panel)
            
        neg_prompt = p.get("image_gen", {}).get("negative_prompt", "")
        
        # Determine seed
        # Use a deterministic seed based on panel_id if not specified
        p_seed = p.get("image_gen", {}).get("generation_params", {}).get("seed")
        if p_seed is None or p_seed == "null" or p_seed == "":
            import hashlib
            p_seed = int(hashlib.md5(pid.encode('utf-8')).hexdigest(), 16) % (2**32 - 1)
        else:
            p_seed = int(p_seed)
            
        out_path = os.path.join(args.output_dir, f"{pid}.png")
        
        safe_print(f"\n--- Panel: {pid} ---")
        safe_print(f"Aspect Ratio: {aspect_ratio} -> Dimensions: {w}x{h}")
        safe_print(f"Seed: {p_seed}")
        safe_print(f"Original Prompt: {raw_prompt[:120]}...")
        safe_print(f"Processed Prompt: {processed_prompt}")
        safe_print(f"Output Path: {out_path}")
        
        img_cfg = GenerateImageConfig(
            prompt=processed_prompt,
            width=w,
            height=h,
            num_inference_steps=args.steps,
            guidance_scale=args.cfg,
            negative_prompt=neg_prompt,
            seed=p_seed,
            output_path=out_path
        )
        image_configs.append(img_cfg)
        
    if args.dry_run:
        print("\nDry run completed successfully. No images were generated.")
        return
        
    # Run the model and generation
    print("\nInitializing model configuration...")
    is_quantize = args.quantize.lower() == "true"
    
    model_config = ModelConfig(
        name_or_path=args.base_model,
        extras_name_or_path=args.base_model,
        quantize=is_quantize,
        qtype=args.qtype,
        low_vram=False,
        dtype="bf16",
        lora_path=args.lora_path if args.lora_path else None,
        character_mention_path=characters_yaml,
    )
    
    print(f"Loading model class for architecture: qwen_image...")
    ModelClass = get_model_class(model_config)
    
    # Setup noise scheduler
    if hasattr(ModelClass, 'get_train_scheduler'):
        sampler = ModelClass.get_train_scheduler()
    else:
        from toolkit.sampler import get_sampler
        sampler = get_sampler("flowmatch", {})
        
    print("Loading base model (and fusing LoRA if provided)...")
    sd = ModelClass(
        device=args.device,
        model_config=model_config,
        dtype="bf16",
        noise_scheduler=sampler,
    )
    sd.load_model()
    
    print("Starting generation loop...")
    sd.generate_images(image_configs)
    print("\nGeneration finished successfully!")

if __name__ == "__main__":
    main()
