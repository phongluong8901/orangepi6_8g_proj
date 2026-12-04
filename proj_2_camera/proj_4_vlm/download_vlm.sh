#!/usr/bin/env bash
set -e

MODEL_DIR="/root/opi6_vision/vlm_models"
mkdir -p "$MODEL_DIR"
cd "$MODEL_DIR"

BASE_URL="https://hf-mirror.com/ggml-org/Qwen2-VL-2B-Instruct-GGUF/resolve/main"

if ! command -v aria2c >/dev/null 2>&1; then
    echo "=== Cai aria2 de tai da luong (8x nhanh hon) ==="
    apt-get update -qq && apt-get install -y -qq aria2 || true
fi

download_file() {
    local fname="$1"
    local url="${BASE_URL}/${fname}"
    if command -v aria2c >/dev/null 2>&1; then
        aria2c -c -x 8 -s 8 -k 1M --file-allocation=none -o "$fname" "$url"
    else
        curl -L -C - "$url" -o "$fname"
    fi
}

echo "=== [1/2] Tai Qwen2-VL-2B-Instruct-Q4_K_M.gguf (~986 MB) ==="
download_file "Qwen2-VL-2B-Instruct-Q4_K_M.gguf"

echo "=== [2/2] Tai mmproj-Qwen2-VL-2B-Instruct-Q8_0.gguf (~676 MB) ==="
download_file "mmproj-Qwen2-VL-2B-Instruct-Q8_0.gguf"

ls -lh "$MODEL_DIR"
echo "=== Tai xong VLM GGUF cho GPU Mali-G720 Vulkan! ==="
