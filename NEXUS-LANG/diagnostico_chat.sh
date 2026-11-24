#!/bin/bash
# Paso 1 · ¿Por qué Arkani Web contesta con JSON crudo? (no cambia nada, solo mide)
L=/opt/arkani/NEXUS/NEXUS-LANG
echo "== 1. ¿El parche de motor_dickman sigue puesto? =="
grep -c "_generacion_arkani" $L/arkani_habilidades.py 2>/dev/null | sed 's/^/  líneas del parche: /'
echo "== 2. ¿La plantilla de arkani:latest sabe de herramientas? =="
for m in arkani:latest arkani-alpha3:latest arkani-alpha4:latest; do
  n=$(ollama show "$m" --template 2>/dev/null | grep -c -E 'tool_call|\.Tools')
  echo "  $m → $n líneas con tool_call/.Tools  (0 = Ollama NO puede reconocer llamadas nativas)"
done
echo "== 3. Prueba directa a Ollama (sin Arkani Web) =="
curl -s http://127.0.0.1:11434/api/chat -d '{"model":"arkani:latest","stream":false,"options":{"temperature":0},
 "messages":[{"role":"user","content":"¿cuál es el estado del servidor?"}],
 "tools":[{"type":"function","function":{"name":"estado_sistema","description":"Estado del servidor","parameters":{"type":"object","properties":{}}}}]}' \
 | python3 -c 'import sys,json; m=json.load(sys.stdin)["message"]; print("  tool_calls nativos:", bool(m.get("tool_calls"))); print("  texto:", (m.get("content") or "")[:200])'
echo "== 4. Errores recientes del servicio =="
journalctl -u arkani -n 40 --no-pager 2>/dev/null | grep -iE "error|traceback|exception" | tail -8
echo "== 5. Archivos que me debes mandar si sigue roto =="
echo "  cd $L && tar czf ~/interfaz_para_claude.tgz arkani_web.py arkani_cerebro.py arkani_habilidades.py modulos.json templates/index.html"
echo DIAGNOSTICO_OK
