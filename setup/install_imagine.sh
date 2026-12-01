#!/usr/bin/env bash
# "Describe it": make the picture from a short description (prompt -> picture -> print).
# Run from Git Bash in the Hi3D Print Studio folder after Setup.bat:
#     bash setup/install_imagine.sh
# Installs into llm/ (about 18 GB, or 8.5 GB on smaller cards) and the engine's models folder:
#   llm/bin      llama.cpp's server, official Windows CUDA build (runs the LLM at ~90 tokens/s)
#   llm/models   Qwen3.8-27B (cards with 20 GB+) or Qwen3.5-9B, with its vision part: writes the prompt, checks the pictures
#   FLUX 3 Image Klein (5.8 GB + 4.9 GB text encoder) if your Hugging Face account has accepted its
#   licence (see below). Without it the studio draws with FLUX.2 Klein 9B, which Setup.bat already
#   installed for painting (slower: about 4 minutes for 4 pictures instead of under 1).
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$(pwd)"
MODELS="$ROOT/ComfyUI_py312/ComfyUI/models"
mkdir -p llm/bin llm/models

fetch() {   # url dest sha256
    local url="$1" dest="$2" sha="$3"
    if [ -f "$dest" ]; then echo "   have $(basename "$dest")"; return; fi
    echo "   downloading $(basename "$dest")"
    curl -L --fail -C - --retry 5 --retry-delay 10 -s -S -o "$dest.part" "$url"
    [ "$(sha256sum "$dest.part" | cut -d' ' -f1)" = "$sha" ] || { echo "   SHA-256 mismatch: $dest"; rm -f "$dest.part"; exit 1; }
    mv "$dest.part" "$dest"
}

echo "== 1/3 llama.cpp server (b12870, CUDA)"
B=b12870
CUDA_MAJOR=$(nvidia-smi | sed -n 's/.*CUDA [A-Za-z ]*Version: *\([0-9]*\).*/\1/p' | head -1)
if [ "${CUDA_MAJOR:-12}" -ge 13 ]; then
    CU=13.5; SHA_BIN=548cae57a5f267d143741d61dee3058560422c898c1fa3eda2af99258d2a61d4
    SHA_RT=c2bf4cc202bfbaaa7a0b75f5082457c3811326947bb216059b72839d844e9cba
else
    CU=12.4; SHA_BIN=6e10f9c3f24e74c0d768f1a96f03daabcb01fd73b919c9475dd920deab7fb4f8
    SHA_RT=8c79a9b226de4b3cacfd1f83d24f962d0773be79f1e7b75c6af4ded7e32ae1d6
fi
if [ ! -f llm/bin/llama-server.exe ]; then
    REL="https://github.com/ggml-org/llama.cpp/releases/download/$B"
    fetch "$REL/llama-$B-bin-win-cuda-$CU-x64.zip" "llm/bin/llama.zip" "$SHA_BIN"
    fetch "$REL/cudart-llama-bin-win-cuda-$CU-x64.zip" "llm/bin/cudart.zip" "$SHA_RT"
    (cd llm/bin && unzip -o -q llama.zip && unzip -o -q cudart.zip && rm -f llama.zip cudart.zip)
fi
llm/bin/llama-server.exe --version 2>&1 | head -1

VRAM_MB=$(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits | head -1 | tr -d ' ')
if [ "${VRAM_MB:-0}" -ge 20000 ]; then
    echo "== 2/3 Qwen3.8-27B (prompt writer and picture checker, ~17.5 GB; needs ~18 GB of graphics memory)"
    Q="https://huggingface.co/unsloth/Qwen3.8-27B-GGUF/resolve/4af51b3542f775b0a8e4b310bfb3f17e01c306c9"
    fetch "$Q/Qwen3.8-27B-UD-Q4_K_M.gguf" llm/models/Qwen3.8-27B-UD-Q4_K_M.gguf 1bce504dfecd84153666928a41d8a66706f0158d3a317bc5196b72819d7dc529
    fetch "$Q/mmproj-F16.gguf" llm/models/Qwen3.8-27B-mmproj-F16.gguf cbb841a9ee0636b2ec172f5bb8df2ea8dfeb01e90fe7c6126581d662a0b4e43e
else
    echo "== 2/3 Qwen3.5-9B (prompt writer and picture checker, ~8.4 GB; for cards under 20 GB)"
    Q="https://huggingface.co/unsloth/Qwen3.5-9B-GGUF/resolve/3885219b6810b007914f3a7950a8d1b469d598a5"
    fetch "$Q/Qwen3.5-9B-Q6_K.gguf" llm/models/Qwen3.5-9B-Q6_K.gguf 91898433cf5ce0a8f45516a4cc3e9343b6e01d052d01f684309098c66a326c59
    fetch "$Q/mmproj-F16.gguf" llm/models/Qwen3.5-9B-mmproj-F16.gguf f70dc3509053962b0d0d3ee8a7eacebf5d60aa560cad78254ae8698516ae029f
fi

echo "== 3/3 FLUX 3 Image Klein (optional, gated)"
# The repository is gated: log in at huggingface.co, accept the licence on
# https://huggingface.co/black-forest-labs/flux-3-image-klein-comfy, create a Read token at
# https://huggingface.co/settings/tokens and save it (paste it when asked, answer n to "git credential"):
#     ComfyUI_py312/python_embeded/python.exe -c "from huggingface_hub import login; login()"
REPO=black-forest-labs/flux-3-image-klein-comfy
TOKEN_FILE="${HF_HOME:-$USERPROFILE/.cache/huggingface}/token"
TOKEN="${HF_TOKEN:-$( [ -f "$TOKEN_FILE" ] && cat "$TOKEN_FILE" || true)}"
if [ -f "$MODELS/diffusion_models/flux3-image-klein-int8-convrot.safetensors" ]; then
    echo "   have FLUX 3 Image Klein"
elif [ -z "$TOKEN" ]; then
    echo "   skipped: no Hugging Face token (the studio uses FLUX.2 Klein 9B instead; see the comment above)"
else
    code=$(curl -s -o /dev/null -w "%{http_code}" -I -H "Authorization: Bearer $TOKEN" \
        "https://huggingface.co/$REPO/resolve/main/diffusion_models/flux3-image-klein-int8-convrot.safetensors")
    if [ "$code" = "200" ] || [ "$code" = "302" ]; then
        # (the embedded Python's hf.exe command line fails: it has no venv module; the Python API works)
        HF_HOME="$ROOT/llm/.hf_home" HF_TOKEN="$TOKEN" ComfyUI_py312/python_embeded/python.exe -s -c "
from huggingface_hub import hf_hub_download
for f in ['diffusion_models/flux3-image-klein-int8-convrot.safetensors', 'text_encoders/qwen3vl_4b_int8_convrot.safetensors']:
    print(hf_hub_download('$REPO', f, local_dir='ComfyUI_py312/ComfyUI/models'))
"
    else
        echo "   skipped: your token has no access yet (HTTP $code). Accept the licence on"
        echo "   https://huggingface.co/$REPO and run this script again."
    fi
fi
echo
echo "Done. Restart the studio: 'Describe it' appears next to 'Picture' in New print."
