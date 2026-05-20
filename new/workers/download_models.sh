#!/bin/bash
# =================================================================
# RunPod Network Volume — Model Download Script
# =================================================================

if [ -d "/runpod-volume/models" ]; then
    VOLUME_DIR="/runpod-volume"
    echo "Using existing /runpod-volume/models"
elif [ -d "/workspace/models" ]; then
    VOLUME_DIR="/workspace"
    echo "Using existing /workspace/models"
elif [ -d "/runpod-volume" ]; then
    VOLUME_DIR="/runpod-volume"
    echo "Using /runpod-volume"
elif [ -d "/workspace" ]; then
    VOLUME_DIR="/workspace"
    echo "Using /workspace"
else
    echo "No standard volume found. Using current directory."
    VOLUME_DIR="."
fi

MODELS_DIR="${VOLUME_DIR}/models"

echo "========================================"
echo "  Decoupled Pipeline — Model Setup"
echo "========================================"
echo ""
echo "Target: ${VOLUME_DIR}"
echo ""

mkdir -p "${MODELS_DIR}"

pip install -q huggingface-hub

# Tải Z-Image-Turbo (Model chính)
ZIMAGE_TURBO_DIR="${MODELS_DIR}/Z-Image-Turbo"
if [ -d "$ZIMAGE_TURBO_DIR" ] && [ "$(ls -A "$ZIMAGE_TURBO_DIR")" ]; then
    echo "Z-Image-Turbo already exists, skipping..."
else
    echo ">>> Downloading Z-Image-Turbo..."
    hf download Tongyi-MAI/Z-Image-Turbo --local-dir "${ZIMAGE_TURBO_DIR}"
fi

# Tải Qwen (Bộ não)
QWEN_DIR="${MODELS_DIR}/Qwen2.5-7B-Instruct"
if [ -d "$QWEN_DIR" ] && [ "$(ls -A "$QWEN_DIR")" ]; then
    echo "Qwen2.5 already exists, skipping..."
else
    echo ">>> Downloading Qwen2.5..."
    hf download Qwen/Qwen2.5-7B-Instruct --local-dir "${QWEN_DIR}"
fi

# Tải bộ sưu tập LoRA NSFW (Bẻ khóa)
LORA_DIR="${VOLUME_DIR}/loras/nsfw"
mkdir -p "${LORA_DIR}"
echo ">>> Downloading NSFW LoRA Collection..."
# Tải các LoRA quan trọng từ repo BIGJUTT
# Lưu ý: hf download có thể tải toàn bộ folder hoặc file lẻ
hf download BIGJUTT/nsfw-z-image-lora --local-dir "${LORA_DIR}" --include "*.safetensors"

echo "========================================"
echo "  Download Complete! All weapons loaded."
echo "========================================"
