#!/usr/bin/env bash
# Arranca ComfyUI (solo local, 127.0.0.1:8188) y la página de NEXUS-ARTE (puerto 8096)
BASE=/opt/arkani/NEXUS/NEXUS-ARTE
V=$BASE/venv-arte/bin
cd "$BASE"
if ! curl -s 127.0.0.1:8188/system_stats >/dev/null; then
  # --disable-smart-memory: suelta SDXL de la VRAM al terminar, para que Arkani recupere su GPU
  nohup "$V/python" ComfyUI/main.py --listen 127.0.0.1 --port 8188 --disable-smart-memory \
        > logs/comfyui.log 2>&1 &
  echo "ComfyUI arrancando…"; for i in $(seq 1 60); do
    curl -s 127.0.0.1:8188/system_stats >/dev/null && break; sleep 2; done
fi
curl -s 127.0.0.1:8188/system_stats >/dev/null && echo "✅ ComfyUI listo" || { echo "❌ ComfyUI no arrancó: tail -40 $BASE/logs/comfyui.log"; exit 1; }
pgrep -f "arte.py --servidor" >/dev/null || \
  nohup "$V/python" "$BASE/arte.py" --servidor > logs/arte_web.log 2>&1 &
sleep 2; echo "🎨 NEXUS-ARTE: http://$(hostname -I | awk '{print $1}'):8096"
