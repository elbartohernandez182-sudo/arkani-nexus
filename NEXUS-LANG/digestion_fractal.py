#!/usr/bin/env python3
"""
digestion_fractal.py v3.2 — Digestion Fractal con Memoria Compartida
===================================================================
Protocolo Wardenclyffe — ARKANI NEXUS

QUE HACE:
  Lee textos (txt, md, py, pdf, json), los parte en fragmentos y para cada uno:
    1. SPAWN  -> extrae el fragmento
    2. LINK   -> el modelo (qwen3:14b) lo traduce a notacion fractal
    3. VALIDA -> gramatica (fractal_lang) + FIDELIDAD (los valores deben
                 aparecer en el texto original). Si falla, reintenta
                 diciendole al modelo que estuvo mal.
    4. FOLD   -> guarda en la MEMORIA (chromadb): texto original + embedding
                 (bge-m3) + nodo fractal canonico + hash.
                 De subproducto, escribe el par en el dataset v3 (para una
                 destilacion futura).

CAMBIOS vs v2 (Kimi):
  - Modelo por defecto qwen3:14b (sin modo "pensar"), configurable.
  - Validacion de fidelidad: rechaza valores inventados.
  - Reintentos con el error explicado al modelo y temperatura creciente.
  - Memoria semantica en chromadb (la "biblioteca" compartida).
  - Bucle de carpetas completas, con registro de lo ya digerido
    (no repite archivos que no cambiaron) y modo vigilante.
  - Dataset v3 aparte: arkani_fractal_dataset_v3.json (el v2 queda intacto).
  - Rutas: /opt/arkani/NEXUS (multiusuario) o ~/NEXUS, o $ARKANI_DIR.

USO:
  # Un archivo:
  python3 digestion_fractal.py --libro manual.txt
  # Una carpeta completa (recursivo):
  python3 digestion_fractal.py --carpeta /opt/arkani/NEXUS/memoria_permanente
  # Vigilar una carpeta (revisa cada 10 min y digiere lo nuevo o modificado):
  python3 digestion_fractal.py --carpeta ~/libros --vigilar 600
  # Buscar en la memoria (prueba del Bibliotecario):
  python3 digestion_fractal.py --buscar "como se calcula el volumen de una lesion"
  # Estado de la memoria:
  python3 digestion_fractal.py --estado
  # Prueba rapida sin guardar nada (3 fragmentos):
  python3 digestion_fractal.py --libro manual.txt --hasta 3 --prueba

REQUISITOS:
  ollama pull qwen3:14b && ollama pull bge-m3
  pip install chromadb requests   (dentro del venv de NEXUS-LANG)
  fractal_lang.py v2 en la misma carpeta que este archivo.
"""

import os
import re
import sys
import json
import time
import hashlib
import argparse
import subprocess
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    import requests
except ImportError:
    print("[ERROR] Falta requests:  pip install requests")
    sys.exit(1)

try:
    import fractal_lang
    from fractal_lang import (SPEC_WARDENCLYFFE, ErrorSintaxis, validar,
                              renderizar, hash_canonico, contar_nodos,
                              verificar_fidelidad, reparar, contexto_error)
except ImportError:
    print("[ERROR] Falta fractal_lang.py v2 junto a este archivo.")
    sys.exit(1)

try:
    import chromadb
    from chromadb.config import Settings
    _HAY_CHROMA = True
except ImportError:
    _HAY_CHROMA = False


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


NEXUS_DIR     = _detectar_nexus()
LANG_DIR      = NEXUS_DIR / "NEXUS-LANG"
MEMORIA_DIR   = NEXUS_DIR / "memoria_fractal"
CHROMA_DIR    = MEMORIA_DIR / "chroma"
REGISTRO_PATH = MEMORIA_DIR / "registro_digestion.json"
DATASET_PATH  = LANG_DIR / "arkani_fractal_dataset_v3.json"
COLECCION     = "arkani_conocimiento"

OLLAMA        = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
MODELO        = os.environ.get("ARKANI_MODELO", "qwen3:14b")
MODELO_EMBED  = os.environ.get("ARKANI_EMBED", "bge-m3")

MAX_CHARS_FRAGMENTO = 1200     # qwen3:14b entiende fragmentos mas largos que el 3b
MIN_CHARS_FRAGMENTO = 120
REINTENTOS          = 3
TEMPERATURAS        = [0.2, 0.5, 0.8]
TIMEOUT_OLLAMA      = 300
EXTENSIONES         = {".txt", ".md", ".py", ".pdf", ".json", ".nl"}
# Modo INDICE (codigo de proyectos): sin traduccion a fractal, solo ubicacion + embedding.
EXTENSIONES_INDICE  = EXTENSIONES | {".cs", ".js", ".ts", ".html", ".css", ".sh", ".java",
                                     ".cpp", ".c", ".h", ".sql", ".yaml", ".yml", ".ini", ".cfg"}
IGNORAR_DIRS        = {"Blender", "venv", ".git", "__pycache__", "node_modules", "memoria_fractal",
                       "Library", "Temp", "Obj", "Logs", "Build", "almacen_fractal", "office_generados",
                       "propuestas", "respaldo_v5", "respaldo_fase1", "legado",
                       "visor_temp", "dicom_raw", "dicom_nxf", "arkani_logs"}


# ─────────────────────────────────────────────────────────────────────────────
# OLLAMA
# ─────────────────────────────────────────────────────────────────────────────

_THINK_SOPORTADO = True


def _limpiar_think(texto: str) -> str:
    return re.sub(r"<think>.*?</think>", "", texto or "", flags=re.S).strip()


def llamar_modelo(sistema: str, usuario: str, modelo: str = MODELO,
                  temperatura: float = 0.2, formato: str = None) -> str:
    """Llama a Ollama /api/chat sin modo 'pensar'. formato='json' es opcional
    (la digestion ya NO lo usa: obligaba al modelo a escapar comillas dentro
    del JSON, y al no hacerlo el FRACTAL llegaba cortado)."""
    global _THINK_SOPORTADO
    payload = {
        "model": modelo,
        "messages": [{"role": "system", "content": sistema},
                     {"role": "user", "content": usuario}],
        "stream": False,
        "options": {"temperature": temperatura, "num_predict": 900, "num_ctx": 8192},
    }
    if formato:
        payload["format"] = formato
    if _THINK_SOPORTADO:
        payload["think"] = False
    r = requests.post(f"{OLLAMA}/api/chat", json=payload, timeout=TIMEOUT_OLLAMA)
    if r.status_code == 400 and "think" in r.text.lower() and _THINK_SOPORTADO:
        _THINK_SOPORTADO = False            # Ollama viejo o modelo sin 'think'
        payload.pop("think", None)
        r = requests.post(f"{OLLAMA}/api/chat", json=payload, timeout=TIMEOUT_OLLAMA)
    r.raise_for_status()
    return _limpiar_think(r.json().get("message", {}).get("content", ""))


def embeber(textos: list) -> list:
    """Embeddings con bge-m3 via Ollama (/api/embed, o /api/embeddings si es viejo)."""
    r = requests.post(f"{OLLAMA}/api/embed",
                      json={"model": MODELO_EMBED, "input": textos}, timeout=120)
    if r.status_code == 200 and r.json().get("embeddings"):
        return r.json()["embeddings"]
    salida = []
    for t in textos:
        r2 = requests.post(f"{OLLAMA}/api/embeddings",
                           json={"model": MODELO_EMBED, "prompt": t}, timeout=120)
        r2.raise_for_status()
        salida.append(r2.json()["embedding"])
    return salida


def verificar_ollama(modelo: str) -> bool:
    try:
        r = requests.get(f"{OLLAMA}/api/tags", timeout=5)
        nombres = {m["name"] for m in r.json().get("models", [])}
    except Exception as e:
        print(f"[ERROR] Ollama no responde en {OLLAMA}: {e}")
        return False
    ok = True
    for m in (modelo, MODELO_EMBED):
        if m not in nombres and f"{m}:latest" not in nombres:
            print(f"[ERROR] Falta el modelo '{m}'.  Ejecuta:  ollama pull {m}")
            ok = False
    return ok


# ─────────────────────────────────────────────────────────────────────────────
# LECTURA Y FRAGMENTACION
# ─────────────────────────────────────────────────────────────────────────────

def leer_archivo(ruta: Path) -> str:
    if ruta.suffix.lower() == ".pdf":
        try:
            r = subprocess.run(["pdftotext", "-layout", str(ruta), "-"],
                               capture_output=True, text=True, timeout=120)
            if r.returncode == 0 and r.stdout.strip():
                return r.stdout
            print(f"  [WARN] {ruta.name}: PDF sin texto (escaneado). "
                  f"Queda pendiente para Gemma/vision.")
        except FileNotFoundError:
            print("  [WARN] Falta pdftotext:  sudo apt install poppler-utils")
        return ""
    try:
        return ruta.read_text(encoding="utf-8", errors="ignore")
    except Exception as e:
        print(f"  [ERROR] No se pudo leer {ruta}: {e}")
        return ""


def fragmentar(texto: str, max_chars: int = MAX_CHARS_FRAGMENTO) -> list:
    """SPAWN: corta por parrafos; si no hay, por punto o espacio."""
    texto = texto.replace("\r\n", "\n")
    fragmentos, inicio, total = [], 0, len(texto)
    while inicio < total:
        fin = min(inicio + max_chars, total)
        if fin < total:
            for sep in ("\n\n", ". ", "\n", " "):
                corte = texto.rfind(sep, inicio + max_chars // 3, fin)
                if corte > inicio:
                    fin = corte + len(sep)
                    break
        frag = texto[inicio:fin].strip()
        if len(frag) >= MIN_CHARS_FRAGMENTO:
            fragmentos.append(frag)
        inicio = fin
    return fragmentos


# ─────────────────────────────────────────────────────────────────────────────
# TRADUCCION VALIDADA (gramatica + fidelidad)
# ─────────────────────────────────────────────────────────────────────────────

def _extraer_par(raw: str) -> dict:
    """Lee la salida en formato de dos lineas:
         PREGUNTA: ...
         FRACTAL: ::...
    Acepta tambien JSON {"instruction","output"} por compatibilidad."""
    raw = (raw or "").replace("```", "").strip()
    m_p = re.search(r'PREGUNTA\s*:\s*(.+)', raw, re.I)
    m_f = re.search(r'FRACTAL\s*:\s*(::.*)', raw, re.I | re.S)
    if m_p and m_f:
        fractal = " ".join(l.strip() for l in m_f.group(1).strip().splitlines()
                           if l.strip() and not re.match(r'(PREGUNTA|Texto)\s*:', l.strip(), re.I))
        return {"instruction": m_p.group(1).strip(), "output": fractal}
    ini, fin = raw.find("{"), raw.rfind("}")
    if raw.lstrip().startswith("{") and fin > ini:
        return json.loads(raw[ini:fin + 1])
    raise ValueError("no encontre las lineas PREGUNTA: y FRACTAL:")


def _revisar_par(par, fragmento: str):
    """Devuelve (par_limpio, None) o (None, motivo_del_rechazo)."""
    if not isinstance(par, dict):
        return None, "la salida no es un objeto JSON"
    ins = str(par.get("instruction", "")).strip()
    out = str(par.get("output", "")).strip()
    if not (10 <= len(ins) <= 200):
        return None, f"instruction debe tener 10 a 200 caracteres (tiene {len(ins)})"
    if not out.startswith("::"):
        return None, "output debe empezar con :: (solo notacion fractal)"
    try:
        nodo = validar(out, max_profundidad=3)
    except ErrorSintaxis as e:
        # v3.1: intento de reparacion conservadora (comillas faltantes)
        try:
            nodo = validar(reparar(out), max_profundidad=3)
        except ErrorSintaxis:
            return None, (f"error de sintaxis en output: {e}.{contexto_error(out, e)} "
                          f"Recuerda: valores con espacios, guiones o simbolos van entre comillas.")
    faltantes = verificar_fidelidad(nodo, fragmento)
    if faltantes:
        return None, ("estos valores NO aparecen en el texto, quitalos o usa los del texto: "
                      + ", ".join(faltantes[:8]))
    return {"instruction": ins, "output": renderizar(nodo),
            "hash": hash_canonico(nodo), "nodos": contar_nodos(nodo)}, None


def traducir(fragmento: str, modelo: str = MODELO):
    """LINK con rejection sampling. Devuelve (par, intentos) o (None, motivo)."""
    usuario = f"Texto:\n{fragmento}"
    motivo = "sin intentos"
    for intento in range(REINTENTOS):
        temp = TEMPERATURAS[min(intento, len(TEMPERATURAS) - 1)]
        try:
            raw = llamar_modelo(SPEC_WARDENCLYFFE, usuario, modelo, temp)
            par, motivo = _revisar_par(_extraer_par(raw), fragmento)
            if par:
                return par, intento + 1
        except (ValueError, json.JSONDecodeError) as e:
            motivo = f"formato invalido: {e}"
        except requests.RequestException as e:
            motivo = f"Ollama: {e}"
            time.sleep(3)
        # el siguiente intento sabe por que se rechazo el anterior
        usuario = (f"Texto:\n{fragmento}\n\n"
                   f"Tu respuesta anterior fue RECHAZADA: {motivo}\n"
                   f"Corrigela y responde solo las dos lineas PREGUNTA: y FRACTAL:.")
    return None, motivo


# ─────────────────────────────────────────────────────────────────────────────
# MEMORIA (chromadb) Y DATASET
# ─────────────────────────────────────────────────────────────────────────────

_coleccion = None


def memoria():
    """Coleccion chromadb compartida (la biblioteca de Arkani)."""
    global _coleccion
    if _coleccion is None:
        if not _HAY_CHROMA:
            raise RuntimeError("chromadb no instalado:  pip install chromadb")
        CHROMA_DIR.mkdir(parents=True, exist_ok=True)
        cliente = chromadb.PersistentClient(path=str(CHROMA_DIR),
                                            settings=Settings(anonymized_telemetry=False))
        _coleccion = cliente.get_or_create_collection(
            COLECCION, metadata={"hnsw:space": "cosine"})
    return _coleccion


def _id_fragmento(fuente: str, fragmento: str) -> str:
    return hashlib.sha256(f"{fuente}\n{fragmento}".encode("utf-8")).hexdigest()[:32]


def ya_digerido(id_frag: str) -> bool:
    try:
        return bool(memoria().get(ids=[id_frag])["ids"])
    except Exception:
        return False


def guardar_en_memoria(id_frag, fragmento, par, fuente, indice, modelo):
    emb = embeber([fragmento])[0]
    memoria().upsert(
        ids=[id_frag], embeddings=[emb], documents=[fragmento],
        metadatas=[{
            "fuente": fuente, "indice": indice,
            "nodo": par["output"], "hash": par["hash"], "nodos": par["nodos"],
            "instruction": par["instruction"], "modelo": modelo,
            "fecha": datetime.now().strftime("%Y-%m-%d %H:%M"),
        }])


def _escribir_json_atomico(ruta: Path, datos):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    tmp = ruta.with_suffix(ruta.suffix + ".tmp")
    tmp.write_text(json.dumps(datos, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(ruta)


def guardar_dataset(pares: list) -> int:
    """Dataset v3 para destilacion futura. Dedup por hash canonico + pregunta."""
    if not pares:
        return 0
    try:
        dataset = json.loads(DATASET_PATH.read_text(encoding="utf-8")) \
            if DATASET_PATH.exists() else []
    except Exception:
        print("  [WARN] Dataset v3 ilegible; se respalda y se inicia nuevo")
        DATASET_PATH.rename(DATASET_PATH.with_suffix(".corrupto.json"))
        dataset = []
    vistos = {(e.get("hash"), e.get("instruction")) for e in dataset}
    nuevos = [p for p in pares if (p["hash"], p["instruction"]) not in vistos]
    dataset.extend({"instruction": p["instruction"], "output": p["output"],
                    "hash": p["hash"], "fuente": p.get("fuente", "")} for p in nuevos)
    _escribir_json_atomico(DATASET_PATH, dataset)
    return len(nuevos)


def _cargar_registro() -> dict:
    try:
        return json.loads(REGISTRO_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _firma(ruta: Path) -> str:
    st = ruta.stat()
    return f"{st.st_size}-{int(st.st_mtime)}"


# ─────────────────────────────────────────────────────────────────────────────
# PIPELINE
# ─────────────────────────────────────────────────────────────────────────────

def digerir_archivo(ruta: Path, modelo: str = MODELO, desde: int = 0,
                    hasta: int = None, prueba: bool = False,
                    verbose: bool = True, fuente: str = None, indexar: bool = False) -> dict:
    """Digiere un archivo completo. Devuelve estadisticas.
    indexar=True: modo rapido para codigo de proyectos (sin LLM): guarda cada
    fragmento con su embedding para que Arkani SEPA DONDE esta cada cosa."""
    fuente = fuente or str(ruta)
    texto = leer_archivo(ruta)
    stats = {"archivo": fuente, "fragmentos": 0, "ok": 0, "rechazados": 0,
             "ya_estaban": 0, "segundos": 0.0}
    if not texto.strip():
        return stats

    fragmentos = fragmentar(texto)[desde:hasta]
    stats["fragmentos"] = len(fragmentos)
    print(f"\n📖 {ruta.name}  ({len(texto):,} caracteres, {len(fragmentos)} fragmentos)")

    t0, pares = time.time(), []
    for idx, frag in enumerate(fragmentos, start=desde):
        id_frag = _id_fragmento(fuente, frag)
        if not prueba and ya_digerido(id_frag):
            stats["ya_estaban"] += 1
            continue
        if indexar:
            if not prueba:
                try:
                    memoria().upsert(ids=[id_frag], embeddings=[embeber([frag])[0]], documents=[frag],
                                     metadatas=[{"fuente": fuente, "indice": idx, "nodo": "",
                                                 "hash": id_frag, "nodos": 0, "instruction": "",
                                                 "modelo": "indice", "tipo": "codigo",
                                                 "fecha": datetime.now().strftime("%Y-%m-%d %H:%M")}])
                    stats["ok"] += 1
                except Exception as e:
                    stats["rechazados"] += 1
                    print(f"  [WARN] no se indexo el fragmento {idx}: {e}")
            continue
        print(f"  [{idx + 1:4d}] LINK → {modelo} ...", end=" ", flush=True)
        par, info = traducir(frag, modelo)
        if not par:
            stats["rechazados"] += 1
            print(f"⚠️  rechazado: {info}")
            continue
        stats["ok"] += 1
        print(f"✅ ({info} int.) {par['output'][:90]}")
        if verbose:
            print(f"         ↳ {par['instruction'][:90]}")
        if not prueba:
            try:
                guardar_en_memoria(id_frag, frag, par, fuente, idx, modelo)
            except Exception as e:
                print(f"         [WARN] no se guardo en memoria: {e}")
            par["fuente"] = fuente
            pares.append(par)

    if not prueba:
        nuevos = guardar_dataset(pares)
        if nuevos:
            print(f"  📚 dataset v3: +{nuevos} ejemplos")
    stats["segundos"] = round(time.time() - t0, 1)
    print(f"  ⏱  {stats['segundos']}s | OK {stats['ok']} | rechazados {stats['rechazados']}"
          f" | ya estaban {stats['ya_estaban']}")
    return stats


def recorrer_carpeta(carpeta: Path, modelo: str = MODELO, prueba: bool = False,
                     indexar: bool = False) -> dict:
    """Digiere todos los archivos de una carpeta que sean nuevos o hayan cambiado."""
    registro = _cargar_registro()
    total = {"archivos": 0, "ok": 0, "rechazados": 0, "omitidos": 0}
    archivos = sorted(
        p for p in carpeta.rglob("*")
        if p.is_file() and p.suffix.lower() in (EXTENSIONES_INDICE if indexar else EXTENSIONES)
        and not any(parte in IGNORAR_DIRS for parte in p.parts)
    )
    print(f"\n🗂  {carpeta}: {len(archivos)} archivos candidatos")
    for ruta in archivos:
        clave, firma = str(ruta), _firma(ruta)
        if registro.get(clave, {}).get("firma") == firma:
            total["omitidos"] += 1
            continue
        s = digerir_archivo(ruta, modelo, prueba=prueba, verbose=False, indexar=indexar)
        total["archivos"] += 1
        total["ok"] += s["ok"]
        total["rechazados"] += s["rechazados"]
        if not prueba:
            registro[clave] = {"firma": firma, "ok": s["ok"], "rechazados": s["rechazados"],
                               "fecha": datetime.now().strftime("%Y-%m-%d %H:%M")}
            _escribir_json_atomico(REGISTRO_PATH, registro)
    print(f"\n🔥 Carpeta lista: {total['archivos']} archivos digeridos, "
          f"{total['omitidos']} sin cambios, {total['ok']} conceptos, "
          f"{total['rechazados']} rechazados")
    return total


def buscar(consulta: str, n: int = 5) -> list:
    """El Bibliotecario: devuelve los fragmentos mas cercanos por significado.
    Pensado para que arkani_engine.py lo use como RAG."""
    col = memoria()
    if col.count() == 0:
        return []
    res = col.query(query_embeddings=embeber([consulta]), n_results=min(n, col.count()))
    salida = []
    for doc, meta, dist in zip(res["documents"][0], res["metadatas"][0], res["distances"][0]):
        salida.append({"texto": doc, "fuente": meta.get("fuente"), "nodo": meta.get("nodo"),
                       "instruction": meta.get("instruction"),
                       "similitud": round(1 - dist, 3)})
    return salida


def estado() -> dict:
    col = memoria()
    registro = _cargar_registro()
    return {"memoria": str(CHROMA_DIR), "conceptos": col.count(),
            "archivos_registrados": len(registro), "dataset_v3": str(DATASET_PATH),
            "modelo": MODELO, "embeddings": MODELO_EMBED}


# ── Compatibilidad con arkani_web.py (misma firma que v1/v2) ────────────────

def digerir_texto(nombre: str, contenido: str, max_fragmentos: int = 20,
                  modelo: str = MODELO) -> dict:
    MEMORIA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = MEMORIA_DIR / f"tmp_digestion_{re.sub(r'[^A-Za-z0-9_.-]', '_', nombre)}.txt"
    tmp.write_text(contenido, encoding="utf-8")
    try:
        s = digerir_archivo(tmp, modelo, hasta=max_fragmentos, verbose=False,
                            fuente=f"web:{nombre}")
    finally:
        tmp.unlink(missing_ok=True)
    return {"ok": s["ok"] > 0, "ejemplos": s["ok"], "dataset": str(DATASET_PATH)}


# ─────────────────────────────────────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Digestion Fractal v3 — ARKANI NEXUS")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--libro", help="Un archivo (txt, md, py, pdf, json)")
    g.add_argument("--carpeta", help="Carpeta completa (recursivo)")
    g.add_argument("--buscar", help="Consulta de prueba a la memoria")
    g.add_argument("--estado", action="store_true", help="Resumen de la memoria")
    ap.add_argument("--modelo", default=MODELO, help=f"Modelo Ollama (default {MODELO})")
    ap.add_argument("--desde", type=int, default=0, help="Fragmento inicial (con --libro)")
    ap.add_argument("--hasta", type=int, default=None, help="Fragmento final (con --libro)")
    ap.add_argument("--vigilar", type=int, default=0,
                    help="Con --carpeta: repetir cada N segundos (modo continuo)")
    ap.add_argument("--prueba", action="store_true",
                    help="Traduce y muestra, pero no guarda nada")
    ap.add_argument("-n", type=int, default=5, help="Resultados para --buscar")
    ap.add_argument("--indexar", action="store_true",
                    help="Modo rapido para codigo de proyectos: sin traducir a fractal, "
                         "solo ubicacion + embedding (miles de fragmentos por hora)")
    a = ap.parse_args()

    print("=" * 64)
    print(f"  DIGESTION FRACTAL v3.2 — {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    print(f"  NEXUS: {NEXUS_DIR}   Modelo: {a.modelo}   Embeddings: {MODELO_EMBED}")
    print("=" * 64)

    if not _HAY_CHROMA:
        print("[ERROR] chromadb no instalado. Dentro del venv:  pip install chromadb")
        sys.exit(1)

    if a.estado:
        for k, v in estado().items():
            print(f"  {k:22}: {v}")
        sys.exit(0)

    if not verificar_ollama(a.modelo):
        sys.exit(1)

    if a.buscar:
        for i, r in enumerate(buscar(a.buscar, a.n), 1):
            print(f"\n[{i}] similitud {r['similitud']}  —  {r['fuente']}")
            print(f"    nodo : {r['nodo']}")
            print(f"    texto: {r['texto'][:300]}")
        sys.exit(0)

    if a.libro:
        ruta = Path(a.libro).expanduser().resolve()
        if not ruta.exists():
            print(f"[ERROR] No existe: {ruta}")
            sys.exit(1)
        digerir_archivo(ruta, a.modelo, a.desde, a.hasta, prueba=a.prueba)
        sys.exit(0)

    carpeta = Path(a.carpeta).expanduser().resolve()
    if not carpeta.is_dir():
        print(f"[ERROR] No es una carpeta: {carpeta}")
        sys.exit(1)
    while True:
        recorrer_carpeta(carpeta, a.modelo, prueba=a.prueba, indexar=a.indexar)
        if not a.vigilar:
            break
        print(f"\n💤 Vigilando... siguiente revision en {a.vigilar}s (Ctrl+C para salir)")
        try:
            time.sleep(a.vigilar)
        except KeyboardInterrupt:
            break
