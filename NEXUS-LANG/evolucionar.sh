#!/usr/bin/env bash
# CICLO DE EVOLUCIÓN: prepara el material nuevo → entrena la siguiente generación (modo ligero)
# → examen de graduación contra el campeón. Uso:  bash evolucionar.sh          (o: bash evolucionar.sh 3)
set -e
cd /opt/arkani/NEXUS/NEXUS-LANG
N="${1:-$(( $(ls -d /opt/arkani/NEXUS/modelos/arkani-alpha[0-9]* 2>/dev/null | grep -v prueba | wc -l) + 1 ))}"
NOMBRE="arkani-alpha${N}"
LOG=/opt/arkani/NEXUS/modelos/${NOMBRE}.log
if pgrep -f "cosecha_codigo|cosecha_destilacion|entrenar_alpha1" >/dev/null; then
  echo "❌ Hay una cosecha o un entrenamiento corriendo: espera a que termine (la GPU es una sola)."; exit 1; fi
echo "═══ $(date '+%F %T') · Generación ${NOMBRE} ═══" | tee -a "$LOG"
source venv/bin/activate
python3 - <<'PY'
import json;p='/opt/arkani/NEXUS/memoria_fractal/destilacion/dataset_codigo.jsonl';v=set();s=[]
for l in open(p,encoding='utf-8'):
    k=json.loads(l)['instruction'].lower()
    if k not in v: v.add(k); s.append(l)
open(p,'w',encoding='utf-8').writelines(s);print('Ejercicios de código únicos:',len(s))
PY
python3 preparar_dataset_mini.py | tail -3 | tee -a "$LOG"
pkill -f arkani_web.py || true
/opt/arkani/NEXUS/venv-entrenamiento/bin/python entrenar_alpha1.py --nombre "$NOMBRE" --horas 0 --seq 512 --memoria 0.80 --pausa 1 >> "$LOG" 2>&1
grep -q "NACIÓ ${NOMBRE}" "$LOG" || { echo "❌ ${NOMBRE} no nació: revisa ${LOG}"; exit 1; }
python3 graduacion.py --candidato "$NOMBRE" | tee -a "$LOG"
echo "Si se graduó, despliega con:  bash desplegar_alpha1.sh ${NOMBRE}"
