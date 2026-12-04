#!/usr/bin/env bash
# Optional shape model "VecShape + D3D": VecShape builds the shape, FLUX 3 redraws the picture as
# grey clay, and Direct3D-V3 adds sharp detail at 1536 (PixelArtistry's chain, by MostAadTech's nodes).
# Run from Git Bash in the Hi3D Print Studio folder after Setup.bat and setup/install_imagine.sh
# (it needs FLUX 3 Image Klein for the clay picture):
#     bash setup/install_vecshape.sh
# Installs (about 13 GB on disk; 17 GB more is downloaded for a while and converted to INT8):
#   custom_nodes/ComfyUI-Direct3D-V3   the Direct3D-V3 node, its own private Python runtime and INT8 weights
#   custom_nodes/VecShape-ComfyUI-nodes the VecShape nodes
#   models/VecShape_int8               the VecShape model, converted to INT8 here
# Then restart the studio: "VecShape + D3D" appears next to TRELLIS.2 and Pixal3D.
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$(pwd)"
COMFY="$ROOT/ComfyUI_py312/ComfyUI"
PY="$ROOT/ComfyUI_py312/python_embeded/python.exe"
WORK="$ROOT/llm/.vecshape-install"
mkdir -p "$WORK"
# Caches on this drive, not C:
export UV_PYTHON_INSTALL_DIR="$ROOT/llm/.uv-python" UV_CACHE_DIR="$ROOT/llm/.uv-cache"
export HF_HOME="$ROOT/llm/.hf_home" PIP_CACHE_DIR="$ROOT/llm/.pip-cache" PYTHONUTF8=1
TOKEN_FILE="$HOME/.cache/huggingface/token"
[ -f "$TOKEN_FILE" ] && export HF_TOKEN="$(cat "$TOKEN_FILE")"

fetch() {   # url dest [sha256]
    local url="$1" dest="$2" sha="${3:-}"
    if [ -f "$dest" ]; then echo "   have $(basename "$dest")"; return; fi
    echo "   downloading $(basename "$dest")"
    curl -L --fail -C - --retry 5 --retry-delay 10 -s -S -o "$dest.part" "$url"
    if [ -n "$sha" ] && [ "$(sha256sum "$dest.part" | cut -d' ' -f1)" != "$sha" ]; then
        echo "   SHA-256 mismatch: $dest"; rm -f "$dest.part"; exit 1
    fi
    mv "$dest.part" "$dest"
}
unzip_to() {   # zip dir   (Python: Git Bash's tar can't read these zips)
    "$PY" -I -c "import sys, zipfile; zipfile.ZipFile(sys.argv[1]).extractall(sys.argv[2])" "$1" "$2"
}

echo "== 1/3 Direct3D-V3 node (MostAadTech, INT8, cu128) and its weights"
N="$COMFY/custom_nodes/ComfyUI-Direct3D-V3"
if [ ! -d "$N" ]; then
    Z=ComfyUI-Direct3D-V3-Windows-cu128_int8_v2.zip
    fetch "https://github.com/Mstafa-awad/Direct3D-V3_Comfyui_Nodes/raw/bb4cdc9ef50b00e5278b9755cb777c4a46a017ad/$Z" \
        "$WORK/$Z" d377591ad4414ed6a3999abe4ae96f24e28f8134cc8202e753a017f52a9c06d6
    rm -rf "$WORK/d3d" && unzip_to "$WORK/$Z" "$WORK/d3d"
    mv "$WORK/d3d/ComfyUI-Direct3D-V3" "$N"
fi
if [ ! -d "$N/.runtime" ] || [ ! -d "$N/models/Direct3D-V3" ]; then
    # Its setup makes a private runtime with venv, which the embedded Python lacks: use uv's Python 3.12
    "$PY" -I -m uv python install 3.12
    PY312="$("$PY" -I -m uv python find 3.12)"
    (cd "$N" && "$PY312" setup_windows.py --stage 1536)
fi

echo "== 2/3 VecShape nodes (MostAadTech)"
V="$COMFY/custom_nodes/VecShape-ComfyUI-nodes"
if [ ! -d "$V" ]; then
    C=3afe2c5b9dfb72bb77a5b35ee727d23457c8b9a8
    fetch "https://github.com/Mstafa-awad/VecShape-ComfyUI-nodes/archive/$C.zip" "$WORK/vecshape-nodes.zip"
    rm -rf "$WORK/vs" && unzip_to "$WORK/vecshape-nodes.zip" "$WORK/vs"
    mv "$WORK/vs/VecShape-ComfyUI-nodes-$C" "$V"
fi

echo "== 3/3 VecShape model (DreamTech; 17.4 GB download, converted to 5 GB INT8)"
cd "$COMFY/models"
if [ ! -d VecShape_int8 ]; then
    HF=https://huggingface.co/wushuang98/VecShape/resolve/91ce3b055dd3564e5db9f519e5a63195ce640050
    SRC=_VecShape_original
    mkdir -p $SRC/dit $SRC/vea
    fetch $HF/model_index.json $SRC/model_index.json
    fetch $HF/config.json $SRC/config.json
    fetch $HF/LICENSE $SRC/LICENSE
    fetch $HF/dit/config.json $SRC/dit/config.json
    fetch $HF/vae_decoder/config.json $SRC/vea/config.json
    fetch $HF/vae_decoder/model.safetensors $SRC/vea/model.safetensors 4d80fd3c9aeaa65641b2de51aaea55e986a85ed584a43d9f03527cb649df17dd
    fetch $HF/dit/model.safetensors $SRC/dit/model.safetensors 771b2267d7612ab94a4ef5add30ba6108c649334312f2f563e5735a000bcc7f6
    rm -rf VecShape_int8_part
    "$PY" -I "$V/tools/quantize_vecshape.py" $SRC VecShape_int8_part
    mv VecShape_int8_part VecShape_int8 && rm -rf $SRC
fi
rm -rf "$WORK"
echo "Done. Restart Hi3D Print Studio; pick \"VecShape + D3D\" under Shape model."
echo "(VecShape fetches its image encoder, DINOv2-large, 1.2 GB, on its first run.)"
