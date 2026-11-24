#!/bin/bash
# Poner alpha4 como motor SIN usar desplegar_alpha1.sh (ese pide un GGUF, por eso dio "no FROM line").
# Idea: se toma la ficha COMPLETA del motor actual (plantilla de herramientas, SYSTEM, parámetros)
# y solo se cambia la línea FROM por arkani-alpha4 (hereda sus pesos). Misma personalidad, cerebro nuevo.
set -euo pipefail
L=/opt/arkani/NEXUS/NEXUS-LANG
C=/opt/arkani/NEXUS/modelos/campeon.json
T=$(mktemp -d)
ollama list | grep -q "^arkani-antes-alpha4:respaldo" || ollama cp arkani:latest arkani-antes-alpha4:respaldo
NUEVO=$(ollama show arkani-alpha4:latest --modelfile | grep -m1 '^FROM ' | cut -c6-)
VIEJO=$(ollama show arkani:latest --modelfile | grep -m1 '^FROM ' | cut -c6-)
[ -n "$NUEVO" ] || { echo "❌ No encontré los pesos de alpha4"; exit 1; }
[ "$NUEVO" != "$VIEJO" ] || { echo "ℹ arkani:latest YA usa los pesos de alpha4"; exit 0; }
echo "Pesos actuales: ${VIEJO##*/}"
echo "Pesos alpha4:   ${NUEVO##*/}"
ollama show arkani:latest --modelfile | awk -v n="arkani-alpha4:latest" '/^FROM /&&!h{print "FROM " n; h=1; next} {print}' > "$T/Modelfile"
grep -c '^FROM ' "$T/Modelfile" | grep -qx 1 || { echo "❌ Modelfile raro (más de un FROM)"; exit 1; }
ollama create arkani:latest -f "$T/Modelfile"
H=$(ollama show arkani:latest --template | grep -c -E 'tool_call|\.Tools' || true)
echo "Plantilla de herramientas: $H líneas (antes 8)"
cp "$C" "$C.antes_alpha4" 2>/dev/null || true
printf '{"campeon": "arkani-alpha4", "desde": "%s"}\n' "$(date '+%F %T')" > "$C"
arkani reiniciar
python3 $L/motor_dickman.py | head -20
echo
echo "Regresar a alpha3:  ollama cp arkani-antes-alpha4:respaldo arkani:latest && cp $C.antes_alpha4 $C && arkani reiniciar"
echo ALPHA4_DESPLEGADO
