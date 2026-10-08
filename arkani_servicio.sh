#!/usr/bin/env bash
# No arranca dos veces: si ya hay alguien en 8081, no hace nada.
ss -tln | grep -q ':8081 ' && { echo "Arkani ya estaba corriendo"; exit 0; }
cd /opt/arkani/NEXUS && ./arrancar_arkani.sh
for i in $(seq 1 30); do ss -tln | grep -q ':8081 ' && exit 0; sleep 2; done
echo "Arkani Web no abrió el puerto 8081"; exit 1
