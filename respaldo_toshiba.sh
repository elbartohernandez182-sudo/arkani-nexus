#!/usr/bin/env bash
# Respaldo incremental de ARKANI NEXUS al disco TOSHIBA EXT.
# La 1a vez copia todo (~40 GB); después solo lo que cambió (minutos).
# Uso:  bash respaldo_toshiba.sh            (espejo incremental)
#       bash respaldo_toshiba.sh --prueba   (muestra qué copiaría, no copia)
set -e
DISCO=$(ls -d /media/$USER/*TOSHIBA* 2>/dev/null | head -1)
[ -n "$DISCO" ] || { echo "❌ No veo el disco TOSHIBA. Conéctalo y ábrelo en el explorador de archivos."; exit 1; }
DEST="$DISCO/ARKANI_espejo"
mkdir -p "$DEST"
EXTRA=""; [ "$1" = "--prueba" ] && EXTRA="--dry-run"
echo "📦 Respaldando a $DEST ($(df -h "$DISCO" | awk 'NR==2{print $4}') libres)"
rsync -aH --info=progress2 --delete-after $EXTRA \
  --exclude 'venv/' --exclude 'venv-*/' --exclude '__pycache__/' \
  --exclude 'modelos/llama.cpp/build*/' --exclude 'NEXUS-ARTE/ComfyUI/models/' \
  --exclude 'tmp_ocr/' --exclude '*.tmp' \
  /opt/arkani/NEXUS/ "$DEST/NEXUS/"
# Modelos de Ollama: solo los nuestros (los públicos se vuelven a bajar)
mkdir -p "$DEST/ollama_modelfiles"
for m in $(ollama list | awk 'NR>1 && /arkani|medgemma/{print $1}'); do
  ollama show "$m" --modelfile > "$DEST/ollama_modelfiles/$(echo $m | tr ':/' '__').Modelfile" 2>/dev/null || true
done
crontab -l > "$DEST/crontab.txt" 2>/dev/null || true
date '+%F %T' > "$DEST/ULTIMO_RESPALDO.txt"
du -sh "$DEST" && echo "✅ Respaldo listo: $(cat "$DEST/ULTIMO_RESPALDO.txt")"
