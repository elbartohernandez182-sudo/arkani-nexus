#!/usr/bin/env bash
# ciclo_dia.sh — MAESTROS DE 9:00 A 13:00 (cron 9:00). Lo mismo que hacía el ciclo de la 1 am, comprimido en 4 horas:
#   digestión → Qwen 3.8 enseña código (verificado en sandbox) → Blender → un maestro de texto por día (rota) →
#   relleno de la biblioteca → reinicio de la web. A las 13:00 en punto la GPU queda libre para los usuarios.
[ -f /opt/arkani/NEXUS/modelos/maestro.env ] && . /opt/arkani/NEXUS/modelos/maestro.env
L=/opt/arkani/NEXUS/NEXUS-LANG; LOG=/opt/arkani/NEXUS/memoria_fractal/ciclo_maestros.log
exec >>"$LOG" 2>&1
FIN=$(date -d "13:00" +%s)
echo "═══ $(date '+%F %T') · CICLO DE MAESTROS DE DÍA (hasta 13:00) ═══"
if pgrep -f "entrenar_alpha1|evolucionar.sh|semilla_entrenar.py" >/dev/null; then echo "⏸ Hay un entrenamiento activo: hoy no hay ciclo."; exit 0; fi
bash "$L/turno_hermes.sh" --detener >/dev/null 2>&1
cd "$L" && source venv/bin/activate
quedan(){ echo $(( (FIN - $(date +%s)) / 60 )); }
# corre "$@" con un tope de $1 minutos, sin pasarse de las 12:45 (15 min de reserva para cerrar)
tramo(){ local tope=$1; shift; local q=$(( $(quedan) - 15 )); [ "$q" -lt 10 ] && { echo "⏭ sin tiempo para: $*"; return; }
         local m=$(( tope < q ? tope : q )); echo "▶ $(date +%H:%M) ($m min) $*"
         timeout "${m}m" "$@" || echo "   (tiempo cumplido o terminó con aviso)"; }
tramo 45 ./ciclo_nocturno.sh
TEMAS=general; docker images | grep -q arkani-sandbox-ciencia && TEMAS=todos
tramo 75 env ARKANI_MAESTRO_CODIGO=qwen3.8:27b python3 cosecha_codigo.py --horas 1.15 --temas $TEMAS
tramo 30 bash -c "cd $L/blender_arkani && ARKANI_MAESTRO_CODIGO=qwen3.8:27b python3 cosecha_blender.py --horas 0.4"
MAESTROS=("llama3.1:8b" "deepseek-r1:14b" "medgemma:4b" "hf.co/gabriellarson/Hermes-4-14B-GGUF:Q4_K_M")
M=${MAESTROS[$(( 10#$(date +%j) % ${#MAESTROS[@]} ))]}
echo "📚 maestro de texto de hoy: $M"
tramo 45 env ARKANI_MAESTRO_TEXTO="$M" python3 cosecha_destilacion.py --horas 0.65 --solo-texto
python3 cosecha_codigo.py --estado; python3 cosecha_destilacion.py --estado
timeout 12m python3 rellenar_digeridos.py --horas 26 || echo "(relleno: no terminó o no hizo falta)"
for m in $(ollama ps 2>/dev/null | awk 'NR>1{print $1}'); do ollama stop "$m"; done
if sudo -n systemctl restart arkani arkani-estudio 2>/dev/null; then echo "🔄 Web reiniciada"; else echo "⚠ No pude reiniciar la web"; fi
echo "═══ $(date '+%F %T') · FIN (GPU libre para los usuarios) ═══"
