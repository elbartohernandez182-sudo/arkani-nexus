#!/usr/bin/env bash
# CICLO NOCTURNO v3 (1:00 a ~8:30): digerir lo nuevo → maestros de código (temas ampliados, verificados en
# el sandbox) → Llama, DeepSeek y MedGemma enseñan sobre la memoria. Nunca corre si hay un entrenamiento activo.
L=/opt/arkani/NEXUS/NEXUS-LANG; LOG=/opt/arkani/NEXUS/memoria_fractal/ciclo_maestros.log
exec >>"$LOG" 2>&1
echo "═══ $(date '+%F %T') · CICLO DE MAESTROS ═══"
if pgrep -f "entrenar_alpha1|evolucionar.sh" >/dev/null; then echo "⏸ Hay un entrenamiento activo: hoy no hay ciclo."; exit 0; fi
cd "$L" && source venv/bin/activate
timeout 2h ./ciclo_nocturno.sh || echo "(digestión: tiempo cumplido)"
TEMAS=general; docker images | grep -q arkani-sandbox-ciencia && TEMAS=todos
timeout 150m python3 cosecha_codigo.py --horas 2.5 --temas $TEMAS
ARKANI_MAESTRO_TEXTO=llama3.1:8b timeout 65m python3 cosecha_destilacion.py --horas 1 --solo-texto
ARKANI_MAESTRO_TEXTO=deepseek-r1:14b timeout 65m python3 cosecha_destilacion.py --horas 1 --solo-texto
# MedGemma: maestro médico (solo texto, con la aduana de fidelidad de siempre)
ARKANI_MAESTRO_TEXTO=medgemma:4b timeout 65m python3 cosecha_destilacion.py --horas 1 --solo-texto
python3 cosecha_codigo.py --estado; python3 cosecha_destilacion.py --estado
echo "═══ $(date '+%F %T') · FIN ═══"
