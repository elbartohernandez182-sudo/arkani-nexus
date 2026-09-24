#!/usr/bin/env python3
"""
arkani_habilidades.py — Registro de Herramientas y Habilidades (Fase 2)
=======================================================================
Protocolo Wardenclyffe — ARKANI NEXUS

Arkani tiene tres tipos de capacidades:
  HERRAMIENTAS  sus "manos": buscar en la memoria, leer y listar archivos,
                consultar NEXUS-RAD. Vienen de fabrica.
  HABILIDADES   lo que "sabe hacer": funciones creadas por el Taller,
                probadas en Docker y APROBADAS por el Constructor
                (carpeta habilidades/). Cada funcion publica = 1 habilidad.
  (futuro)      herramientas de escritura y bash: solo Alpha, nunca en el chat.

qwen3 recibe la lista con descripciones y decide cual usar (herramientas
nativas de Ollama). Ya no dependemos de listas de palabras clave.

Decorador opcional para escribir habilidades a mano:
    from arkani_habilidades import habilidad
    @habilidad("Calcula el IMC a partir de peso (kg) y talla (m)")
    def calcular_imc(peso_kg: float, talla_m: float) -> float: ...

Prueba:
    python3 arkani_habilidades.py            # lista todo lo registrado
    python3 arkani_habilidades.py calcular_volumen_elipsoidal 10 10 10
"""

import os
import re
import sys
import json
import difflib
import inspect
import importlib.util
import subprocess
import concurrent.futures
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def _detectar_nexus() -> Path:
    if os.environ.get("ARKANI_DIR"):
        return Path(os.environ["ARKANI_DIR"]).expanduser()
    for c in (Path("/opt/arkani/NEXUS"), Path.home() / "NEXUS"):
        if c.exists():
            return c
    return Path.home() / "NEXUS"


NEXUS_DIR       = _detectar_nexus()
LANG_DIR        = NEXUS_DIR / "NEXUS-LANG"
HABILIDADES_DIR = LANG_DIR / "habilidades"
NEXUS_RAD_URL   = "http://127.0.0.1:8090"
TIMEOUT_HABILIDAD = 10
IGNORAR_DIRS = {"venv", ".git", "__pycache__", "node_modules", "papelera", "legado",
                "memoria_fractal", "visor_temp", "dicom_raw", "dicom_nxf", "propuestas"}


# ─────────────────────────────────────────────────────────────────────────────
# DECORADOR
# ─────────────────────────────────────────────────────────────────────────────

def habilidad(descripcion: str = ""):
    """Marca una funcion como habilidad de Arkani (opcional)."""
    def envolver(fn):
        fn._arkani_habilidad = True
        fn._arkani_descripcion = descripcion or (inspect.getdoc(fn) or "").split("\n")[0]
        return fn
    return envolver


# ─────────────────────────────────────────────────────────────────────────────
# ESQUEMAS (lo que ve el modelo)
# ─────────────────────────────────────────────────────────────────────────────

_TIPOS = {float: "number", int: "integer", str: "string", bool: "boolean",
          list: "array", dict: "object"}


def _descripciones_args(doc: str) -> dict:
    """Lee 'nombre (tipo): descripcion' de la seccion Args del docstring."""
    salida = {}
    for m in re.finditer(r"^[ \t]*(\w+)[ \t]*(?:\([^)\n]*\))?[ \t]*:[ \t]*(\S.*)$", doc or "", re.M):
        salida[m.group(1)] = m.group(2).strip()
    return salida


def esquema_de(fn, nombre: str = None, descripcion: str = None) -> dict:
    doc = inspect.getdoc(fn) or ""
    desc_args = _descripciones_args(doc)
    props, requeridos = {}, []
    for p in inspect.signature(fn).parameters.values():
        if p.kind in (p.VAR_POSITIONAL, p.VAR_KEYWORD):
            continue
        tipo = _TIPOS.get(p.annotation, "string")
        props[p.name] = {"type": tipo}
        if p.name in desc_args:
            props[p.name]["description"] = desc_args[p.name]
        if p.default is inspect.Parameter.empty:
            requeridos.append(p.name)
    primera = descripcion or getattr(fn, "_arkani_descripcion", "") or doc.split("\n\n")[0]
    return {"type": "function", "function": {
        "name": nombre or fn.__name__,
        "description": " ".join(primera.split())[:400] or fn.__name__,
        "parameters": {"type": "object", "properties": props, "required": requeridos}}}


# ─────────────────────────────────────────────────────────────────────────────
# HERRAMIENTAS DE FABRICA (solo lectura)
# ─────────────────────────────────────────────────────────────────────────────

def buscar_memoria(consulta: str) -> str:
    """Busca en la memoria fractal de Arkani (libros, manuales y documentos
    digeridos) los fragmentos mas relevantes para una pregunta. Usala para
    preguntas de conocimiento tecnico o medico.

    Args:
        consulta (str): la pregunta o tema a buscar, en lenguaje natural
    """
    try:
        from digestion_fractal import buscar
        resultados = buscar(consulta, n=4)
    except Exception as e:
        return f"Memoria no disponible: {e}"
    if not resultados:
        return "La memoria no tiene nada sobre esto todavia."
    partes = []
    for r in resultados:
        partes.append(f"[fuente: {Path(str(r['fuente'])).name} | similitud {r['similitud']}]\n"
                      f"{r['texto'][:700]}")
    return "\n\n".join(partes)


def _leer_texto(ruta: Path, limite: int = 6000) -> str:
    if ruta.suffix.lower() == ".pdf":
        try:
            r = subprocess.run(["pdftotext", str(ruta), "-"], capture_output=True,
                               text=True, timeout=30)
            return r.stdout[:limite]
        except Exception:
            return ""
    if ruta.suffix.lower() == ".docx":
        try:
            from docx import Document
            return "\n".join(p.text for p in Document(str(ruta)).paragraphs)[:limite]
        except Exception:
            return ""
    try:
        return ruta.read_text(encoding="utf-8", errors="ignore")[:limite]
    except Exception:
        return ""


def leer_archivo(nombre: str) -> str:
    """Lee el contenido real de un archivo del proyecto NEXUS buscandolo por su
    nombre (no hace falta la ruta completa). Usala SIEMPRE que pregunten que
    hace o que contiene un archivo, antes de responder.

    Args:
        nombre (str): nombre del archivo, por ejemplo arkani_finetune_v2.py
    """
    buscado = Path(nombre).name.lower()
    base = Path(buscado).stem
    mejor, mejor_score = None, 0.0
    for raiz, dirs, archivos in os.walk(NEXUS_DIR):
        dirs[:] = [d for d in dirs if d not in IGNORAR_DIRS]
        for f in archivos:
            fl = f.lower()
            if fl == buscado:
                mejor, mejor_score = Path(raiz) / f, 1.0
                break
            s = difflib.SequenceMatcher(None, base, Path(fl).stem).ratio()
            if s > mejor_score:
                mejor, mejor_score = Path(raiz) / f, s
        if mejor_score == 1.0:
            break
    if not mejor or mejor_score < 0.6:
        return f"No encontre ningun archivo parecido a '{nombre}' en NEXUS."
    texto = _leer_texto(mejor)
    if not texto:
        return f"Encontre {mejor} pero no pude leer su contenido (formato no soportado)."
    aviso = "" if len(texto) < 6000 else "\n[... archivo mas largo; se muestran los primeros 6000 caracteres]"
    return f"ARCHIVO: {mejor.relative_to(NEXUS_DIR)}\n\n{texto}{aviso}"


def listar_archivos(carpeta: str = "NEXUS-LANG") -> str:
    """Lista los archivos y carpetas reales de una carpeta del proyecto NEXUS.

    Args:
        carpeta (str): carpeta relativa a NEXUS, por ejemplo NEXUS-LANG o NEXUS-LANG/habilidades
    """
    ruta = (NEXUS_DIR / carpeta).resolve()
    if not str(ruta).startswith(str(NEXUS_DIR.resolve())) or not ruta.is_dir():
        return f"No existe la carpeta '{carpeta}' dentro de NEXUS."
    items = sorted(ruta.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
    lineas = [f"{'DIR ' if p.is_dir() else 'FILE'} {p.name}" for p in items
              if not p.name.startswith(".") and p.name not in IGNORAR_DIRS]
    extra = f"\n... y {len(lineas) - 80} mas" if len(lineas) > 80 else ""
    return f"{carpeta} ({len(lineas)} elementos):\n" + "\n".join(lineas[:80]) + extra


def consultar_nexus_rad(tipo: str = "worklist") -> str:
    """Consulta datos del modulo NEXUS-RAD: la lista de estudios pendientes
    (worklist) o la lista de pacientes registrados.

    Args:
        tipo (str): 'worklist' o 'pacientes'
    """
    import requests
    try:
        if tipo.lower().startswith("pac"):
            datos = requests.get(f"{NEXUS_RAD_URL}/pacientes/", timeout=5).json()
            if not datos:
                return "No hay pacientes registrados en NEXUS-RAD."
            return "Pacientes:\n" + "\n".join(
                f"- {p.get('numero_expediente')}: {p.get('nombre')}" for p in datos[:20])
        datos = requests.get(f"{NEXUS_RAD_URL}/pacs/worklist/", timeout=5).json()
        if not datos:
            return "No hay estudios en el worklist."
        return "Worklist:\n" + "\n".join(
            f"- {e.get('modalidad')} | {e.get('descripcion_estudio')} | {e.get('estado')}"
            for e in datos[:20])
    except Exception as e:
        return f"NEXUS-RAD no responde en {NEXUS_RAD_URL} ({e}). ¿Esta encendido?"


def listar_habilidades() -> str:
    """Muestra las habilidades aprobadas que Arkani sabe ejecutar."""
    regs = cargar_habilidades()
    if not regs:
        return "Todavia no hay habilidades aprobadas."
    return "\n".join(f"- {n}: {r['esquema']['function']['description']}" for n, r in regs.items())


HERRAMIENTAS = {f.__name__: f for f in
                (buscar_memoria, leer_archivo, listar_archivos, consultar_nexus_rad,
                 listar_habilidades)}


# ─────────────────────────────────────────────────────────────────────────────
# HABILIDADES APROBADAS (habilidades/*.py)
# ─────────────────────────────────────────────────────────────────────────────

def cargar_habilidades() -> dict:
    """{nombre: {"fn", "archivo", "esquema"}} de todo lo aprobado."""
    registro = {}
    if not HABILIDADES_DIR.exists():
        return registro
    for archivo in sorted(HABILIDADES_DIR.glob("*.py")):
        if archivo.name.startswith("_"):
            continue
        try:
            spec = importlib.util.spec_from_file_location(f"hab_{archivo.stem}", archivo)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
        except Exception as e:
            print(f"[habilidades] no pude cargar {archivo.name}: {e}")
            continue
        funciones = [f for n, f in inspect.getmembers(mod, inspect.isfunction)
                     if f.__module__ == mod.__name__ and not n.startswith("_")]
        marcadas = [f for f in funciones if getattr(f, "_arkani_habilidad", False)]
        for fn in (marcadas or funciones):
            if fn.__name__ in HERRAMIENTAS:
                continue
            registro[fn.__name__] = {"fn": fn, "archivo": archivo.name, "esquema": esquema_de(fn)}
    return registro


def esquemas_para_modelo() -> list:
    """Lista de herramientas + habilidades en el formato de Ollama."""
    esquemas = [esquema_de(f) for f in HERRAMIENTAS.values()]
    esquemas += [r["esquema"] for r in cargar_habilidades().values()]
    return esquemas


def ejecutar(nombre: str, argumentos: dict) -> str:
    """Ejecuta una herramienta o habilidad con limite de tiempo."""
    if isinstance(argumentos, str):
        try:
            argumentos = json.loads(argumentos)
        except Exception:
            argumentos = {}
    fn = HERRAMIENTAS.get(nombre)
    if fn is None:
        reg = cargar_habilidades().get(nombre)
        fn = reg["fn"] if reg else None
    if fn is None:
        return f"ERROR: no existe la herramienta o habilidad '{nombre}'."
    # convertir tipos numericos que el modelo manda como texto
    try:
        firma = inspect.signature(fn).parameters
        for k, v in list(argumentos.items()):
            ann = firma[k].annotation if k in firma else None
            if ann in (float, int) and isinstance(v, str):
                argumentos[k] = ann(v.replace(",", "."))
    except Exception:
        pass
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as ex:
        futuro = ex.submit(fn, **argumentos)
        try:
            resultado = futuro.result(timeout=TIMEOUT_HABILIDAD if fn not in HERRAMIENTAS.values() else 60)
        except concurrent.futures.TimeoutError:
            return f"ERROR: '{nombre}' tardo demasiado."
        except Exception as e:
            return f"ERROR en {nombre}: {type(e).__name__}: {e}"
    return str(resultado)


def contar_habilidades() -> int:
    return len(cargar_habilidades())


if __name__ == "__main__":
    if len(sys.argv) > 1:
        nombre, *args = sys.argv[1:]
        reg = cargar_habilidades().get(nombre)
        params = list(inspect.signature(reg["fn"]).parameters) if reg else []
        print(ejecutar(nombre, dict(zip(params, args))))
        sys.exit(0)
    print(f"NEXUS: {NEXUS_DIR}\n")
    print("HERRAMIENTAS DE FABRICA:")
    for n in HERRAMIENTAS:
        print(f"  - {n}")
    print("\nHABILIDADES APROBADAS:")
    regs = cargar_habilidades()
    for n, r in regs.items():
        e = r["esquema"]["function"]
        print(f"  - {n}({', '.join(e['parameters']['properties'])})  [{r['archivo']}]\n"
              f"      {e['description'][:100]}")
    if not regs:
        print("  (ninguna todavia)")
