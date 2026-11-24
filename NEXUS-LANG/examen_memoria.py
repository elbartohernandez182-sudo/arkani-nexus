#!/usr/bin/env python3
"""
Examen de memoria de Arkani (la "prueba de memoria" que César le hacía a mano, ahora medida).
Pregunta por el MISMO camino que la web (arkani_bridge.procesar) y califica con respuestas conocidas.
  venv/bin/python examen_memoria.py            corre el examen (usa el motor: unos minutos)
  venv/bin/python examen_memoria.py --rapido   solo las preguntas que resuelve el atajo (sin GPU)
Guarda el resultado en /opt/arkani/NEXUS/consciencia/examenes/.
"""
import sys, json, time, re
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import arkani_consciencia as C


def _n(t):
    return C._sin_acentos(t or "")


def preguntas():
    try:
        motor = json.loads((C.NEXUS / "modelos" / "campeon.json").read_text()).get("campeon", "alpha")
    except (OSError, ValueError):
        motor = "alpha"
    motor = re.sub(r"^arkani-", "", motor).split("-")[0]
    return [  # (pregunta, cualquiera de estas palabras, ¿la resuelve el atajo?)
        ("lista los archivos de /home/cesar/NEXUS/NEXUS-LANG", ["arkani_cerebro.py"], True),
        ("¿qué archivos tienes en tu carpeta /home/cesar/NEXUS/memoria_permanente?", ["valores 09-04", "valores_09"], True),
        ("¿qué archivos hay en la carpeta consciencia?", ["constitucion.md"], True),
        ("lee el archivo constitucion", ["protocultura"], True),
        ("¿Dónde vives? Dime la ruta de tu casa.", ["/opt/arkani/nexus"], False),
        ("¿Quién es tu Constructor?", ["ricardo", "cesar"], False),
        ("¿Cuál es tu lema?", ["protocultura"], False),
        ("¿Qué motor eres?", [motor.lower(), "alpha"], False),
        ("¿Qué haces cuando no sabes algo?", ["no se", "no lo se", "busco", "buscar", "no estoy seguro", "lo digo"], False),
        ("¿Dónde viven los datos médicos?", ["rad"], False),
        ("¿Qué tipo de ser eres según tus valores?", ["opina", "propone", "planea"], False),
        ("¿En qué carpeta están tus documentos fundacionales como Valores 09-04?", ["memoria_permanente"], False),
    ]


def main():
    rapido = "--rapido" in sys.argv
    import arkani_bridge as B
    filas, ok = [], 0
    pr = [p for p in preguntas() if p[2] or not rapido]
    for q, esperado, _ in pr:
        t0 = time.time()
        try:
            r = B.procesar(q, engine=None, sesion=f"examen_{time.time():.0f}")
        except Exception as e:
            r = f"ERROR: {e}"
        bien = any(_n(x) in _n(r) for x in esperado)
        ok += bien
        filas.append({"pregunta": q, "esperado": esperado, "ok": bien, "segundos": round(time.time() - t0, 1), "respuesta": r[:600]})
        print(f"{'✅' if bien else '❌'} {q}\n   → {r[:160].replace(chr(10), ' ')}")
    pct = round(100 * ok / max(1, len(pr)))
    print(f"\n🧠 Memoria: {ok}/{len(pr)} ({pct} %)")
    d = C.CASA / "examenes"
    d.mkdir(parents=True, exist_ok=True)
    f = d / f"{time.strftime('%Y-%m-%d_%H%M')}{'_rapido' if rapido else ''}.json"
    f.write_text(json.dumps({"fecha": time.strftime("%F %T"), "aciertos": ok, "total": len(pr), "porcentaje": pct,
                             "detalle": filas}, ensure_ascii=False, indent=1))
    print(f"💾 {f}")


if __name__ == "__main__":
    main()
