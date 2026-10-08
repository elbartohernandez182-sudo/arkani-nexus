#!/usr/bin/env bash
# NEXUS-ARTE · instalación de ComfyUI + SDXL en el servidor Alpha (RX 9060 XT, ROCm)
# Uso:  bash instalar_arte.sh
set -e
BASE=/opt/arkani/NEXUS/NEXUS-ARTE
V=$BASE/venv-arte/bin
AMD=https://stable.repo.amd.com/rocm/whl-next/
mkdir -p "$BASE/salida" "$BASE/logs" && cd "$BASE"

echo "═══ 1/5 · ComfyUI ═══"
[ -d ComfyUI ] || git clone --depth 1 https://github.com/comfyanonymous/ComfyUI.git

echo "═══ 2/5 · Entorno propio (no toca venv-entrenamiento) ═══"
[ -x "$V/python" ] || python3 -m venv venv-arte
"$V/pip" install -q -U pip

echo "═══ 3/5 · PyTorch ROCm (el mismo que ya funciona en tu GPU) ═══"
"$V/pip" install --index-url "$AMD" "torch[device-gfx1200]==2.13.0+rocm10.0.0"
"$V/pip" install --index-url "$AMD" torchvision torchaudio \
  || echo "⚠ torchvision/torchaudio no están en el índice AMD: pega la salida a Claude"

echo "═══ 4/5 · Requisitos de ComfyUI (sin reinstalar torch) ═══"
grep -viE '^(torch|torchvision|torchaudio)([<>=~! ]|$)' ComfyUI/requirements.txt > /tmp/req_arte.txt
"$V/pip" install -r /tmp/req_arte.txt flask requests
"$V/python" -c "import torch;print('GPU:',torch.cuda.is_available(),torch.cuda.get_device_name(0) if torch.cuda.is_available() else '-' ,'·',torch.__version__)"

echo "═══ 5/5 · Modelo SDXL base 1.0 (~6.9 GB) ═══"
CK=ComfyUI/models/checkpoints
[ -f "$CK/sd_xl_base_1.0.safetensors" ] || \
  /opt/arkani/NEXUS/venv-entrenamiento/bin/hf download stabilityai/stable-diffusion-xl-base-1.0 \
     sd_xl_base_1.0.safetensors --local-dir "$CK"
ls -lh "$CK"/*.safetensors
echo "✅ Instalado. Siguiente: bash $BASE/arrancar_arte.sh"
