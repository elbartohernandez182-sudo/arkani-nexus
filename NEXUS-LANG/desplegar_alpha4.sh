#!/bin/bash
# Paso 2 · Poner alpha4 como motor DE VERDAD (hoy arkani:latest = alpha3)
set -e
L=/opt/arkani/NEXUS/NEXUS-LANG
C=/opt/arkani/NEXUS/modelos/campeon.json
ollama list | grep -q "^arkani-alpha4:" || { echo "❌ No existe arkani-alpha4 en Ollama"; exit 1; }
t=$(ollama show arkani-alpha4:latest --template | grep -c -E 'tool_call|\.Tools' || true)
[ "$t" -gt 0 ] || echo "⚠ La plantilla de alpha4 no menciona herramientas: desplegar_alpha1.sh debe ponérsela (revisa el paso 3)."
echo "1) Respaldo del motor actual (alpha3)…"
ollama cp arkani:latest arkani-antes-alpha4:respaldo
echo "2) Desplegando alpha4…"
cd $L && bash desplegar_alpha1.sh arkani-alpha4
echo "3) Plantilla del nuevo arkani:latest:"
ollama show arkani:latest --template | grep -c -E 'tool_call|\.Tools' | sed 's/^/   líneas con herramientas: /'
echo "4) campeon.json…"
cp "$C" "$C.antes_alpha4" 2>/dev/null || true
printf '{"campeon": "arkani-alpha4", "desde": "%s"}\n' "$(date '+%F %T')" > "$C"
arkani reiniciar
python3 $L/motor_dickman.py
echo "Si algo sale mal:  ollama cp arkani-antes-alpha4:respaldo arkani:latest && cp $C.antes_alpha4 $C && arkani reiniciar"
echo ALPHA4_DESPLEGADO
