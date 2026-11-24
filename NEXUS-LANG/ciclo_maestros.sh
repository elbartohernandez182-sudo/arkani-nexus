#!/usr/bin/env bash
[ -f /opt/arkani/NEXUS/modelos/maestro.env ] && . /opt/arkani/NEXUS/modelos/maestro.env   # maestro elegido con el Vigía
# CICLO NOCTURNO v3 (1:00 a ~8:30): digerir lo nuevo → maestros de código (temas ampliados, verificados en
# el sandbox) → Llama, DeepSeek y MedGemma enseñan sobre la memoria. Nunca corre si hay un entrenamiento activo.
L=/opt/arkani/NEXUS/NEXUS-LANG; LOG=/opt/arkani/NEXUS/memoria_fractal/ciclo_maestros.log
exec >>"$LOG" 2>&1
echo "═══ $(date '+%F %T') · CICLO DE MAESTROS ═══"
bash /opt/arkani/NEXUS/NEXUS-LANG/turno_hermes.sh --detener   # TURNO_HERMES: el de día cede la GPU
if pgrep -f "entrenar_alpha1|evolucionar.sh" >/dev/null; then echo "⏸ Hay un entrenamiento activo: hoy no hay ciclo."; exit 0; fi
cd "$L" && source venv/bin/activate
timeout 2h ./ciclo_nocturno.sh || echo "(digestión: tiempo cumplido)"
TEMAS=general; docker images | grep -q arkani-sandbox-ciencia && TEMAS=todos
ARKANI_MAESTRO_CODIGO=qwen3.8:27b timeout 150m python3 cosecha_codigo.py --horas 2.5 --temas $TEMAS
( cd /opt/arkani/NEXUS/NEXUS-LANG/blender_arkani && ARKANI_MAESTRO_CODIGO=qwen3.8:27b timeout 70m python3 cosecha_blender.py --horas 1 )   # BLENDER_ARKANI
ARKANI_MAESTRO_TEXTO=llama3.1:8b timeout 65m python3 cosecha_destilacion.py --horas 1 --solo-texto
ARKANI_MAESTRO_TEXTO=deepseek-r1:14b timeout 65m python3 cosecha_destilacion.py --horas 1 --solo-texto
# MedGemma: maestro médico (solo texto, con la aduana de fidelidad de siempre)
ARKANI_MAESTRO_TEXTO=medgemma:4b timeout 65m python3 cosecha_destilacion.py --horas 1 --solo-texto
python3 cosecha_codigo.py --estado; python3 cosecha_destilacion.py --estado
# FASE0: prevención de la biblioteca. Lo que la digestión rechazó esta noche queda buscable (texto original),
# y la web se reinicia para que vea la biblioteca nueva. Un solo escritor a la vez.
timeout 30m python3 rellenar_digeridos.py --horas 26 || echo "(relleno: no terminó o no hizo falta)"
if sudo -n systemctl restart arkani arkani-estudio 2>/dev/null; then echo "🔄 Web reiniciada"; else echo "⚠ No pude reiniciar la web: falta el permiso del paso 6 del LEEME de Fase 0 (corre 'arkani reiniciar' a mano)"; fi
echo "═══ $(date '+%F %T') · FIN ═══"
# TURNO_HERMES: al terminar la noche, Hermes sigue enseñando de día hasta las 00:30
setsid nohup bash /opt/arkani/NEXUS/NEXUS-LANG/turno_hermes.sh >/dev/null 2>&1 < /dev/null &
