#!/usr/bin/env bash
# TURNO DE DÍA · Hermes enseña (texto y código, alternando bloques de 2 h) desde que termina el ciclo nocturno
# hasta las 00:30. Lo lanza el final de ciclo_maestros.sh; el inicio del ciclo lo detiene por seguridad.
# Uso:  bash turno_hermes.sh            (normalmente lo lanza el ciclo; también se puede a mano)
#       bash turno_hermes.sh --detener  (lo detiene, con todo lo que esté corriendo)
#       bash turno_hermes.sh --estado
L="${ARKANI_LANG:-/opt/arkani/NEXUS/NEXUS-LANG}"
DIR="${ARKANI_TURNO_DIR:-/opt/arkani/NEXUS/memoria_fractal}"
LOG="$DIR/turno_hermes.log"; PID="$DIR/turno_hermes.pid"
HERMES="${ARKANI_HERMES:-hf.co/gabriellarson/Hermes-4-14B-GGUF:Q4_K_M}"
HORA_FIN="${ARKANI_TURNO_FIN:-13:00}"     # el ciclo nocturno empieza a la 1:00
BLOQUE="${ARKANI_TURNO_BLOQUE:-7200}"      # segundos por bloque (2 h)

vivo() { [ -f "$PID" ] && kill -0 "$(cat "$PID")" 2>/dev/null; }

case "${1:-}" in
  --detener)
    if vivo; then kill -- -"$(cat "$PID")" 2>/dev/null; sleep 1; echo "turno de Hermes detenido"; else echo "no había turno corriendo"; fi
    rm -f "$PID"; exit 0 ;;
  --estado)
    if vivo; then echo "turno de Hermes CORRIENDO (pid $(cat "$PID"))"; else echo "turno de Hermes detenido"; fi
    tail -4 "$LOG" 2>/dev/null; exit 0 ;;
esac

faltan() {   # segundos que faltan para HORA_FIN (hoy o mañana)
  local ahora hoy
  ahora=$(date +%s); hoy=$(date -d "today $HORA_FIN" +%s)
  if [ "$ahora" -lt "$hoy" ]; then echo $((hoy - ahora)); else echo $(( $(date -d "tomorrow $HORA_FIN" +%s) - ahora )); fi
}

mkdir -p "$DIR"; exec >>"$LOG" 2>&1
echo "═══ $(date '+%F %T') · TURNO DE HERMES · hasta las $HORA_FIN ═══"
if vivo; then echo "ya hay un turno corriendo: salgo"; exit 0; fi
if pgrep -f '[e]ntrenar_alpha1|[l]anzar_alpha|[g]raduacion.py|[c]iclo_maestros.sh' >/dev/null; then
  echo "⏸ hay entrenamiento, graduación o ciclo nocturno: hoy no hay turno"; exit 0; fi
if [ "$(faltan)" -gt $((22 * 3600)) ]; then echo "⏸ ya casi empieza el ciclo nocturno: no arranco"; exit 0; fi
echo $$ > "$PID"; FIN_EPOCH=$(( $(date +%s) + $(faltan) ))   # hora de fin fija
trap 'rm -f "$PID"' EXIT

cd "$L" || exit 1
[ -f venv/bin/activate ] && source venv/bin/activate
TEMAS=general; docker images 2>/dev/null | grep -q arkani-sandbox-ciencia && TEMAS=todos

while :; do
  for TIPO in texto codigo; do
    r=$(( FIN_EPOCH - $(date +%s) )); [ "$r" -lt 900 ] && break 2           # menos de 15 min: se acabó el turno
    t=$(( r < BLOQUE ? r : BLOQUE )); h=$(python3 -c "print(round($t/3600, 2))")
    echo "── $(date '+%F %T') · $TIPO · $((t / 60)) min"
    if [ "$TIPO" = texto ]; then
      ARKANI_MAESTRO_TEXTO="$HERMES" timeout --foreground "$t" python3 cosecha_destilacion.py --horas "$h" --solo-texto 2>&1 | tail -3
    else
      ARKANI_MAESTRO_CODIGO="${ARKANI_TURNO_CODIGO:-qwen3.8:27b}" timeout --foreground "$t" python3 cosecha_codigo.py --horas "$h" --temas "$TEMAS" 2>&1 | tail -3
    fi
  done
done
echo "═══ $(date '+%F %T') · FIN DEL TURNO ═══"
