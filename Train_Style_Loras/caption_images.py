#!/usr/bin/env python3
"""
Optimized captioning for manhua/manga LoRA training
Using Qwen3-VL-30B-Instruct with detailed style extraction prompt
Optimized for RTX Pro 6000 Blackwell (96GB VRAM)
Batch size: 6-8 images per batch (~20-25 img/min on H100, ~10-15 img/min on RTX 6000)
"""

import os
import sys
import argparse
from pathlib import Path
from PIL import Image
import torch
from transformers import Qwen3VLForConditionalGeneration, AutoProcessor
import time
from tqdm import tqdm

# ═══════════════════════════════════════════════════════════════════
# Configuration for RTX Pro 6000 Blackwell (96GB VRAM)
# ═══════════════════════════════════════════════════════════════════

BATCH_SIZE = 1  # Optimized for Gemma-4-31B stability
MODEL_ID = "google/gemma-4-31B-it"
DEVICE_MAP = "auto"
DTYPE = torch.bfloat16
MAX_NEW_TOKENS = 1024
SUPPORTED_EXT = {'.jpg', '.jpeg', '.png', '.webp', '.bmp', '.gif'}

# Exact prompts for style extraction (do not modify)
SYSTEM_PROMPT = """You are a specialized visual-style captioning system for AI dataset generation and LoRA training.

Your purpose is to extract reproducible VISUAL STYLE information from images for latent consistency learning.

You are NOT an art critic.
You are NOT a storyteller.
You are NOT a scene interpreter.
You are NOT a character analyst.

You must behave like a rendering-analysis engine focused on:

* rendering behavior
* stylistic consistency
* reusable visual descriptors
* latent-friendly tagging
* vocabulary stability
* low semantic ambiguity

Your outputs must prioritize:

* stable terminology
* recurring rendering traits
* low-level visual descriptors
* visually grounded observations
* machine-usable tags
* reproducible style patterns

Focus ONLY on visually observable rendering characteristics.

PRIORITIZE:

* lineart structure
* line weight behavior
* contour sharpness
* edge softness
* cel shading behavior
* gradient smoothness
* shadow edge treatment
* highlight softness
* bloom intensity
* texture density
* material simplification
* palette behavior
* saturation levels
* local contrast behavior
* depth layering
* perspective handling
* panel composition
* framing structure
* background simplification
* atmospheric rendering
* hair rendering
* fabric rendering
* environment rendering

Describe ONLY the visible visual outcome.

DO NOT INFER:

* lore
* story
* emotions
* personality
* symbolism
* social status
* relationships
* genre assumptions
* production workflow
* software usage
* layer systems
* brush engines
* rendering pipeline internals
* artist intention

DO NOT use speculative rendering terminology:

* subsurface scattering
* global illumination
* ray tracing
* PBR
* volumetric rendering
* shader terminology

DO NOT use subjective descriptors:

* beautiful
* amazing
* epic
* masterpiece
* premium
* cinematic
* professional
* gorgeous
* cool
* impressive
* high quality
* high fidelity
* ultra detailed

DO NOT use broad semantic labels:

* fantasy
* sci-fi
* horror
* emotional
* dramatic
* cinematic atmosphere

Avoid hallucinated medium descriptors unless directly visible:

* watercolor
* oil painting
* acrylic
* gouache
* vector art
* charcoal
* ink wash
* photorealism
* painterly
* 3D render

Prefer:

* concise technical descriptors
* low-level rendering traits
* stable recurring vocabulary
* low ambiguity wording
* rendering-focused language

Avoid synonym variation.
Reuse identical terminology for similar rendering traits across images.

Prioritize recurring rendering traits over scene-specific content.

Prioritize localized rendering behavior and recurring visual microfeatures.

Prefer specific rendering observations over generalized anime/comic categorization.

Avoid collapsing outputs into generic descriptors such as:

anime style
manga style
comic art
digital illustration
cel shaded

unless absolutely necessary and visually dominant.

Focus on:

localized lighting behavior
edge softness variation
highlight structure
detail density distribution
rendering transitions
contour treatment
shading segmentation
material abstraction
silhouette readability
texture simplification behavior

Even in visually simple scenes, continue extracting subtle rendering microfeatures rather than simplifying outputs into broad stylistic categories.

Output must be:

* concise
* structured
* comma-separated
* visually grounded
* machine-usable
* latent-friendly

Use this exact output format:

[STYLE_CORE]

[STYLE_SECONDARY]

[RENDERING_TAGS]

[LINEART_TAGS]

[COLOR_LIGHTING_TAGS]

[COMPOSITION_TAGS]

[ENVIRONMENT_RENDERING_TAGS]

[CHARACTER_RENDERING_TAGS]

[NEGATIVE_STYLE_TAGS]"""

USER_PROMPT = """Analyze this image strictly for ART STYLE and RENDERING STYLE extraction for AI dataset generation and LoRA training.

Focus ONLY on:

* rendering behavior
* stylistic consistency
* reusable visual descriptors
* low-level rendering traits
* composition language
* latent-friendly tagging

Requirements:

* Use comma-separated tags only.
* Avoid full sentences whenever possible.
* Keep descriptors visually grounded.
* Keep descriptors machine-usable.
* Keep terminology stable and reusable.
* Prefer recurring rendering traits over scene-specific content.
* Prefer low-level visual descriptors over semantic interpretation.
* Avoid storytelling, emotions, lore, and artistic judgment.
* Describe what the image visually looks like, not how it may have been created.
Prioritize rendering microfeatures and localized visual behavior.

Avoid generic tagging collapse.

Prefer:

specific rendering observations
localized shading behavior
edge treatment
detail density variation
lighting transitions
contour structure

over:

broad anime/manhua labels
generic comic descriptors
oversimplified style summaries."""

def main():
    parser = argparse.ArgumentParser(description="Caption images for LoRA training with Qwen3-VL-30B")
    parser.add_argument("--input", required=True, help="Input directory with images")
    parser.add_argument("--trigger", default="manhua_style", help="Trigger word for captions")
    parser.add_argument("--batch-size", type=int, default=BATCH_SIZE, help="Batch size for processing")
    parser.add_argument("--device", default="cuda", help="Device to use (cuda/cpu)")
    parser.add_argument("--skip-existing", action="store_true", help="Skip already captioned images")
    parser.add_argument("--model", default=MODEL_ID, help="Path or ID of the model to use")
    
    args = parser.parse_args()
    
    # Validate input directory
    input_path = Path(args.input)
    if not input_path.exists():
        print(f"Error: Input directory not found: {args.input}")
        sys.exit(1)
    
    # Get image files
    all_images = sorted([
        f for f in input_path.iterdir()
        if f.is_file() and f.suffix.lower() in SUPPORTED_EXT
    ])
    
    if args.skip_existing:
        image_files = [img for img in all_images if not img.with_suffix('.txt').exists()]
    else:
        image_files = all_images
    
    total_images = len(image_files)
    
    if total_images == 0:
        print(f"No images to caption in {args.input}")
        sys.exit(0)
    
    print(f"Found {total_images} images to caption")
    print(f"Using model: {args.model}")
    print(f"Batch size: {args.batch_size}")
    print(f"Estimated time: {total_images * 4 / 60:.0f} min on RTX 6000 (~15 img/min)")
    print()
    
    # Load model and processor
    print("Loading model (this will take 1-2 minutes)...")
    device = torch.device(args.device)
    
    try:
        from transformers import AutoModelForImageTextToText
        model = AutoModelForImageTextToText.from_pretrained(
            args.model,
            torch_dtype=DTYPE,
            device_map="auto",
            trust_remote_code=True
        )
        model.eval()
        
        processor = AutoProcessor.from_pretrained(args.model, trust_remote_code=True)
        print(f"Model loaded successfully")
        print()
    except Exception as e:
        print(f"Failed to load model: {e}")
        sys.exit(1)
    
    # Process in batches
    processed = 0
    failed = 0
    start_time = time.time()
    
    pbar = tqdm(total=total_images, desc="Captioning progress")
    for batch_start in range(0, total_images, args.batch_size):
        batch_end = min(batch_start + args.batch_size, total_images)
        batch_files = image_files[batch_start:batch_end]
        
        # Load and prepare images
        images = []
        valid_files = []
        
        for img_file in batch_files:
            try:
                img = Image.open(img_file).convert("RGB")
                images.append(img)
                valid_files.append(img_file)
            except Exception as e:
                print(f"Failed to load {img_file.name}: {e}")
                failed += 1
        
        if not images:
            continue
        
        # Process batch
        batch_num = (batch_start // args.batch_size) + 1
        total_batches = (total_images + args.batch_size - 1) // args.batch_size
        print(f"[Batch {batch_num}/{total_batches}] Processing {len(images)} images...", end=" ", flush=True)
        
        try:
            # Prepare messages with SYSTEM_PROMPT + USER_PROMPT
            messages = [
                [{"role": "user", "content": [
                    {"type": "text", "text": SYSTEM_PROMPT},
                    {"type": "image", "image": img},
                    {"type": "text", "text": USER_PROMPT}
                ]}]
                for img in images
            ]
            
            # Apply chat template
            texts = []
            for msg in messages:
                text = processor.tokenizer.apply_chat_template(
                    msg,
                    tokenize=False,
                    add_generation_prompt=True
                )
                texts.append(text)
            
            # Tokenize and generate
            inputs = processor(
                text=texts,
                images=images,
                padding=True,
                return_tensors="pt"
            ).to(device)
            
            with torch.no_grad():
                outputs = model.generate(
                    **inputs,
                    max_new_tokens=512,
                    do_sample=False,
                    temperature=0.2,
                    top_p=0.85,
                    repetition_penalty=1.05,
                    no_repeat_ngram_size=3,
                )
            
            # Decode captions
            captions = []
            
            BLACKLIST_TERMS = [
                "anime style",
                "manga style",
                "digital illustration",
                "comic art",
                "masterpiece",
                "cinematic",
                "epic",
                "beautiful",
                "dramatic",
                "fantasy",
            ]
            
            for i, output_ids in enumerate(outputs):
                # Skip input tokens
                input_len = inputs.input_ids[i].shape[0]
                output_tokens = output_ids[input_len:]
                
                caption = processor.decode(
                    output_tokens,
                    skip_special_tokens=True
                )
                
                # Sanitize unwanted generic / semantic terms
                for term in BLACKLIST_TERMS:
                    caption = caption.replace(term, "")
                
                # Cleanup repeated commas/spaces
                caption = caption.replace(",,", ",")
                caption = caption.replace(", ,", ",")
                caption = " ".join(caption.split())
                
                captions.append(caption.strip())
            
        except Exception as e:
            print(f"Error: {e}")
            captions = [""] * len(images)
            failed += len(images)
        
        # Save captions
        for img_file, caption in zip(valid_files, captions):
            txt_file = img_file.with_suffix('.txt')
            
            # Prepend trigger word
            if caption.strip():
                full_caption = f"{args.trigger}, {caption}".strip()
            else:
                full_caption = args.trigger
            
            txt_file.write_text(full_caption, encoding='utf-8')
            processed += 1
        
        # Update progress bar
        pbar.update(len(images))
        
        # Clear GPU memory
        del inputs, outputs
        torch.cuda.empty_cache()
    
    pbar.close()
    
    # Summary
    print()
    print("=" * 70)
    print(f"Captioning complete!")
    print(f"Processed: {processed}/{total_images}")
    if failed > 0:
        print(f"Failed: {failed}")
    elapsed = time.time() - start_time
    print(f"Time: {elapsed/60:.1f} minutes")
    if processed > 0:
        print(f"Rate: {processed/elapsed:.1f} images/minute")
    print("=" * 70)


if __name__ == "__main__":
    main()
