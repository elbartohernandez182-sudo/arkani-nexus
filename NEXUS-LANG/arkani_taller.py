#!/usr/bin/env python3
"""
arkani_taller.py — Taller de Autoprogramacion (Fase 1)
======================================================
Protocolo Wardenclyffe — ARKANI NEXUS

Ciclo:
  1. PEDIDO     el Constructor describe lo que quiere (en espanol)
  2. SPAWN      qwen3 escribe el MODULO y sus PRUEBAS (consulta la memoria fractal)
  3. SANDBOX    se ejecutan las pruebas en Docker aislado:
                sin red, sin acceso a tus archivos, 512MB RAM, 1 CPU, 30 s,
                usuario sin privilegios, sistema de archivos de solo lectura
  4. EVOLVE     si falla, qwen3 lee el error y corrige (hasta 4 intentos)
  5. PROPUESTA  queda en taller/propuestas/ con codigo, pruebas e informe
  6. APROBAR    solo el Constructor: se copia a habilidades/ y se hace commit

Regla de seguridad (Fase 1): el taller SOLO crea modulos nuevos.
Nunca edita arkani_engine.py, arkani_web.py ni ningun archivo del nucleo.

USO:
  python3 arkani_taller.py "calcula el volumen elipsoidal de una lesion con 3 diametros en mm, resultado en cc"
  python3 arkani_taller.py --lista
  python3 arkani_taller.py --ver 20260923_2230_volumen_lesion
  python3 arkani_taller.py --aprobar 20260923_2230_volumen_lesion
  python3 arkani_taller.py --construir-imagen     # sandbox con numpy/pydicom/pillow (una vez)

Desde Python (para el EDITOR web, Fase 3):
  from arkani_taller import taller
  resultado = taller("pedido...", aviso=lambda evento, datos: print(evento, datos))
"""

import os
import re
import sys
import ast
import json
import time
import shutil
import argparse
import tempfile
import subprocess
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    import requests
except ImportError:
    print("[ERROR] Falta requests:  pip install requests")
    sys.exit(1)


# ─────────────────────────────────────────────────────────────────────────────
# CONFIGURACION
# ─────────────────────────────────────────────────────────────────────────────

def _detectar_nexus() -> Path:
    if os.environ.get("ARKANI_DIR"):
        return Path(os.environ["ARKANI_DIR"]).expanduser()
    for c in (Path("/opt/arkani/NEXUS"), Path.home() / "NEXUS"):
        if c.exists():
            return c
    return Path.home() / "NEXUS"


NEXUS_DIR       = _detectar_nexus()
LANG_DIR        = NEXUS_DIR / "NEXUS-LANG"
TALLER_DIR      = LANG_DIR / "taller"
PROPUESTAS_DIR  = TALLER_DIR / "propuestas"
HABILIDADES_DIR = LANG_DIR / "habilidades"

OLLAMA          = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
MODELO          = os.environ.get("ARKANI_MODELO_TALLER", "qwen3:14b")
MAX_INTENTOS    = 4
TIMEOUT_LLM     = 300
TIMEOUT_SANDBOX = int(os.environ.get("ARKANI_SANDBOX_TIEMPO", "30"))
SANDBOX_MEMORIA = os.environ.get("ARKANI_SANDBOX_MEMORIA", "512m")

IMAGEN_BASE     = "python:3.12-slim"
IMAGEN_ARKANI   = "arkani-sandbox:latest"
LIBS_ARKANI     = ["numpy", "pydicom", "pillow", "pytest"]

# Archivos que el taller jamas debe crear ni sobrescribir
NUCLEO = {"arkani_engine.py", "arkani_web.py", "arkani_bridge.py", "arkani_tools.py",
          "arkani_agent.py", "digestion_fractal.py", "fractal_lang.py", "arkani_taller.py",
          "nexus_brain.py", "nexus_evolve.py", "arkani_core.py"}


# ─────────────────────────────────────────────────────────────────────────────
# SANDBOX DOCKER
# ─────────────────────────────────────────────────────────────────────────────

_RUNNER = r'''
import sys, json, importlib, traceback, re, io, contextlib
sys.path.insert(0, "/work")
try:
    import pytest
except ImportError:
    pytest = None

if pytest is not None:
    # pytest muestra los VALORES reales de cada assert que falla
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        codigo = pytest.main(["-q", "--tb=short", "-p", "no:cacheprovider",
                              "-o", "console_output_style=classic", "/work/test_modulo.py"])
    salida = buf.getvalue()
    def n(p):
        m = re.search(r"(\d+) " + p, salida)
        return int(m.group(1)) if m else 0
    res = {"modo": "pytest", "codigo": int(codigo), "salida": salida[-3500:],
           "n_pasaron": n("passed"), "n_fallaron": n("failed") + n("error")}
    print("##RESULTADO##" + json.dumps(res)); sys.exit(0)

res = {"pasaron": [], "fallaron": [], "error_import": None}
try:
    t = importlib.import_module("test_modulo")
except BaseException:
    res["error_import"] = traceback.format_exc(limit=6)[-1500:]
    print("##RESULTADO##" + json.dumps(res)); sys.exit(0)
for nombre in sorted(dir(t)):
    f = getattr(t, nombre)
    if nombre.startswith("test_") and callable(f):
        try:
            f(); res["pasaron"].append(nombre)
        except BaseException:
            res["fallaron"].append({"test": nombre, "error": traceback.format_exc(limit=4)[-900:]})
print("##RESULTADO##" + json.dumps(res))
'''


def _imagen_existe(imagen: str) -> bool:
    try:
        r = subprocess.run(["docker", "image", "inspect", imagen],
                           capture_output=True, text=True, timeout=20)
        return r.returncode == 0
    except Exception:
        return False


def imagen_sandbox() -> str:
    if os.environ.get("ARKANI_SANDBOX_IMAGEN"):
        return os.environ["ARKANI_SANDBOX_IMAGEN"]
    return IMAGEN_ARKANI if _imagen_existe(IMAGEN_ARKANI) else IMAGEN_BASE


def construir_imagen() -> bool:
    """Crea arkani-sandbox:latest = python:3.12-slim + numpy/pydicom/pillow."""
    dockerfile = (f"FROM {IMAGEN_BASE}\n"
                  f"RUN pip install --no-cache-dir {' '.join(LIBS_ARKANI)}\n")
    with tempfile.TemporaryDirectory() as d:
        Path(d, "Dockerfile").write_text(dockerfile)
        print(f"Construyendo {IMAGEN_ARKANI} ({', '.join(LIBS_ARKANI)})...")
        r = subprocess.run(["docker", "build", "-t", IMAGEN_ARKANI, d])
    return r.returncode == 0


def ejecutar_en_sandbox(modulo: str, pruebas: str) -> dict:
    """Corre las pruebas en un contenedor desechable y aislado."""
    work = Path(tempfile.mkdtemp(prefix="arkani_taller_"))
    nombre_cont = f"arkani_taller_{os.getpid()}_{int(time.time() * 1000)}"
    try:
        (work / "modulo.py").write_text(modulo, encoding="utf-8")
        (work / "test_modulo.py").write_text(pruebas, encoding="utf-8")
        (work / "_runner.py").write_text(_RUNNER, encoding="utf-8")
        os.chmod(work, 0o755)
        for f in work.iterdir():
            os.chmod(f, 0o644)

        cmd = ["docker", "run", "--rm", "--name", nombre_cont,
               "--network", "none",               # sin internet
               "--memory", SANDBOX_MEMORIA, "--cpus", "1", "--pids-limit", "64",
               "--read-only", "--tmpfs", "/tmp:size=64m",
               "--security-opt", "no-new-privileges",
               "--user", "65534:65534",            # usuario 'nobody'
               "-e", "PYTHONDONTWRITEBYTECODE=1",
               "-v", f"{work}:/work:ro", "-w", "/tmp",
               imagen_sandbox(), "python", "/work/_runner.py"]
        t0 = time.time()
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=TIMEOUT_SANDBOX)
        except subprocess.TimeoutExpired:
            subprocess.run(["docker", "kill", nombre_cont], capture_output=True)
            return {"ok": False, "timeout": True, "segundos": TIMEOUT_SANDBOX,
                    "resumen": f"TIMEOUT: las pruebas tardaron mas de {TIMEOUT_SANDBOX}s "
                               f"(¿bucle infinito o calculo demasiado pesado?)"}
        seg = round(time.time() - t0, 1)
        salida = r.stdout or ""
        if "##RESULTADO##" not in salida:
            return {"ok": False, "segundos": seg,
                    "resumen": "El sandbox no devolvio resultado.\n" + (r.stderr or salida)[-1500:]}
        res = json.loads(salida.split("##RESULTADO##", 1)[1].strip().splitlines()[0])
        res["segundos"] = seg
        if res.get("modo") == "pytest":
            res["ok"] = res["codigo"] == 0
            if res["codigo"] == 5:
                res["resumen"] = "No se encontro ninguna funcion test_ en las pruebas."
            else:
                texto = res["salida"]
                corte = texto.find("FAILURES")
                if corte == -1:
                    corte = texto.find("ERRORS")
                detalle = texto[corte:] if corte != -1 else texto
                res["resumen"] = (f"Pasaron {res['n_pasaron']}, fallaron {res['n_fallaron']}.\n"
                                  + ("" if res["ok"] else detalle[-2500:]))
            return res
        res["stdout"] = salida.split("##RESULTADO##", 1)[0][-1000:]
        if res["error_import"]:
            res["ok"] = False
            res["resumen"] = "ERROR al importar el modulo o las pruebas:\n" + res["error_import"]
        elif not res["pasaron"] and not res["fallaron"]:
            res["ok"] = False
            res["resumen"] = "No se encontro ninguna funcion test_ en las pruebas."
        else:
            res["ok"] = not res["fallaron"]
            partes = [f"Pasaron {len(res['pasaron'])}, fallaron {len(res['fallaron'])}."]
            for f in res["fallaron"][:4]:
                partes.append(f"--- {f['test']} ---\n{f['error']}")
            res["resumen"] = "\n".join(partes)
        return res
    finally:
        shutil.rmtree(work, ignore_errors=True)


# ─────────────────────────────────────────────────────────────────────────────
# MODELO
# ─────────────────────────────────────────────────────────────────────────────

def _libs_disponibles() -> str:
    if imagen_sandbox() == IMAGEN_ARKANI:
        return "biblioteca estandar de Python 3.12 + " + ", ".join(LIBS_ARKANI)
    return "SOLO la biblioteca estandar de Python 3.12 (NO hay numpy, pydicom ni otras)"


def _sistema() -> str:
    return f"""Eres el programador del Taller de ARKANI. Escribes modulos Python pequenos,
correctos y probados. Responde EXACTAMENTE con este formato y nada mas:

NOMBRE: nombre_en_snake_case
### MODULO
```python
(codigo del modulo)
```
### PRUEBAS
```python
from modulo import *

def test_algo():
    assert ...
```

REGLAS:
- Librerias disponibles: {_libs_disponibles()}.
- El modulo se guarda como modulo.py; las pruebas importan "from modulo import *".
- Sin input(), sin internet, sin leer ni escribir archivos (salvo en /tmp).
- Nada se ejecuta al importar: nada de print() ni codigo suelto fuera de funciones
  (puedes usar if __name__ == "__main__":).
- Funciones con type hints y docstring en espanol.
- Valida entradas invalidas con ValueError y un mensaje claro en espanol.
- Minimo 3 funciones test_ con assert que comprueben RESULTADOS CONCRETOS:
  un caso normal, un caso borde y un caso de error (usa try/except para ValueError).
- Para decimales compara con tolerancia: abs(a - b) < 1e-6 o round().
- MUY IMPORTANTE: en las pruebas escribe el VALOR ESPERADO como una expresion
  con su calculo y unidades en un comentario, NO como un numero que calculaste
  de memoria. Ejemplo:
      esperado = 10 * 10 * 10 * math.pi / 6 / 1000   # mm3 -> cm3 (1 cm3 = 1000 mm3)
      assert abs(calcular(10, 10, 10) - esperado) < 1e-6
"""


def llamar_modelo(mensajes: list, temperatura: float = 0.3, pensar: bool = False) -> str:
    """pensar=True activa el razonamiento de qwen3 (mas lento, mejor para
    encontrar errores de calculo). Se usa en los intentos de correccion."""
    payload = {"model": MODELO, "messages": mensajes, "stream": False, "think": pensar,
               "options": {"temperature": temperatura,
                           "num_predict": 9000 if pensar else 3000, "num_ctx": 16384}}
    r = requests.post(f"{OLLAMA}/api/chat", json=payload, timeout=TIMEOUT_LLM)
    if r.status_code == 400 and "think" in r.text.lower():
        payload.pop("think")
        r = requests.post(f"{OLLAMA}/api/chat", json=payload, timeout=TIMEOUT_LLM)
    r.raise_for_status()
    texto = r.json().get("message", {}).get("content", "")
    return re.sub(r"<think>.*?</think>", "", texto, flags=re.S).strip()


def extraer_propuesta(texto: str) -> dict:
    """Separa NOMBRE, MODULO y PRUEBAS de la respuesta del modelo."""
    m_nombre = re.search(r"NOMBRE\s*:\s*`?([A-Za-z_][A-Za-z0-9_]*)", texto)
    bloques = re.findall(r"```(?:python|py)?\s*\n(.*?)```", texto, re.S)
    m_mod = re.search(r"#+\s*MODULO\s*```(?:python|py)?\s*\n(.*?)```", texto, re.S | re.I)
    m_pru = re.search(r"#+\s*PRUEBAS\s*```(?:python|py)?\s*\n(.*?)```", texto, re.S | re.I)
    modulo = m_mod.group(1) if m_mod else (bloques[0] if len(bloques) >= 1 else "")
    pruebas = m_pru.group(1) if m_pru else (bloques[1] if len(bloques) >= 2 else "")
    if not modulo.strip() or not pruebas.strip():
        raise ValueError("no encontre los bloques ### MODULO y ### PRUEBAS con ```python")
    nombre = (m_nombre.group(1) if m_nombre else "habilidad").lower()[:48]
    if f"{nombre}.py" in NUCLEO:
        nombre = f"hab_{nombre}"
    return {"nombre": nombre, "modulo": modulo.strip() + "\n", "pruebas": pruebas.strip() + "\n"}


def _revisar_sintaxis(prop: dict) -> str:
    errores = []
    for parte in ("modulo", "pruebas"):
        try:
            ast.parse(prop[parte])
        except SyntaxError as e:
            errores.append(f"SyntaxError en {parte.upper()} linea {e.lineno}: {e.msg}")
    n_tests = len(re.findall(r"^def test_\w+\s*\(", prop["pruebas"], re.M))
    if n_tests < 3:
        errores.append(f"Se requieren al menos 3 funciones test_ (hay {n_tests}).")
    return "\n".join(errores)


def _contexto_memoria(pedido: str) -> str:
    """Busca en la memoria fractal material de referencia (si existe)."""
    try:
        from digestion_fractal import buscar
        refs = [r for r in buscar(pedido, n=3) if r["similitud"] >= 0.45]
    except Exception:
        return ""
    if not refs:
        return ""
    partes = [f"[{r['fuente']}]\n{r['texto'][:700]}" for r in refs]
    return ("\n\nREFERENCIA de la memoria de ARKANI (usala solo si es relevante):\n"
            + "\n\n".join(partes))


# ─────────────────────────────────────────────────────────────────────────────
# CICLO DEL TALLER
# ─────────────────────────────────────────────────────────────────────────────

def _firma_error(resumen: str) -> str:
    """Huella de un fallo: nombres de pruebas + lineas de assert (sin rutas)."""
    lineas = re.findall(r"(test_\w+|assert .{0,120})", resumen or "")
    return "|".join(sorted(set(lineas)))


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9_]+", "_", s.lower()).strip("_")[:40] or "habilidad"


def taller(pedido: str, aviso=None, max_intentos: int = MAX_INTENTOS) -> dict:
    """Ejecuta el ciclo completo. 'aviso(evento, datos)' reporta el progreso."""
    avisar = aviso or (lambda e, d: None)
    t_inicio = time.time()
    mensajes = [{"role": "system", "content": _sistema()},
                {"role": "user", "content": f"PEDIDO DEL CONSTRUCTOR:\n{pedido}"
                                            f"{_contexto_memoria(pedido)}"}]
    historial, prop, pruebas_originales = [], None, None

    for intento in range(1, max_intentos + 1):
        avisar("generando", {"intento": intento, "pensando": intento > 1})
        try:
            respuesta = llamar_modelo(mensajes, temperatura=0.3 if intento == 1 else 0.5,
                                      pensar=intento > 1)
        except requests.RequestException as e:
            return {"ok": False, "error": f"Ollama no responde: {e}", "historial": historial}
        mensajes.append({"role": "assistant", "content": respuesta})

        try:
            prop = extraer_propuesta(respuesta)
            problema = _revisar_sintaxis(prop)
        except ValueError as e:
            prop, problema = None, str(e)

        if problema:
            resultado = {"ok": False, "resumen": problema}
        else:
            if pruebas_originales is None:
                pruebas_originales = prop["pruebas"]
            avisar("probando", {"intento": intento, "nombre": prop["nombre"]})
            resultado = ejecutar_en_sandbox(prop["modulo"], prop["pruebas"])

        historial.append({"intento": intento, "ok": resultado["ok"],
                          "resumen": resultado["resumen"][:1500],
                          "pruebas_cambiaron": bool(prop and pruebas_originales
                                                    and prop["pruebas"] != pruebas_originales)})
        avisar("resultado", {"intento": intento, "ok": resultado["ok"],
                             "resumen": resultado["resumen"][:600]})
        if resultado["ok"]:
            break
        repetido = (len(historial) >= 2 and not historial[-2]["ok"]
                    and _firma_error(historial[-2]["resumen"]) == _firma_error(resultado["resumen"]))
        pista = ("\n\nATENCION: es el MISMO error que en el intento anterior. Tu correccion no "
                 "sirvio. Es muy probable que el VALOR ESPERADO de la prueba este mal calculado "
                 "(revisa conversiones de unidades y potencias de 10)." if repetido else "")
        mensajes.append({"role": "user", "content":
            f"Tu intento fallo. Resultado:\n{resultado['resumen'][:2500]}{pista}\n\n"
            f"ANTES de corregir, recalcula a mano, paso a paso y con unidades, el valor que "
            f"deberia dar cada prueba que fallo, y comparalo con lo que devolvio el modulo. "
            f"Con ese calculo decide quien esta mal: el MODULO o la PRUEBA.\n"
            f"Luego responde con el formato completo (NOMBRE, MODULO, PRUEBAS). Si cambias una "
            f"prueba, agrega una linea 'MOTIVO: ...' con el calculo que lo justifica."})

    ok = bool(historial and historial[-1]["ok"])
    carpeta = _guardar_propuesta(pedido, prop, historial, ok, round(time.time() - t_inicio, 1))
    avisar("fin", {"ok": ok, "carpeta": str(carpeta) if carpeta else None})
    return {"ok": ok, "propuesta": prop, "historial": historial,
            "carpeta": str(carpeta) if carpeta else None}


def _guardar_propuesta(pedido, prop, historial, ok, segundos):
    if not prop:
        return None
    PROPUESTAS_DIR.mkdir(parents=True, exist_ok=True)
    carpeta = PROPUESTAS_DIR / f"{datetime.now():%Y%m%d_%H%M}_{_slug(prop['nombre'])}"
    carpeta.mkdir(exist_ok=True)
    (carpeta / "modulo.py").write_text(prop["modulo"], encoding="utf-8")
    (carpeta / "test_modulo.py").write_text(prop["pruebas"], encoding="utf-8")
    cambio_pruebas = any(h["pruebas_cambiaron"] for h in historial)
    info = {"pedido": pedido, "nombre": prop["nombre"], "ok": ok, "segundos": segundos,
            "intentos": len(historial), "modelo": MODELO, "imagen": imagen_sandbox(),
            "pruebas_modificadas_durante_correccion": cambio_pruebas,
            "estado": "PASO_PRUEBAS" if ok else "FALLO", "aprobada": False,
            "fecha": datetime.now().isoformat(timespec="seconds"), "historial": historial}
    (carpeta / "informe.json").write_text(json.dumps(info, indent=2, ensure_ascii=False),
                                          encoding="utf-8")
    return carpeta


def aprobar(nombre_carpeta: str) -> str:
    """Solo el Constructor: pasa la propuesta a habilidades/ y hace commit."""
    carpeta = PROPUESTAS_DIR / nombre_carpeta
    info_path = carpeta / "informe.json"
    if not info_path.exists():
        return f"No existe la propuesta: {nombre_carpeta}"
    info = json.loads(info_path.read_text(encoding="utf-8"))
    if not info["ok"]:
        return "Esta propuesta NO paso sus pruebas; no se puede aprobar."
    HABILIDADES_DIR.mkdir(parents=True, exist_ok=True)
    (HABILIDADES_DIR / "tests").mkdir(exist_ok=True)
    destino = HABILIDADES_DIR / f"{_slug(info['nombre'])}.py"
    if destino.name in NUCLEO:
        return "Nombre reservado del nucleo; renombra la habilidad."
    if destino.exists():
        return f"Ya existe {destino.name}. Borra o renombra la anterior antes de aprobar."
    cabecera = (f'"""\nHabilidad: {info["nombre"]}\nPedido: {info["pedido"]}\n'
                f'Generada por el Taller ARKANI ({info["modelo"]}) y aprobada por el Constructor.\n'
                f'Fecha: {datetime.now():%Y-%m-%d %H:%M}\n"""\n\n')
    destino.write_text(cabecera + (carpeta / "modulo.py").read_text(encoding="utf-8"),
                       encoding="utf-8")
    pruebas = (carpeta / "test_modulo.py").read_text(encoding="utf-8").replace(
        "from modulo import", f"from habilidades.{destino.stem} import")
    (HABILIDADES_DIR / "tests" / f"test_{destino.stem}.py").write_text(pruebas, encoding="utf-8")
    info["aprobada"] = True
    info["destino"] = str(destino)
    info_path.write_text(json.dumps(info, indent=2, ensure_ascii=False), encoding="utf-8")

    msg = f"✅ Aprobada: {destino.relative_to(LANG_DIR)}"
    try:
        subprocess.run(["git", "add", str(destino), str(HABILIDADES_DIR / "tests")],
                       cwd=NEXUS_DIR, capture_output=True, check=True)
        subprocess.run(["git", "commit", "-m", f"Habilidad aprobada: {destino.stem}"],
                       cwd=NEXUS_DIR, capture_output=True, check=True)
        msg += "  (commit hecho; se revierte con git revert)"
    except Exception as e:
        msg += f"  (sin commit: {e})"
    return msg


def listar() -> list:
    if not PROPUESTAS_DIR.exists():
        return []
    salida = []
    for c in sorted(PROPUESTAS_DIR.iterdir(), reverse=True):
        try:
            i = json.loads((c / "informe.json").read_text(encoding="utf-8"))
            salida.append((c.name, i))
        except Exception:
            pass
    return salida


# ─────────────────────────────────────────────────────────────────────────────
# TALLER DE CAMBIOS (Fase 5): modificar archivos EXISTENTES con aprobacion
# ─────────────────────────────────────────────────────────────────────────────
# Arkani propone la version nueva de un archivo; se valida la sintaxis, se
# calcula la diferencia linea por linea y se guarda como PROPUESTA DE CAMBIO.
# Nada se escribe en el archivo real hasta que el Constructor aprueba; al
# aprobar se respalda el original y se hace commit en git (reversible).
# Los archivos del NUCLEO quedan bloqueados (se editan a mano o conmigo).

import difflib

CAMBIOS_DIR = TALLER_DIR / "cambios"
EXT_EDITABLES = {".py", ".md", ".txt", ".json", ".sh", ".html", ".css", ".js", ".yaml", ".yml"}
MAX_BYTES_EDITABLE = 60_000   # ~19k tokens de entrada; la respuesta solo trae los fragmentos


def _resolver_archivo(nombre: str) -> Path:
    """Busca el archivo por nombre dentro de NEXUS (sin salirse de ahi)."""
    cand = Path(nombre)
    if cand.is_absolute() and cand.exists():
        ruta = cand.resolve()
    else:
        ruta = None
        for raiz in (LANG_DIR, NEXUS_DIR):
            for p in raiz.rglob(Path(nombre).name):
                if not any(x in p.parts for x in ("venv", ".git", "respaldo_v5", "respaldo_fase1",
                                                  "respaldo_fase3", "legado", "cambios", "propuestas")):
                    ruta = p.resolve()
                    break
            if ruta:
                break
    if not ruta or not ruta.is_file():
        raise ValueError(f"No encontre el archivo '{nombre}' dentro de NEXUS.")
    if not str(ruta).startswith(str(NEXUS_DIR.resolve())):
        raise ValueError("Solo se pueden modificar archivos dentro de NEXUS.")
    if ruta.name in NUCLEO:
        raise ValueError(f"{ruta.name} es parte del NUCLEO de Arkani: no se modifica desde el taller.")
    if ruta.suffix.lower() not in EXT_EDITABLES:
        raise ValueError(f"Tipo de archivo no editable desde el taller: {ruta.suffix}")
    if ruta.stat().st_size > MAX_BYTES_EDITABLE:
        raise ValueError(f"{ruta.name} es muy grande para el contexto de qwen3 "
                         f"({ruta.stat().st_size // 1024} KB > {MAX_BYTES_EDITABLE // 1024} KB).")
    return ruta


def _contexto_sistema() -> str:
    try:
        from arkani_habilidades import estado_sistema
        return "\n\nESTADO REAL DEL SISTEMA (por si el cambio depende del hardware o del modelo):\n" \
               + estado_sistema()
    except Exception:
        return ""


# Marcadores en su PROPIA linea y exactos (7 caracteres), como los de git: asi no
# chocan con lineas decorativas del archivo como "=====...=====" dentro de un docstring.
_BLOQUE_SR = re.compile(r"^<<<<<<< ?BUSCAR[ \t]*\n(.*?)\n^=======[ \t]*\n(.*?)\n?^>>>>>>> ?REEMPLAZAR[ \t]*$",
                        re.S | re.M)


def _aplicar_bloques(original: str, bloques: list) -> tuple:
    """Aplica bloques BUSCAR/REEMPLAZAR. Devuelve (texto_nuevo, error|None).
    Cada BUSCAR debe aparecer exactamente una vez (exacto, o ignorando espacios
    al final de linea)."""
    texto = original
    for n, (buscar, reemplazar) in enumerate(bloques, 1):
        if not buscar.strip():
            return None, f"el bloque {n} tiene BUSCAR vacio"
        veces = texto.count(buscar)
        if veces == 1:
            texto = texto.replace(buscar, reemplazar, 1)
            continue
        if veces > 1:
            return None, f"el texto del bloque {n} aparece {veces} veces; incluye mas lineas para que sea unico"
        # tolerancia: comparar lineas sin espacios finales
        lin_t = texto.split("\n")
        lin_b = [l.rstrip() for l in buscar.split("\n")]
        hallados = [i for i in range(len(lin_t) - len(lin_b) + 1)
                    if [l.rstrip() for l in lin_t[i:i + len(lin_b)]] == lin_b]
        if len(hallados) != 1:
            primera = buscar.strip().splitlines()[0][:80]
            return None, (f"el bloque {n} no coincide con el archivo (empieza con: {primera!r}). "
                          f"Copia las lineas EXACTAS del archivo actual en BUSCAR")
        i = hallados[0]
        texto = "\n".join(lin_t[:i] + reemplazar.split("\n") + lin_t[i + len(lin_b):])
    return texto, None


def proponer_cambio(nombre_archivo: str, instruccion: str, aviso=None) -> dict:
    """Arkani propone SOLO los fragmentos que cambian (bloques BUSCAR/REEMPLAZAR):
    funciona con archivos grandes y no puede 'perder' partes que no toca."""
    avisar = aviso or (lambda e, d: None)
    try:
        ruta = _resolver_archivo(nombre_archivo)
    except ValueError as e:
        return {"ok": False, "error": str(e)}
    original = ruta.read_text(encoding="utf-8", errors="replace")
    sistema = ("Eres el editor de codigo de ARKANI. Modificas un archivo existente siguiendo la "
               "instruccion del Constructor, con cambios minimos y precisos. No inventes rutas, "
               "modelos ni datos: usa el ESTADO REAL DEL SISTEMA si la instruccion depende de el.\n"
               "Responde EXACTAMENTE con este formato (uno o varios bloques):\n\n"
               "RESUMEN: <una o dos lineas de lo que cambiaste>\n"
               "<<<<<<< BUSCAR\n<lineas EXACTAS copiadas del archivo actual>\n=======\n"
               "<las lineas nuevas que las reemplazan>\n>>>>>>> REEMPLAZAR\n\n"
               "Reglas: en BUSCAR copia las lineas tal cual (con su sangria), las suficientes para "
               "que sean unicas; no repitas el archivo completo; no uses markdown.")
    usuario = (f"ARCHIVO: {ruta.relative_to(NEXUS_DIR)}\n\nINSTRUCCION: {instruccion}"
               f"{_contexto_sistema()}\n\nCONTENIDO ACTUAL:\n{original}")
    mensajes = [{"role": "system", "content": sistema}, {"role": "user", "content": usuario}]
    texto, nuevo, error = "", None, None
    for intento in (1, 2):
        avisar("generando", {"intento": intento, "pensando": intento > 1})
        try:
            payload = {"model": MODELO, "stream": False, "think": intento > 1, "messages": mensajes,
                       "options": {"temperature": 0.2, "num_ctx": 24576,
                                   "num_predict": 9000 if intento > 1 else 4000}}
            r = requests.post(f"{OLLAMA}/api/chat", json=payload, timeout=1200)
            if r.status_code == 400 and "think" in r.text.lower():
                payload.pop("think")
                r = requests.post(f"{OLLAMA}/api/chat", json=payload, timeout=1200)
            r.raise_for_status()
            texto = re.sub(r"<think>.*?</think>", "", r.json().get("message", {}).get("content", ""), flags=re.S)
        except requests.RequestException as e:
            return {"ok": False, "error": f"Ollama no responde: {e}"}
        bloques = _BLOQUE_SR.findall(texto)
        if not bloques:
            error = "no devolvio bloques BUSCAR / REEMPLAZAR"
        else:
            nuevo, error = _aplicar_bloques(original, bloques)
        if not error:
            break
        avisar("resultado", {"intento": intento, "ok": False, "resumen": error})
        mensajes += [{"role": "assistant", "content": texto},
                     {"role": "user", "content": f"No se pudo aplicar: {error}. Corrige y responde "
                                                 f"de nuevo con el formato completo."}]
    if error:
        return {"ok": False, "error": f"No se pudo aplicar la propuesta: {error}"}
    if not nuevo.endswith("\n"):
        nuevo += "\n"
    m_res = re.search(r"RESUMEN\s*:\s*(.+)", texto)
    resumen = m_res.group(1).strip() if m_res else "(sin resumen)"

    avisos = []
    if ruta.suffix.lower() == ".py":
        try:
            ast.parse(nuevo)
        except SyntaxError as e:
            avisos.append(f"ERROR DE SINTAXIS en la propuesta (linea {e.lineno}): {e.msg}")
    elif ruta.suffix.lower() == ".json":
        try:
            json.loads(nuevo)
        except json.JSONDecodeError as e:
            avisos.append(f"JSON invalido en la propuesta: {e}")
    lin_o, lin_n = original.splitlines(), nuevo.splitlines()
    if len(lin_n) < 0.8 * len(lin_o) and not re.search(r"borra|elimina|quita|limpia|reduce",
                                                         instruccion, re.I):
        avisos.append(f"La propuesta tiene {len(lin_n)} lineas contra {len(lin_o)} del original: "
                      f"puede haber perdido partes. Revisa el diff con cuidado.")
    diff = "".join(difflib.unified_diff(original.splitlines(True), nuevo.splitlines(True),
                                        fromfile=f"a/{ruta.name}", tofile=f"b/{ruta.name}", n=2))
    if not diff:
        return {"ok": False, "error": "La propuesta es identica al archivo actual (no hubo cambios)."}
    agregadas = sum(1 for l in diff.splitlines() if l.startswith("+") and not l.startswith("+++"))
    quitadas = sum(1 for l in diff.splitlines() if l.startswith("-") and not l.startswith("---"))

    CAMBIOS_DIR.mkdir(parents=True, exist_ok=True)
    carpeta = CAMBIOS_DIR / f"{datetime.now():%Y%m%d_%H%M%S}_{_slug(ruta.stem)}"
    carpeta.mkdir()
    (carpeta / "original").write_text(original, encoding="utf-8")
    (carpeta / "nuevo").write_text(nuevo, encoding="utf-8")
    (carpeta / "cambio.diff").write_text(diff, encoding="utf-8")
    valido = not any(a.startswith(("ERROR", "JSON")) for a in avisos)
    info = {"tipo": "cambio", "archivo": str(ruta), "instruccion": instruccion, "resumen": resumen,
            "agregadas": agregadas, "quitadas": quitadas, "avisos": avisos, "valido": valido,
            "aprobado": False, "fecha": datetime.now().isoformat(timespec="seconds"), "modelo": MODELO}
    (carpeta / "informe.json").write_text(json.dumps(info, indent=2, ensure_ascii=False), encoding="utf-8")
    avisar("resultado", {"intento": 1, "ok": valido,
                         "resumen": f"{resumen} (+{agregadas} / -{quitadas} lineas)"
                                    + ("\n" + "\n".join(avisos) if avisos else "")})
    return {"ok": valido, "carpeta": carpeta.name, "resumen": resumen, "diff": diff,
            "agregadas": agregadas, "quitadas": quitadas, "avisos": avisos, "archivo": str(ruta)}


def aprobar_cambio(nombre_carpeta: str) -> str:
    carpeta = CAMBIOS_DIR / nombre_carpeta
    if "/" in nombre_carpeta or not (carpeta / "informe.json").exists():
        return "No existe esa propuesta de cambio."
    info = json.loads((carpeta / "informe.json").read_text(encoding="utf-8"))
    if info.get("aprobado"):
        return "Ese cambio ya estaba aplicado."
    if not info.get("valido"):
        return "La propuesta tiene errores (sintaxis/JSON): no se puede aplicar."
    ruta = Path(info["archivo"])
    actual = ruta.read_text(encoding="utf-8", errors="replace")
    if actual != (carpeta / "original").read_text(encoding="utf-8"):
        return ("El archivo cambio desde que se hizo la propuesta; no la aplico para no pisar "
                "cambios. Pide la propuesta de nuevo.")
    ruta.write_text((carpeta / "nuevo").read_text(encoding="utf-8"), encoding="utf-8")
    info["aprobado"] = True
    (carpeta / "informe.json").write_text(json.dumps(info, indent=2, ensure_ascii=False), encoding="utf-8")
    msg = f"✅ Cambio aplicado a {ruta.name} (original respaldado en taller/cambios/{nombre_carpeta})"
    try:
        subprocess.run(["git", "add", str(ruta)], cwd=NEXUS_DIR, capture_output=True, check=True)
        subprocess.run(["git", "commit", "-m", f"Cambio aprobado en {ruta.name}: {info['resumen'][:60]}"],
                       cwd=NEXUS_DIR, capture_output=True, check=True)
        msg += " · commit hecho"
    except Exception:
        msg += " · (sin commit: el archivo no esta en git)"
    return msg


def listar_cambios() -> list:
    if not CAMBIOS_DIR.exists():
        return []
    salida = []
    for c in sorted(CAMBIOS_DIR.iterdir(), reverse=True):
        try:
            salida.append((c.name, json.loads((c / "informe.json").read_text(encoding="utf-8"))))
        except Exception:
            pass
    return salida


# ─────────────────────────────────────────────────────────────────────────────
# CLI
# ─────────────────────────────────────────────────────────────────────────────

def _aviso_terminal(evento, d):
    if evento == "generando":
        modo = " (razonando, tarda mas)" if d.get("pensando") else ""
        print(f"\n[{d['intento']}] ✍️  qwen3 escribiendo modulo + pruebas{modo}...", flush=True)
    elif evento == "probando":
        print(f"    🧪 probando '{d['nombre']}' en Docker aislado...", flush=True)
    elif evento == "resultado":
        print(f"    {'✅' if d['ok'] else '❌'} {d['resumen'][:500]}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Taller de Autoprogramacion ARKANI (Fase 1)")
    ap.add_argument("pedido", nargs="?", help="Que quieres que programe (entre comillas)")
    ap.add_argument("--lista", action="store_true", help="Ver propuestas")
    ap.add_argument("--ver", metavar="CARPETA", help="Ver codigo, pruebas e informe")
    ap.add_argument("--aprobar", metavar="CARPETA", help="Aprobar y pasar a habilidades/")
    ap.add_argument("--construir-imagen", action="store_true",
                    help=f"Crear {IMAGEN_ARKANI} con {', '.join(LIBS_ARKANI)}")
    ap.add_argument("--intentos", type=int, default=MAX_INTENTOS)
    ap.add_argument("--modificar", nargs=2, metavar=("ARCHIVO", "INSTRUCCION"),
                    help="Proponer un cambio a un archivo existente")
    ap.add_argument("--cambios", action="store_true", help="Ver propuestas de cambio")
    ap.add_argument("--aprobar-cambio", metavar="CARPETA", help="Aplicar un cambio propuesto")
    a = ap.parse_args()

    if a.modificar:
        r = proponer_cambio(a.modificar[0], a.modificar[1], aviso=_aviso_terminal)
        if r.get("error"):
            print("❌", r["error"]); sys.exit(1)
        print(r["diff"][:6000])
        print(f"\n{'✅' if r['ok'] else '❌'} {r['resumen']}  (+{r['agregadas']} / -{r['quitadas']})")
        for av in r["avisos"]:
            print("⚠", av)
        print(f"   Aplicar:  python3 arkani_taller.py --aprobar-cambio {r['carpeta']}")
        sys.exit(0)
    if a.cambios:
        for n, i in listar_cambios():
            est = "APLICADO" if i.get("aprobado") else ("LISTO" if i.get("valido") else "CON ERRORES")
            print(f"{est:11} {n}  {Path(i['archivo']).name}: {i['resumen'][:80]}")
        sys.exit(0)
    if a.aprobar_cambio:
        print(aprobar_cambio(a.aprobar_cambio)); sys.exit(0)

    if a.construir_imagen:
        sys.exit(0 if construir_imagen() else 1)
    if a.lista:
        for nombre, i in listar():
            marca = "APROBADA" if i.get("aprobada") else ("PASO" if i["ok"] else "FALLO")
            aviso = "  ⚠ pruebas modificadas" if i.get("pruebas_modificadas_durante_correccion") else ""
            print(f"{marca:9} {nombre}  ({i['intentos']} int.){aviso}\n          {i['pedido'][:90]}")
        sys.exit(0)
    if a.ver:
        c = PROPUESTAS_DIR / a.ver
        for f in ("modulo.py", "test_modulo.py"):
            print(f"\n══════ {f} ══════\n{(c / f).read_text(encoding='utf-8')}")
        i = json.loads((c / "informe.json").read_text(encoding="utf-8"))
        print(f"══════ informe ══════\nestado: {i['estado']} | intentos: {i['intentos']} | "
              f"{i['segundos']}s | pruebas modificadas: {i['pruebas_modificadas_durante_correccion']}")
        sys.exit(0)
    if a.aprobar:
        print(aprobar(a.aprobar))
        sys.exit(0)
    if not a.pedido:
        ap.print_help()
        sys.exit(1)

    print("=" * 64)
    print(f"  TALLER ARKANI — {datetime.now():%Y-%m-%d %H:%M}   modelo: {MODELO}")
    print(f"  sandbox: {imagen_sandbox()} (sin red, 512MB, {TIMEOUT_SANDBOX}s)")
    print("=" * 64)
    print(f"Pedido: {a.pedido}")
    r = taller(a.pedido, aviso=_aviso_terminal, max_intentos=a.intentos)
    print("\n" + "=" * 64)
    if r.get("error"):
        print(f"❌ {r['error']}")
    elif r["ok"]:
        nombre = Path(r["carpeta"]).name
        print(f"✅ PROPUESTA LISTA en {len(r['historial'])} intento(s): taller/propuestas/{nombre}")
        if any(h["pruebas_cambiaron"] for h in r["historial"]):
            print("⚠  Las pruebas se modificaron durante la correccion: revisalas con cuidado.")
        print(f"   Revisar:  python3 arkani_taller.py --ver {nombre}")
        print(f"   Aprobar:  python3 arkani_taller.py --aprobar {nombre}")
    else:
        print(f"❌ No logro pasar las pruebas en {len(r['historial'])} intentos.")
        if r.get("carpeta"):
            print(f"   Ultimo intento guardado para revision: {r['carpeta']}")
