#!/usr/bin/env bash
# OCR de los PDF escaneados (texto en español) y luego digestión fractal
B=/opt/arkani/NEXUS/biblioteca/radiologia; LOG=/opt/arkani/NEXUS/noche_seram.log; T=/opt/arkani/NEXUS/tmp_ocr
exec >>"$LOG" 2>&1; mkdir -p "$T"
for f in ~/Descargas/*esencial*.pdf; do
  n="SERAM_$(basename "$f" .pdf | tr ' ' '_')"
  echo "═══ $(date '+%F %T') · OCR de $n ═══"
  ocrmypdf -l spa --force-ocr --optimize 0 -j 24 --output-type pdf --sidecar "$T/$n.txt" "$f" "$T/$n.pdf" \
    && sed '/ERRNVPHGLFRVRUJ/d' "$T/$n.txt" > "$B/$n.txt" && rm -f "$T/$n.pdf"
  ls -lh "$B/$n.txt"
done
echo "═══ $(date '+%F %T') · Digestión fractal (máximo 6 h) ═══"
cd /opt/arkani/NEXUS/NEXUS-LANG && source venv/bin/activate
timeout 6h python3 digestion_fractal.py --carpeta "$B"
python3 digestion_fractal.py --estado
echo "═══ $(date '+%F %T') · FIN ═══"
