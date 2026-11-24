"""
ARKANI BRIDGE v2.0 (Fase 2)
===========================
Enrutador del chat. Cambios frente a v1.3:
  - 'autoprograma:' / 'crea funcion' / 'evoluciona' -> TALLER (codigo + pruebas en
    Docker + tu aprobacion). Ya no usa nexus_brain (escribia fn_*.py sin probar).
  - Conversacion normal -> CEREBRO (qwen3 con herramientas: memoria fractal,
    leer/listar archivos, NEXUS-RAD y habilidades aprobadas).
  - Comandos clasicos del engine (vm:, crea:, aprende internet:, auditar:,
    olvida:) siguen yendo al engine.
  - 'paciente' ya NO dispara la lista de pacientes (preguntas medicas normales
    como "paciente con nodulo..." caian ahi). Solo 'worklist' o 'lista de pacientes'.
  - El agente con bash solo con el prefijo explicito 'agente:'.
Si el cerebro falla, se usa el engine clasico: el chat nunca se queda mudo.
"""
import os
import re
import sys
from pathlib import Path

import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from arkani_salida import orden_olvidar as _orden_olvidar, salida_segura as _salida_segura      # FASE0

try:
    from nexus_evolve import NexusEvolve
    evolve = NexusEvolve()
    EVOLVE_DISPONIBLE = True
except Exception:
    EVOLVE_DISPONIBLE = False

NEXUS_RAD_URL = "http://127.0.0.1:8090"

KEYWORDS_TALLER = [
    'autoprograma', 'evoluciona', 'escribe codigo', 'escribe código',
    'crea funcion', 'crea función', 'genera modulo', 'genera módulo', 'programa:',
]
KEYWORDS_EVOLVE = [
    'autocuracion', 'autocuración', 'repara errores', 'escanea errores',
    'ciclo autocuracion', 'ciclo autocuración', 'auto-curacion', 'escanear archivos',
]
KEYWORDS_RAD = ['worklist', 'lista de pacientes', 'estudios pendientes']
KEYWORDS_LISTAR = [
    'lista los archivos', 'lista tus archivos', 'lista archivos',
    'muestra los archivos', 'muestra tus archivos',
    'que archivos tienes', 'qué archivos tienes', 'ver tus archivos', 'ver mis archivos',
    'muestrame los archivos', 'muéstrame los archivos', 'muestrame tus archivos',
    'muéstrame tus archivos', 'muestrame todos los archivos',
    'muéstrame todos los archivos', 'archivos que usas', 'archivos que uses',
    'que archivos usas', 'qué archivos usas',
]
MODOS_ENGINE = {"VM", "AGENTE", "INTERNET", "CREAR", "AUDITAR", "OLVIDA", "EVOLUCION"}


def decidir_modo(pregunta):
    p = pregunta.lower().strip()
    if p.startswith("agente:"):
        return "AGENTE"
    if p.startswith(("modifica:", "edita:", "modificar:", "editar:")):
        return "CAMBIO"
    if re.fullmatch(r"sobre el m[oó]dulo [\w\-]+:?\s*", p):
        return "VACIO"
    if any(k in p for k in KEYWORDS_LISTAR):
        return "LISTAR"
    if any(k in p for k in KEYWORDS_EVOLVE):
        return "EVOLVE"
    if any(k in p for k in KEYWORDS_TALLER):
        return "TALLER"
    if any(k in p for k in KEYWORDS_RAD):
        return "RAD"
    return "CORE"


def _consultar_nexus_rad(pregunta):
    try:
        from arkani_habilidades import consultar_nexus_rad
        tipo = "worklist" if ("worklist" in pregunta.lower()
                              or "pendientes" in pregunta.lower()) else "pacientes"
        return consultar_nexus_rad(tipo)
    except Exception as e:
        return f"Error consultando NEXUS-RAD: {e}"


def _taller(pregunta):
    pedido = pregunta.split(':', 1)[1].strip() if ':' in pregunta else pregunta.strip()
    if len(pedido) < 10:
        return ("Describe que quieres que programe. Ejemplo:\n"
                "autoprograma: funcion que calcule el indice cardiotoracico a partir "
                "del diametro cardiaco y toracico en mm")
    try:
        from arkani_taller import taller
    except Exception as e:
        return f"El taller no esta disponible: {e}"
    r = taller(pedido)
    if r.get("error"):
        return f"❌ Taller: {r['error']}"
    nombre = Path(r["carpeta"]).name if r.get("carpeta") else "?"
    n = len(r.get("historial", []))
    if not r["ok"]:
        return (f"❌ El taller no logro que las pruebas pasaran en {n} intentos.\n"
                f"Ultimo intento guardado: taller/propuestas/{nombre}\n"
                f"Revisalo en EDITOR → Taller, o reformula el pedido con mas detalle.")
    aviso = ("\n⚠ Las pruebas se modificaron durante la correccion: revisalas con cuidado."
             if any(h.get("pruebas_cambiaron") for h in r["historial"]) else "")
    modulo = r["propuesta"]["modulo"]
    return (f"🛠️ Propuesta lista en {n} intento(s): **{r['propuesta']['nombre']}**{aviso}\n\n"
            f"```python\n{modulo[:1800]}\n```\n"
            f"Revisa codigo y pruebas en EDITOR → Taller y apruebala ahi.\n"
            f"(terminal: python3 arkani_taller.py --aprobar {nombre})")


def _cambio(pregunta):
    cuerpo = pregunta.split(':', 1)[1].strip()
    m = re.match(r"([\w\-./]+\.\w+)\s*[—–\-:,]*\s*(.*)", cuerpo, re.S)
    if not m or len(m.group(2).strip()) < 8:
        return ("Formato: modifica: <archivo> — <que cambiar>\n"
                "Ejemplo: modifica: arkani_finetune_v2.py — actualizalo para qwen3 en la GPU RX 9060 XT")
    try:
        from arkani_taller import proponer_cambio
    except Exception as e:
        return f"El taller no esta disponible: {e}"
    r = proponer_cambio(m.group(1), m.group(2).strip())
    if r.get("error"):
        return f"❌ {r['error']}"
    avisos = "".join(f"\n⚠ {a}" for a in r["avisos"])
    return (f"🛠️ Propuesta de cambio para **{Path(r['archivo']).name}**: {r['resumen']} "
            f"(+{r['agregadas']} / -{r['quitadas']} lineas){avisos}\n\n"
            f"```diff\n{r['diff'][:3000]}\n```\n"
            f"No se ha tocado el archivo. Revisalo y aplicalo en EDITOR → Propuestas "
            f"(terminal: python3 arkani_taller.py --aprobar-cambio {r['carpeta']})")


def _listar(pregunta):
    from arkani_habilidades import listar_archivos
    carpeta = "NEXUS-LANG"
    for palabra in pregunta.lower().replace(",", " ").split():
        cand = f"NEXUS-LANG/{palabra}"
        from arkani_habilidades import NEXUS_DIR
        if (NEXUS_DIR / cand).is_dir():
            carpeta = cand
            break
    return listar_archivos(carpeta)


_OLVIDAR = re.compile(r"^\s*(olvidar|olvida|olv[ií]date de|desaprender|desaprende)\s*:?\s*(.*)$", re.I | re.S)


def _olvidar(tema, engine):
    """Olvidar de verdad: conversaciones, hechos del engine y conocimiento aprendido."""
    t = tema.strip().strip('"').strip()
    if t.lower() not in ("conversaciones", "todo memoria"):
        t = re.sub(r"^((la|el|lo|las|los)\s+|de\s+|sobre\s+|conversaci[oó]n(es)?\s+(de\s+|sobre\s+)?)+", "", t,
                   flags=re.I).strip()
    if not t:
        return "¿Qué quieres que olvide? Ejemplo: olvida: IMSS   ·   olvida: conversaciones"
    if t.lower() in ("conversaciones", "todo memoria"):
        return engine.chat(f"olvida: {t}") if engine else "Engine no disponible"
    partes = []
    try:
        from arkani_conversaciones import desaprender
        n = desaprender(engine, tema=t) if engine else 0
        partes.append(f"🧹 Quité {n} conocimiento(s) verificado(s) sobre «{t}» de la memoria fractal.")
    except Exception as e:
        partes.append(f"(no pude revisar la memoria verificada: {e})")
    try:
        if engine:
            r = engine.chat(f"olvida: {t}")
            if r and not r.lower().startswith("no encontr"):
                partes.append(r)
    except Exception:
        pass
    partes.append("Ojo: si es información pública, puedo volver a encontrarla en internet si me lo preguntas.")
    return "\n".join(p for p in partes if p)


def procesar(pregunta, engine=None, sesion=None):
    _apr = re.match(r"^\s*aprend(?:er|e)\s*:\s*(\S.*?)\s*$", pregunta or "", re.I | re.S)   # APRENDER_V1
    if _apr:
        from arkani_aprender import aprender_archivo
        return aprender_archivo(_apr.group(1), engine)
    try:                                                   # CONSCIENCIA_V1: ver carpetas y leer archivos sin pasar por el modelo
        import arkani_consciencia as _CONSC
        _r = _CONSC.atajo(pregunta)
        if _r:
            _CONSC.registrar(pregunta, _r, sesion, via="atajo")
            return _r
    except Exception as _e:
        print(f"[CONSCIENCIA] atajo fallo: {_e}")
    tema = _orden_olvidar(pregunta)          # FASE0: solo "olvida: X" u "olvida de la memoria X"
    if tema is not None:
        return _olvidar(tema, engine)
    modo = decidir_modo(pregunta)

    if modo == "LISTAR":
        try:
            return _listar(pregunta)
        except Exception as e:
            return f"Error listando archivos: {e}"

    if modo == "TALLER":
        return _taller(pregunta)

    if modo == "CAMBIO":
        return _cambio(pregunta)

    if modo == "VACIO":
        return "¿Qué quieres saber o hacer con ese módulo? Escribe tu pregunta después de los dos puntos."

    if modo == "EVOLVE" and EVOLVE_DISPONIBLE:
        try:
            if 'escane' in pregunta.lower():
                r = evolve.escanear_autogen()
                return f"Escaneo de autogen/: {len(r['ok'])} OK, {len(r['errores'])} con errores"
            return evolve.ciclo_autocuracion()
        except Exception as e:
            return f"Error evolve: {e}"

    if modo == "AGENTE":
        try:
            from arkani_agent import correr_agente
            return correr_agente(pregunta.split(':', 1)[1].strip())
        except Exception as e:
            return f"Error agente: {e}"

    if modo == "RAD":
        return _consultar_nexus_rad(pregunta)

    # CORE: comandos clasicos -> engine; conversacion -> cerebro con herramientas
    if engine is not None:
        try:
            if engine._decidir_modo(pregunta) in MODOS_ENGINE:
                return engine.chat(pregunta)
        except Exception:
            pass
    try:
        from arkani_cerebro import responder
        return responder(pregunta, engine=engine, sesion=sesion)      # FASE0
    except Exception as e:
        print(f"[BRIDGE] cerebro fallo ({e}); uso engine clasico")
        try:
            return _salida_segura(engine.chat(pregunta)) if engine else "Engine no disponible"      # FASE0
        except Exception as e2:
            return f"Error core: {e2}"


def estado_bridge():
    try:
        r = requests.get(f"{NEXUS_RAD_URL}/pacientes/", timeout=2)
        rad_ok = r.status_code == 200
    except Exception:
        rad_ok = False
    try:
        from arkani_habilidades import contar_habilidades
        n_hab = contar_habilidades()
    except Exception:
        n_hab = 0
    return {"bridge": "ONLINE", "version": "2.1", "nexus_rad": rad_ok,
            "evolve": EVOLVE_DISPONIBLE, "habilidades": n_hab}


if __name__ == "__main__":
    print("Bridge v2.0", estado_bridge())
    for q in ["autoprograma: indice cardiotoracico", "muestrame los archivos",
              "paciente con nodulo de 8 mm, que dice fleischner?", "worklist",
              "agente: lista mis scripts", "volumen de 23 x 18 x 15 mm"]:
        print(f"  {decidir_modo(q):7} <- {q}")
