#!/usr/bin/env bash
# Espera a que termine el turno extra → libera RAM → lanza alpha4 (modo ligero)
LOG=/opt/arkani/NEXUS/modelos/evolucion.log
while pgrep -f "turno_extra.sh" >/dev/null; do sleep 120; done
echo "═══ $(date '+%F %T') · turno extra terminado → liberando RAM ═══" >> $LOG
docker ps -q | xargs -r docker rm -f
for m in $(ollama ps | awk 'NR>1{print $1}'); do ollama stop "$m"; done
pkill -f firefox; sleep 10
cd /opt/arkani/NEXUS/NEXUS-LANG && bash evolucionar.sh 4 >> $LOG 2>&1
