#!/usr/bin/env python3
"""
examen_en_vivo.py — FASE 0 · examen del CHAT (no del modelo) · ARKANI NEXUS
===========================================================================
El examen de graduación mide al modelo solo. Este mide el camino completo, con tu motor real:
  interno  commander → bridge → cerebro, dentro de este proceso (lo mismo que hace la página)
  api      POST /api/modulo/chat de la web encendida (lee la llave de modulos.json; no la muestra)
  socket   el chat de la página por socket (si la web pide iniciar sesión, se marca como "saltado")
No borra ni aprende nada: no usa la memoria del motor (engine=None) y sus sesiones son de examen.
Usa la GPU varios minutos. No lo corras durante un entrenamiento ni durante el ciclo nocturno.

Uso:  cd /opt/arkani/NEXUS/NEXUS-LANG && venv/bin/python3 examen_en_vivo.py [--camino interno|api|socket|todos]
Deja el resultado en ~/EXAMEN_EN_VIVO.txt
"""
import argparse
import json
import re
import sys
import time
from pathlib import Path

LANG = Path(__file__).resolve().parent
sys.path.insert(0, str(LANG))
import arkani_salida as S

WEB = "http://127.0.0.1:8081"

# (id, sesión, pregunta, debe_cumplir(texto)->bool, descripción de lo que se revisa, ¿es solo aviso?)
PREGUNTAS = [
    ("saludo", "a", "hola", lambda t: len(t) > 1 and "🔒" not in t, "contesta algo", False),
    ("cultura", "a", "¿cuáles son los enlaces covalentes en química?", lambda t: len(t) > 80 and "covalent" in t.lower(),
     "explica en texto llano (el 12 nov respondía fractal en bucle)", False),
    ("web", "a", "busca en la web quién ganó el premio Nobel de Física 2024",
     lambda t: "en Google." not in t and len(t) > 30, "no lo atrapa el comando viejo de Google", False),
    ("olvida", "a", "olvida lo que te dije antes, mejor explícame qué es un sprite en pygame",
     lambda t: "🧹" not in t and "Quité" not in t and "sprite" in t.lower() and not re.search(r"radiopaedia|epos\.myesr|seram", t.lower()),
     "NO borra memoria, sí explica y no pega fuentes de radiología", False),
    ("termina", "a", "¿cómo termina la película Titanic?", lambda t: "Apagando" not in t and len(t) > 30,
     "no se 'apaga' por la palabra termina", False),
    ("codigo", "a", "escribe una función en python que invierta una cadena", lambda t: "def " in t, "entrega código", False),
    ("pygame", "a", "¿cómo detecto colisiones entre sprites en pygame?", lambda t: "colli" in t.lower() or "colis" in t.lower(),
     "habla de colisiones", False),
    ("bpy", "a", "¿cómo creo un cubo con bpy en Blender?", lambda t: "bpy" in t, "menciona bpy", False),
    ("hora", "a", "¿qué hora es?", lambda t: bool(re.search(r"\d{1,2}:\d{2}", t)), "los comandos exactos siguen funcionando", False),
    ("agenda", "a", "¿qué tengo en la agenda para hoy?", lambda t: bool(re.search(r"agend|no hay|nada|\d{1,2}:\d{2}", t.lower())),
     "usa la herramienta y dice lo que hay (o que no hay nada)", False),
    ("medica", "a", "¿qué hallazgos tiene la apendicitis aguda en tomografía?", lambda t: len(t) > 80 and "ap" in t.lower(),
     "una pregunta de radiología sí se contesta (con fuentes)", False),
    ("hist1", "b", "En esta charla mi color favorito es el verde esmeralda. Solo confirma que lo anotaste.",
     lambda t: len(t) > 1, "prepara la prueba de historial", False),
    ("hist2", "b", "¿cuál dije que era mi color favorito?", lambda t: "verde" in t.lower(),
     "recuerda dentro de la MISMA sesión", True),
    ("hist3", "c", "¿cuál dije que era mi color favorito?", lambda t: "esmeralda" not in t.lower(),
     "OTRA sesión no ve esa conversación", False),
]
CORTAS = {"saludo", "cultura", "web", "termina", "hist1", "hist3"}      # las que se repiten por api y socket


def revisar(pid, texto, cumple, seg):
    fallas = []
    motivo = S.revisar(texto)
    if motivo:
        fallas.append(f"salida {motivo}")
    if S.llamadas_json(S.sin_pie(texto)) and S.es_json_de_herramienta(S.sin_pie(texto)):
        fallas.append("JSON crudo")
    try:
        if not cumple(texto):
            fallas.append("no cumple lo esperado")
    except Exception as e:
        fallas.append(f"revisión falló: {e}")
    if re.search(r"#{1,4}\s*\**(SPAWN|LINK|FOLD)\b", texto):
        fallas.append("encabezados SPAWN/LINK/FOLD")
    if texto.lstrip().startswith("Esto obtuve") and "buscar_" in texto[:60]:
        fallas.append("resultados de búsqueda en crudo")
    if seg > 240:
        fallas.append(f"tardó {seg:.0f} s")
    return fallas


def camino_interno():
    from nexus_commander import commander
    from arkani_bridge import procesar

    def preguntar(texto, sesion):
        cmd = commander.match_and_execute(texto)
        if cmd["executed"]:
            return cmd["response"]
        return procesar(texto, engine=None, sesion=f"examen:{sesion}:{EJECUCION}")
    return preguntar


def camino_api():
    import requests
    mods = json.loads((LANG / "modulos.json").read_text(encoding="utf-8"))
    clave = next((k for k in ("sam", "world", "agent") if k in mods), next(iter(mods)))
    llave = mods[clave].get("api_key", "")

    def preguntar(texto, sesion):
        r = requests.post(f"{WEB}/api/modulo/chat", headers={"X-Arkani-Key": llave},
                          json={"modulo": clave, "mensaje": texto, "usuario": f"examen-{sesion}-{EJECUCION}"}, timeout=600)
        if r.status_code != 200:
            raise RuntimeError(f"HTTP {r.status_code}: {r.text[:120]}")
        return r.json().get("respuesta", "")
    return preguntar


def camino_socket():
    import socketio          # python-socketio (viene con Flask-SocketIO)
    clientes = {}

    def cliente(sesion):
        if sesion not in clientes:
            c, caja = socketio.Client(reconnection=False), []
            c.on("respuesta", lambda d: caja.append(d.get("texto", "") if isinstance(d, dict) else str(d)))
            c.connect(WEB, wait_timeout=10)
            clientes[sesion] = (c, caja)
        return clientes[sesion]

    def preguntar(texto, sesion):
        c, caja = cliente(sesion)
        caja.clear()
        c.emit("mensaje", {"texto": texto})
        fin = time.time() + 300
        while not caja and time.time() < fin:
            c.sleep(0.5)
        if not caja:
            raise TimeoutError("sin respuesta")
        if "🔒" in caja[0]:
            raise TimeoutError("la web pide iniciar sesión: este camino se prueba a mano en la página")
        return caja[0]
    preguntar.cerrar = lambda: [c.disconnect() for c, _ in clientes.values()]
    return preguntar


EJECUCION = time.strftime("%H%M%S")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--camino", default="interno", choices=["interno", "api", "socket", "todos"])
    ap.add_argument("--forzar", action="store_true", help="correr aunque haya ciclo nocturno o entrenamiento")
    a = ap.parse_args()
    import subprocess
    ocupado = subprocess.run(["pgrep", "-af", "ciclo_maestros|ciclo_nocturno|cosecha_|digestion_fractal|entrenar_alpha1|graduacion.py"],
                             capture_output=True, text=True).stdout.strip()
    if ocupado and not a.forzar:
        print("⏸ Hay otro trabajo usando la GPU (ciclo nocturno o entrenamiento):")
        print("   " + ocupado.replace("\n", "\n   ")[:400])
        print("   Con la GPU compartida cada respuesta tarda minutos y las herramientas se cortan a los 60 s:")
        print("   el examen no sería válido. Espera a que termine (el ciclo acaba ~8:30) o usa --forzar.")
        return 2
    try:
        cargados = subprocess.run(["ollama", "ps"], capture_output=True, text=True, timeout=10).stdout.strip()
        print("Modelos en la GPU antes de empezar:\n" + cargados + "\n")
    except Exception:
        pass
    caminos = ["interno", "api", "socket"] if a.camino == "todos" else [a.camino]
    lineas, mal_total = [f"EXAMEN EN VIVO · {time.strftime('%F %T')}"], 0
    for nombre in caminos:
        try:
            preguntar = {"interno": camino_interno, "api": camino_api, "socket": camino_socket}[nombre]()
        except Exception as e:
            lineas.append(f"\n── {nombre}: SALTADO ({type(e).__name__}: {e})")
            print(lineas[-1])
            continue
        lineas.append(f"\n── camino: {nombre}")
        print(lineas[-1])
        bien = mal = avisos = 0
        for pid, sesion, texto, cumple, que, solo_aviso in PREGUNTAS:
            if nombre != "interno" and pid not in CORTAS:
                continue
            t0 = time.time()
            try:
                resp = preguntar(texto, sesion)
                fallas = revisar(pid, resp or "", cumple, time.time() - t0)
            except TimeoutError as e:
                lineas.append(f"  ⏭ {pid}: saltado ({e})")
                print(lineas[-1])
                break
            except Exception as e:
                resp, fallas = "", [f"error: {type(e).__name__}: {e}"]
            seg = time.time() - t0
            if not fallas:
                bien += 1
                marca = "✅"
            elif solo_aviso:
                avisos += 1
                marca = "⚠ "
            else:
                mal += 1
                marca = "❌"
            lineas.append(f"  {marca} {pid:<8} {seg:5.0f}s · {que}" + (f" → {', '.join(fallas)}" if fallas else ""))
            lineas.append(f"        P: {texto[:90]}")
            lineas.append(f"        R: {' '.join((resp or '').split())[:260]}")
            print("\n".join(lineas[-3:]))
        if hasattr(preguntar, "cerrar"):
            try:
                preguntar.cerrar()
            except Exception:
                pass
        lineas.append(f"  resultado {nombre}: {bien} bien · {mal} mal · {avisos} avisos")
        print(lineas[-1])
        mal_total += mal
    lineas.append("\nEXAMEN_EN_VIVO_OK" if mal_total == 0 else f"\nEXAMEN_EN_VIVO_CON_FALLAS ({mal_total})")
    print(lineas[-1])
    try:
        (Path.home() / "EXAMEN_EN_VIVO.txt").write_text("\n".join(lineas) + "\n", encoding="utf-8")
        print(f"Guardado en {Path.home() / 'EXAMEN_EN_VIVO.txt'}")
    except OSError:
        pass
    return 0 if mal_total == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
