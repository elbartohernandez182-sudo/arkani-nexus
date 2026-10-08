#!/usr/bin/env bash
# Convierte a un alumno graduado en el cerebro del Alpha (arkani:latest), con respaldo del anterior.
# Uso: bash desplegar_alpha1.sh [arkani-alpha1]      Reversa: ollama cp arkani-qwen3:respaldo arkani:latest
set -e
MODELO="${1:-arkani-alpha1}"
cd /opt/arkani/NEXUS/NEXUS-LANG
ollama list | grep -q "^${MODELO}:latest" || { echo "❌ No existe ${MODELO}"; exit 1; }
ollama list | grep -q "^arkani-qwen3:respaldo" || ollama cp arkani:latest arkani-qwen3:respaldo
ollama cp arkani:latest "arkani-anterior:respaldo" 2>/dev/null || true
if [ -f Modelfile_arkani_v6_1 ]; then
  sed "s|^FROM .*|FROM ${MODELO}:latest|" Modelfile_arkani_v6_1 > /tmp/Modelfile_campeon
else
  printf 'FROM %s:latest\n' "$MODELO" > /tmp/Modelfile_campeon
fi
ollama create arkani:latest -f /tmp/Modelfile_campeon
echo "{\"campeon\": \"${MODELO}\", \"desde\": \"$(date '+%F %T')\"}" > /opt/arkani/NEXUS/modelos/campeon.json
echo "✅ arkani:latest ahora es ${MODELO}. Respaldos: arkani-qwen3:respaldo (original) y arkani-anterior:respaldo"
echo "   Reinicia Arkani:  pkill -f arkani_web.py; cd /opt/arkani/NEXUS && ./arrancar_arkani.sh"
