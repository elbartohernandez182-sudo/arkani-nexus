#!/bin/bash
# iniciar_nexus_rad.sh — arranque de NEXUS-RAD con un solo doble-click.
# Levanta el servidor (si no esta ya corriendo) y abre el navegador.

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$DIR" || exit 1

PUERTO=8090
# v6: HOST=0.0.0.0 para abrirlo desde otros equipos de tu red / Tailscale.
# Para dejarlo solo en este equipo: RAD_HOST=127.0.0.1 ./iniciar_nexus_rad.sh
HOST="${RAD_HOST:-0.0.0.0}"
URL="http://127.0.0.1:${PUERTO}"
LOG="$DIR/nexus_rad_server.log"
PIDFILE="$DIR/.nexus_rad.pid"

notificar() {
    # Usa notify-send si existe (aviso de escritorio); si no, no truena.
    command -v notify-send >/dev/null 2>&1 && notify-send "NEXUS-RAD" "$1" 2>/dev/null
}

# Si ya esta corriendo (por PID guardado y realmente vivo), solo abre el navegador.
if [ -f "$PIDFILE" ] && kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
    echo "NEXUS-RAD ya estaba corriendo (PID $(cat "$PIDFILE")). Abriendo navegador..."
    xdg-open "$URL" >/dev/null 2>&1 &
    exit 0
fi

# Elegir interprete: venv del proyecto si existe, si no el python3 del sistema.
if [ -x "$DIR/venv/bin/python" ]; then
    PY="$DIR/venv/bin/python"
elif [ -x "$DIR/.venv/bin/python" ]; then
    PY="$DIR/.venv/bin/python"
else
    PY="$(command -v python3)"
fi

echo "Iniciando NEXUS-RAD con $PY ..."
notificar "Iniciando el servidor..."

# Arranca uvicorn en segundo plano, con log en archivo, y guarda su PID.
# --ws none: NEXUS-RAD no usa WebSockets (solo REST + HTML), y algunas VMs
# traen una version vieja de 'websockets' instalada por el sistema (apt)
# que choca con la que espera uvicorn -- --ws none evita cargar ese
# protocolo por completo, asi se elimina el conflicto de raiz.
nohup "$PY" -m uvicorn main:app --host "$HOST" --port "$PUERTO" --ws none > "$LOG" 2>&1 &
echo $! > "$PIDFILE"

# Espera a que el servidor realmente responda (maximo ~20s) antes de abrir el navegador.
for i in $(seq 1 40); do
    if curl -s -o /dev/null "$URL"; then
        xdg-open "$URL" >/dev/null 2>&1 &
        notificar "Listo — abriendo en el navegador"
        exit 0
    fi
    sleep 0.5
done

notificar "No respondio a tiempo, revisa nexus_rad_server.log"
echo "El servidor no respondio a tiempo. Revisa $LOG"
xdg-open "$URL" >/dev/null 2>&1 &
