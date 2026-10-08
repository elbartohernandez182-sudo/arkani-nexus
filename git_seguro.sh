#!/usr/bin/env bash
# Sube a GitHub SOLO código: bloquea modelos, venvs, DICOM y archivos > 50 MB.
# Uso: bash git_seguro.sh "mensaje del commit"
set -e
cd /opt/arkani/NEXUS
for l in 'venv/' 'venv-*/' '*.gguf' '*.safetensors' '*.bin' '*.pt' '*.dcm' '*.db' \
         'modelos/' 'NEXUS-ARTE/ComfyUI/' 'NEXUS-ARTE/salida/' 'NEXUS-MAKER/medios/' \
         'NEXUS-MAKER/salida/' 'NEXUS-FUNCIONES/.clave' 'NEXUS-RAD/visor_temp/' \
         'memoria_fractal/' 'tmp_ocr/' '*.log' '__pycache__/'; do
  grep -qxF "$l" .gitignore || echo "$l" >> .gitignore
done
git add -A
GRANDES=$(git diff --cached --name-only -z | xargs -0 -r du -m 2>/dev/null | awk '$1>=50{print $2}')
if [ -n "$GRANDES" ]; then
  echo "❌ Hay archivos de 50 MB o más; no subo nada:"; echo "$GRANDES"
  git reset -q; exit 1
fi
echo "Archivos a subir: $(git diff --cached --name-only | wc -l)"
git diff --cached --stat | tail -5
git commit -m "${1:-Actualización $(date '+%F %H:%M')}" && git push origin main
