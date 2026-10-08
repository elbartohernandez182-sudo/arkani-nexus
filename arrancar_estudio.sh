#!/usr/bin/env bash
# Arranca NEXUS-FUNCIONES (8097) y NEXUS-MAKER (8098). NEXUS-ARTE tiene su propio arrancar_arte.sh
PY=/opt/arkani/NEXUS/NEXUS-LANG/venv/bin/python
N=/opt/arkani/NEXUS
mkdir -p $N/NEXUS-FUNCIONES/logs $N/NEXUS-MAKER/logs
pgrep -f "funciones.py --servidor" >/dev/null || nohup $PY $N/NEXUS-FUNCIONES/funciones.py --servidor > $N/NEXUS-FUNCIONES/logs/web.log 2>&1 &
pgrep -f "maker.py --servidor"     >/dev/null || nohup $PY $N/NEXUS-MAKER/maker.py --servidor > $N/NEXUS-MAKER/logs/web.log 2>&1 &
sleep 3
IP=$(hostname -I | awk '{print $1}')
ss -tln | grep -q ':8097 ' && echo "➕ Agregar función: http://$IP:8097   clave: $(cat $N/NEXUS-FUNCIONES/.clave)" || echo "❌ FUNCIONES no arrancó: tail $N/NEXUS-FUNCIONES/logs/web.log"
ss -tln | grep -q ':8098 ' && echo "🎬 NEXUS-MAKER:    http://$IP:8098" || echo "❌ MAKER no arrancó: tail $N/NEXUS-MAKER/logs/web.log"
