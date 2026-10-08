#!/usr/bin/env bash
# Turno extra: cosecha web hasta las 00:45 → espera al ciclo de maestros → 6 h más de cosecha (todos los temas)
cd /opt/arkani/NEXUS/NEXUS-LANG && source venv/bin/activate
LOG=/opt/arkani/NEXUS/memoria_fractal/turno_extra.log
ahora=$(date +%s); limite=$(date -d "00:45" +%s); [ "$limite" -le "$ahora" ] && limite=$(date -d "tomorrow 00:45" +%s)
horas=$(python3 -c "print(round(($limite-$ahora)/3600,2))")
echo "═══ $(date '+%F %T') · cosecha web por $horas h ═══" >> $LOG
timeout $(( limite - ahora + 300 ))s python3 cosecha_codigo.py --horas $horas --temas web >> $LOG 2>&1
sleep $(( $(date -d "01:05" +%s) > $(date +%s) ? $(date -d "01:05" +%s) - $(date +%s) : 0 ))
echo "═══ $(date '+%F %T') · esperando al ciclo de maestros ═══" >> $LOG
while pgrep -f "ciclo_maestros.sh" >/dev/null; do sleep 120; done
echo "═══ $(date '+%F %T') · ciclo terminado → 6 h de cosecha (todos los temas) ═══" >> $LOG
python3 cosecha_codigo.py --horas 6 --temas todos >> $LOG 2>&1
echo "═══ $(date '+%F %T') · FIN del turno extra ═══" >> $LOG
