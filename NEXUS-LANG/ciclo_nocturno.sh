#!/bin/bash
# ═══════════════════════════════════════════════════════════════
# ciclo_nocturno.sh v2 — Arkani absorbe su biblioteca y conoce los proyectos
# Protocolo Wardenclyffe — ARKANI NEXUS
#
# Que hace:
#   1. Digiere (a notacion fractal + memoria chromadb) todo lo NUEVO o
#      MODIFICADO en las carpetas de BIBLIOTECA. Lo ya digerido no se repite.
#   2. Se detiene solo al cumplir HORAS_MAX (para no chocar con tu jornada).
#   3. Deja bitacora en memoria_fractal/nocturno_FECHA.log y un resumen final.
#
# Instalar en cron (ejemplo: todos los dias a la 1:00 am):
#   crontab -e
#   0 1 * * * /opt/arkani/NEXUS/NEXUS-LANG/ciclo_nocturno.sh
#
# Probar a mano:
#   ./ciclo_nocturno.sh
# ═══════════════════════════════════════════════════════════════

NEXUS="/opt/arkani/NEXUS"
LANG_DIR="$NEXUS/NEXUS-LANG"
HORAS_MAX=6

# Carpetas que Arkani debe absorber (agrega las que quieras)
BIBLIOTECA=(
  "$NEXUS/memoria_permanente"
  "$NEXUS/biblioteca/python"
  "$NEXUS/biblioteca/radiologia"
  "$NEXUS/biblioteca/programacion"
)

mkdir -p "$NEXUS/memoria_fractal"
LOG="$NEXUS/memoria_fractal/nocturno_$(date +%Y%m%d).log"
CANDADO="/tmp/arkani_ciclo_nocturno.lock"

# Un solo ciclo a la vez
exec 9>"$CANDADO"
if ! flock -n 9; then
  echo "[$(date '+%F %T')] Ya hay un ciclo corriendo; salgo." >> "$LOG"
  exit 0
fi

cd "$LANG_DIR" || exit 1
source venv/bin/activate

echo "═══ CICLO NOCTURNO $(date '+%F %T') — limite ${HORAS_MAX}h ═══" >> "$LOG"
INICIO=$(date +%s)
LIMITE=$((INICIO + HORAS_MAX * 3600))

for carpeta in "${BIBLIOTECA[@]}"; do
  [ -d "$carpeta" ] || { echo "  (no existe, omito) $carpeta" >> "$LOG"; continue; }
  AHORA=$(date +%s)
  RESTANTE=$((LIMITE - AHORA))
  if [ "$RESTANTE" -le 60 ]; then
    echo "  ⏰ Tiempo agotado; lo pendiente sigue manana." >> "$LOG"
    break
  fi
  echo "── $carpeta ($(date '+%T'), quedan $((RESTANTE / 60)) min)" >> "$LOG"
  timeout "$RESTANTE" python3 digestion_fractal.py --carpeta "$carpeta" >> "$LOG" 2>&1
  [ $? -eq 124 ] && echo "  ⏰ Corte por limite de tiempo (se reanuda manana)." >> "$LOG"
done

# v2: el codigo de los proyectos se INDEXA (rapido, sin traducir a fractal):
# Arkani sabe en que archivo esta cada cosa de NEXUS-RAD, NEXUS-WORLD, SAM...
PROYECTOS=(
  "$NEXUS/nexus_rad"
  "$NEXUS/NEXUS-WORLD"
  "$NEXUS/SAM"
  "$NEXUS/NEXUS-CAR"
  "$NEXUS/NEXUS-OFFICE"
)
for carpeta in "${PROYECTOS[@]}"; do
  [ -d "$carpeta" ] || continue
  echo "── indice de codigo: $carpeta ($(date '+%T'))" >> "$LOG"
  timeout 3600 python3 digestion_fractal.py --carpeta "$carpeta" --indexar >> "$LOG" 2>&1
done

echo "── Estado final:" >> "$LOG"
python3 digestion_fractal.py --estado >> "$LOG" 2>&1
echo "═══ FIN $(date '+%F %T') — $(( ($(date +%s) - INICIO) / 60 )) min ═══" >> "$LOG"
