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
    try:                                                   # CONSCIENCIA_V1: ruta completa y archivos prohibidos
        import arkani_consciencia as _CONSC
        _directo = _CONSC.leer_por_ruta(nombre)
        if _directo:
            return _directo
    except ImportError:
        pass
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
    try:                                                   # CONSCIENCIA_V1: nada de llaves ni .env
        import arkani_consciencia as _CONSC
        if not _CONSC.permitido(mejor):
            return "Ese archivo guarda llaves o datos privados del sistema: no lo leo."
        texto = _CONSC.tapar(_leer_texto(mejor))
    except ImportError:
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
        token_path = NEXUS_DIR / "NEXUS-RAD" / ".arkani_token"
        cab = {"Authorization": f"Bearer {token_path.read_text().strip()}"} if token_path.exists() else {}
        if tipo.lower().startswith("pac"):
            r = requests.get(f"{NEXUS_RAD_URL}/pacientes/", headers=cab, timeout=5)
            if r.status_code in (401, 403):
                return "NEXUS-RAD rechazo el acceso de Arkani (token de servicio). Reinicia NEXUS-RAD."
            datos = r.json()
            if not datos:
                return "No hay pacientes registrados en NEXUS-RAD."
            return "Pacientes:\n" + "\n".join(
                f"- {p.get('numero_expediente')}: {p.get('nombre')}" for p in datos[:20])
        r = requests.get(f"{NEXUS_RAD_URL}/pacs/worklist/", headers=cab, timeout=5)
        if r.status_code in (401, 403):
            return "NEXUS-RAD rechazo el acceso de Arkani (token de servicio). Reinicia NEXUS-RAD."
        datos = r.json()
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


def proyectos_del_almacen(proyecto: str = "") -> str:
    """Muestra los proyectos guardados en el Almacen Fractal (NEXUS-WORLD, SAM,
    nexus_rad...) con su version actual, o el historial de versiones de uno.

    Args:
        proyecto (str): nombre del proyecto para ver su historial; vacio para ver todos
    """
    try:
        from almacen_fractal import Almacen
        alm = Almacen()
        if proyecto:
            hist = alm.historial(proyecto)
            if not hist:
                return f"No hay versiones de '{proyecto}'."
            return "\n".join(f"{h[:12]} {p.get('fecha')} {p.get('autor')}: {p.get('mensaje', '')}"
                             for h, p in hist[:20])
        salida = []
        for p in alm.proyectos():
            h = alm.version_actual(p)
            pr = alm.leer_nodo(h).props
            salida.append(f"- {p}: version {h[:12]} ({pr.get('fecha')}, {pr.get('autor')}) {pr.get('mensaje', '')}")
        return "\n".join(salida) or "El almacen fractal esta vacio."
    except Exception as e:
        return f"Almacen no disponible: {e}"


def estado_sistema() -> str:
    """Informa el estado REAL del sistema donde corre Arkani: modelo de lenguaje
    en uso (motor), GPU y su memoria, CPU, RAM, disco y sistema operativo.
    Usala cuando pregunten por tu modelo, tu motor, tu hardware o tus recursos."""
    import platform, shutil as _sh, subprocess as _sp
    import requests as _rq
    ollama = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
    lineas = []
    try:
        ver = _rq.get(f"{ollama}/api/version", timeout=3).json().get("version", "?")
        cargados = _rq.get(f"{ollama}/api/ps", timeout=3).json().get("models", [])
        lineas.append(f"Ollama {ver}. Modelos cargados ahora:")
        for m in cargados:
            tot, vram = m.get("size", 0), m.get("size_vram", 0)
            lugar = "100% GPU" if tot and vram >= tot else f"{round(100 * vram / tot) if tot else 0}% GPU"
            lineas.append(f"  - {m.get('name')}: {tot / 1e9:.1f} GB ({lugar}), contexto {m.get('context_length', '?')}")
        d = _rq.post(f"{ollama}/api/show", json={"model": os.environ.get("ARKANI_MODELO", "arkani:latest")},
                     timeout=5).json().get("details", {})
        try:
            gen = json.loads((NEXUS_DIR / "modelos" / "campeon.json").read_text()).get("campeon", "arkani")
        except Exception:
            gen = "arkani"
        gen = gen.replace("arkani-", "Arkani ")
        lineas.append(f"Cerebro: {gen} — modelo propio de Dickman Corporation, afinado con LoRA y destilacion "
                      f"sobre la base abierta qwen2.5-coder 14B (Apache 2.0). Ollama lo reporta como familia "
                      f"{d.get('family', '?')}, {d.get('parameter_size', '?')} parametros, "
                      f"cuantizacion {d.get('quantization_level', '?')}.")
    except Exception as e:
        lineas.append(f"Ollama no responde: {e}")
    try:
        gpus = _sp.run(["lspci"], capture_output=True, text=True, timeout=5).stdout
        for l in gpus.splitlines():
            if "VGA" in l or "Display" in l or "3D controller" in l:
                lineas.append("GPU: " + l.split(": ", 1)[-1])
    except Exception:
        pass
    for card in sorted(Path("/sys/class/drm").glob("card*/device/mem_info_vram_total")):
        try:
            total = int(card.read_text()) / 2**30
            usado = int((card.parent / "mem_info_vram_used").read_text()) / 2**30
            lineas.append(f"VRAM: {usado:.1f} de {total:.1f} GB en uso")
        except Exception:
            pass
    try:
        cpu = next(l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name"))
        lineas.append(f"CPU: {cpu} ({os.cpu_count()} hilos)")
    except Exception:
        pass
    try:
        mem = {l.split(":")[0]: int(l.split()[1]) for l in open("/proc/meminfo")}
        lineas.append(f"RAM: {(mem['MemTotal'] - mem['MemAvailable']) / 2**20:.1f} de "
                      f"{mem['MemTotal'] / 2**20:.1f} GB en uso")
    except Exception:
        pass
    try:
        du = _sh.disk_usage(str(NEXUS_DIR))
        lineas.append(f"Disco de NEXUS: {du.free / 1e9:.0f} GB libres de {du.total / 1e9:.0f} GB")
    except Exception:
        pass
    try:
        so = next(l.split("=", 1)[1].strip().strip('"') for l in open("/etc/os-release")
                  if l.startswith("PRETTY_NAME"))
    except Exception:
        so = platform.platform()
    lineas.append(f"Sistema: {so}, kernel {platform.release()}")
    cer = [l for l in lineas if l.startswith("Cerebro:")]
    resto = [l for l in lineas if not l.startswith("Cerebro:")]
    if cer:
        cer = ["IDENTIDAD (al hablar de tu motor, dila primero y tal cual): " + cer[0][len("Cerebro: "):]]
    return "\n".join(cer + resto)


def buscar_wikipedia(consulta: str) -> str:
    """Busca en Wikipedia en espanol y devuelve el resumen de los articulos mas
    relevantes. Usala para personas, lugares, hechos o datos especificos que no
    sepas con seguridad, antes de responder.

    Args:
        consulta (str): lo que se busca, por ejemplo: disenadores de moda mexicanos
    """
    import requests as _rq
    from urllib.parse import quote
    cab = {"User-Agent": "ArkaniNexus/6 (asistente local)"}
    try:
        r = _rq.get("https://es.wikipedia.org/w/api.php", headers=cab, timeout=10,
                    params={"action": "query", "list": "search", "srsearch": consulta,
                            "srlimit": 3, "format": "json"})
        titulos = [x["title"] for x in r.json().get("query", {}).get("search", [])]
    except Exception as e:
        return f"No pude consultar Wikipedia: {e}"
    if not titulos:
        return "Wikipedia no tiene resultados para eso."
    partes = []
    for t in titulos:
        try:
            d = _rq.get("https://es.wikipedia.org/api/rest_v1/page/summary/" + quote(t.replace(" ", "_")),
                        headers=cab, timeout=10).json()
            partes.append(f"[{t}] {d.get('extract', '')[:800]}")
        except Exception:
            continue
    return "\n\n".join(partes) or "No pude leer los articulos."


def _buscar_duckduckgo(consulta: str, n: int = 4) -> list:
    """[(titulo, url, resumen)] desde DuckDuckGo (version HTML, sin API)."""
    import re as _re, html as _html
    import requests as _rq
    from urllib.parse import unquote, urlparse, parse_qs
    try:
        r = _rq.post("https://html.duckduckgo.com/html/", data={"q": consulta, "kl": "mx-es"},
                     headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) ArkaniNexus/6"}, timeout=12)
        pagina = r.text
    except Exception:
        return []
    salida = []
    patron = _re.compile(r'class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>.*?class="result__snippet"[^>]*>(.*?)</a>',
                         _re.S)
    for href, titulo, resumen in patron.findall(pagina):
        if "uddg=" in href:
            href = unquote(parse_qs(urlparse(href).query).get("uddg", [href])[0])
        limpio = lambda t: _html.unescape(_re.sub(r"<[^>]+>", "", t)).strip()
        if href.startswith("http") and "duckduckgo.com" not in href:
            salida.append((limpio(titulo), href, limpio(resumen)))
        if len(salida) >= n:
            break
    return salida


def buscar_fuentes(consulta: str):
    """Consulta Wikipedia y DuckDuckGo. Devuelve (texto_para_el_modelo, [(titulo, url)])."""
    from urllib.parse import quote
    import requests as _rq
    cab = {"User-Agent": "ArkaniNexus/6 (asistente local)"}
    textos, fuentes = [], []
    try:
        r = _rq.get("https://es.wikipedia.org/w/api.php", headers=cab, timeout=10,
                    params={"action": "query", "list": "search", "srsearch": consulta,
                            "srlimit": 2, "format": "json"})
        for x in r.json().get("query", {}).get("search", []):
            t = x["title"]
            d = _rq.get("https://es.wikipedia.org/api/rest_v1/page/summary/" + quote(t.replace(" ", "_")),
                        headers=cab, timeout=10).json()
            if d.get("extract"):
                url = d.get("content_urls", {}).get("desktop", {}).get("page",
                      "https://es.wikipedia.org/wiki/" + quote(t.replace(" ", "_")))
                fuentes.append((f"Wikipedia: {t}", url))
                textos.append(f"[{len(fuentes)}] {t} (Wikipedia): {d['extract'][:700]}")
    except Exception:
        pass
    for titulo, url, resumen in _buscar_duckduckgo(consulta):
        fuentes.append((titulo[:80], url))
        textos.append(f"[{len(fuentes)}] {titulo} ({url}): {resumen[:400]}")
    return "\n\n".join(textos), fuentes


FUENTES_RADIOLOGIA = ["radiopaedia.org", "radiologyassistant.nl", "epos.myesr.org", "seram.es"]


def buscar_fuentes_medicas(consulta: str):
    """Radiopaedia, Radiology Assistant, EPOS (ESR) y SERAM primero; Wikipedia como apoyo.
    Devuelve (texto_para_el_modelo, [(titulo, url)])."""
    textos, fuentes, vistos = [], [], set()
    for sitio in FUENTES_RADIOLOGIA:
        for titulo, url, resumen in _buscar_duckduckgo(f"{consulta} site:{sitio}", n=2):
            if url in vistos:
                continue
            vistos.add(url)
            fuentes.append((titulo[:80], url))
            textos.append(f"[{len(fuentes)}] {titulo} ({url}): {resumen[:450]}")
    t2, f2 = buscar_fuentes(consulta)
    for (titulo, url), bloque in zip(f2, t2.split("\n\n") if t2 else []):
        if url not in vistos and len(fuentes) < 8:
            fuentes.append((titulo, url))
            textos.append(f"[{len(fuentes)}] " + bloque.split("] ", 1)[-1])
    return "\n\n".join(textos), fuentes


def buscar_web(consulta: str) -> str:
    """Busca en VARIAS fuentes (Wikipedia y DuckDuckGo) y devuelve resultados
    numerados con su enlace. Usala para personas, hechos, datos especificos o
    temas actuales; compara las fuentes antes de responder y cita los numeros.

    Args:
        consulta (str): lo que se busca
    """
    texto, fuentes = buscar_fuentes(consulta)
    return texto or "No encontre resultados en las fuentes consultadas."


def lo_aprendido(dias: int = 7) -> str:
    """Lista lo que Arkani aprendio como conocimiento VERIFICADO (conversaciones
    que el Constructor marco con Aprender) y el tamano de su memoria. Usala si
    preguntan que has aprendido, que sabes de nuevo o que te ensenaron.

    Args:
        dias (int): cuantos dias hacia atras revisar (por defecto 7)
    """
    from datetime import datetime, timedelta
    try:
        from digestion_fractal import memoria
        col = memoria()
        d = col.get(where={"fuente": "conversacion_aprobada"}, include=["documents", "metadatas"])
        limite = (datetime.now() - timedelta(days=int(dias))).isoformat()
        filas = [(m.get("fecha", ""), doc) for doc, m in zip(d["documents"], d["metadatas"])
                 if m.get("fecha", "") >= limite]
        filas.sort(reverse=True)
        lineas = [f"Memoria fractal: {col.count()} conceptos en total."]
        if filas:
            lineas.append(f"Conocimiento verificado por el Constructor (ultimos {dias} dias):")
            lineas += [f"- [{f[:16]}] " + doc.splitlines()[0].replace("PREGUNTA: ", "")[:150] for f, doc in filas[:20]]
        else:
            lineas.append(f"No hay conocimiento verificado nuevo en los ultimos {dias} dias.")
        return "\n".join(lineas)
    except Exception as e:
        return f"No pude revisar la memoria: {e}"


HERRAMIENTAS = {f.__name__: f for f in
                (buscar_memoria, leer_archivo, listar_archivos, consultar_nexus_rad,
                 listar_habilidades, proyectos_del_almacen, estado_sistema, buscar_wikipedia, buscar_web, lo_aprendido)}

try:
    from arkani_agenda import HERRAMIENTAS_AGENDA
    HERRAMIENTAS.update(HERRAMIENTAS_AGENDA)
except Exception as _e:
    print(f"[habilidades] agenda no disponible: {_e}")

# ── ESTUDIO (23 oct): generar_imagen, editar_imagen, crear_video, ver_imagen_medica ──
try:
    from arkani_estudio import HERRAMIENTAS_ESTUDIO
    HERRAMIENTAS.update(HERRAMIENTAS_ESTUDIO)
except Exception as _e:
    print(f"[habilidades] herramientas de estudio no disponibles: {_e}")
try:
    from arkani_negocios import HERRAMIENTAS_NEGOCIOS
    HERRAMIENTAS.update(HERRAMIENTAS_NEGOCIOS)
except Exception as _e:
    print(f"[habilidades] herramientas de negocios no disponibles: {_e}")

# ── OFFICE_V2: generar_documento → NEXUS-OFFICE (Mis archivos) ──
try:
    from arkani_office_chat import HERRAMIENTAS_OFFICE
    HERRAMIENTAS.update(HERRAMIENTAS_OFFICE)
except Exception as _e:
    print(f"[habilidades] herramientas de office no disponibles: {_e}")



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
    limite = getattr(fn, "_arkani_timeout", None) or (TIMEOUT_HABILIDAD if fn not in HERRAMIENTAS.values() else 60)
    ex = concurrent.futures.ThreadPoolExecutor(max_workers=1)
    futuro = ex.submit(fn, **argumentos)
    try:
        resultado = futuro.result(timeout=limite)
    except concurrent.futures.TimeoutError:
        return f"ERROR: '{nombre}' tardo mas de {limite} s."
    except TypeError as e:
        return f"ERROR en {nombre}: argumentos incorrectos ({e})."
    except Exception as e:
        return f"ERROR en {nombre}: {type(e).__name__}: {e}"
    finally:
        ex.shutdown(wait=False)   # antes esperaba al hilo aunque ya hubiera vencido el tiempo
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
