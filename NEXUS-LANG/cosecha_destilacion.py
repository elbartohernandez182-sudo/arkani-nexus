#!/usr/bin/env python3
"""
cosecha_destilacion.py — Fase A de la destilación: los maestros enseñan
======================================================================
Protocolo Wardenclyffe — ARKANI NEXUS

Mientras tú trabajas, los maestros generan material de enseñanza para el
futuro alumno (arkani-mini):

  1. TEXTO (maestro: qwen3:14b)
     Por cada concepto de la memoria fractal, qwen3 escribe preguntas y
     respuestas BASADAS SOLO en ese fragmento. Aduana:
       - toda cifra de la respuesta debe estar en el fragmento original
       - la respuesta debe parecerse en significado al fragmento (bge-m3)
       - se descartan respuestas vacías, evasivas o demasiado cortas
     Lo aprobado va a: memoria_fractal/destilacion/dataset_destilacion.jsonl

  2. IMÁGENES (maestro: MedGemma 4B con visión)
     Toma un corte representativo de cada serie DICOM de NEXUS-RAD, le da el
     contexto (plano, secuencia, región) y MedGemma describe los hallazgos.
     ESTO NO SE USA PARA ENTRENAR hasta que un radiólogo lo revise: queda en
     memoria_fractal/destilacion/revision_medgemma.jsonl con estado "pendiente".

Uso:
  python3 cosecha_destilacion.py --horas 8                 # texto + imágenes
  python3 cosecha_destilacion.py --horas 8 --solo-texto
  python3 cosecha_destilacion.py --estado                  # cuánto se ha cosechado
  python3 cosecha_destilacion.py --muestra 5               # ver ejemplos cosechados
"""

import os
import re
import sys
import json
import time
import base64
import argparse
import hashlib
from pathlib import Path
from datetime import datetime

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from digestion_fractal import memoria, embeber, NEXUS_DIR

OLLAMA = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
MAESTRO_TEXTO = os.environ.get("ARKANI_MAESTRO_TEXTO", "qwen3:14b")
MAESTRO_VISION = os.environ.get("ARKANI_MAESTRO_VISION", "medgemma-vision:4b")

DIR = NEXUS_DIR / "memoria_fractal" / "destilacion"
DATASET = DIR / "dataset_destilacion.jsonl"
REVISION = DIR / "revision_medgemma.jsonl"
REGISTRO = DIR / "cosecha_registro.json"
IMGS = DIR / "imagenes"
DICOM_DIR = NEXUS_DIR / "NEXUS-RAD"
SIMILITUD_MIN = 0.45

SISTEMA_TEXTO = """Eres un maestro que prepara material de estudio para un asistente llamado ARKANI.
Te doy un FRAGMENTO de texto. Escribe de 1 a 3 pares de pregunta y respuesta en español
que se respondan SOLO con la información del fragmento.
Reglas:
- No agregues datos, cifras, nombres ni fechas que no estén en el fragmento.
- Respuestas claras y completas (1 a 4 oraciones), sin decir "según el fragmento".
- Si el fragmento no tiene información útil (menús, basura, encabezados), responde solo: NADA
Formato exacto:
PREGUNTA: ...
RESPUESTA: ...
PREGUNTA: ...
RESPUESTA: ..."""


def _log(msg):
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)


def _cargar_json(ruta, defecto):
    try:
        return json.loads(Path(ruta).read_text(encoding="utf-8"))
    except Exception:
        return defecto


def _guardar_json(ruta, datos):
    tmp = Path(str(ruta) + ".tmp")
    tmp.write_text(json.dumps(datos, ensure_ascii=False), encoding="utf-8")
    tmp.replace(ruta)


def _agregar_jsonl(ruta, registro):
    with open(ruta, "a", encoding="utf-8") as f:
        f.write(json.dumps(registro, ensure_ascii=False) + "\n")


def _chat(modelo, mensajes, temperatura=0.4, prediccion=1200):
    payload = {"model": modelo, "messages": mensajes, "stream": False, "think": False,
               "options": {"temperature": temperatura, "num_ctx": 8192, "num_predict": prediccion}}
    r = requests.post(f"{OLLAMA}/api/chat", json=payload, timeout=600)
    if r.status_code == 400 and "think" in r.text.lower():
        payload.pop("think")
        r = requests.post(f"{OLLAMA}/api/chat", json=payload, timeout=600)
    r.raise_for_status()
    texto = r.json().get("message", {}).get("content", "")
    return re.sub(r"<think>.*?</think>", "", texto, flags=re.S).strip()


# ─────────────────────────────────────────────────────────────────────────────
# ADUANA DEL TEXTO
# ─────────────────────────────────────────────────────────────────────────────

def _numeros(texto):
    return [float(n.replace(",", ".")) for n in re.findall(r"\d+(?:[.,]\d+)?", texto or "")]


def _cifras_inventadas(respuesta, fuente):
    base = _numeros(fuente)
    malas = []
    for x in _numeros(respuesta):
        if x.is_integer() and 0 <= x <= 9:
            continue
        # enteros (años, conteos, medidas): exactos · decimales: tolerancia de redondeo
        if not any((x == p) if (x.is_integer() and p.is_integer())
                   else abs(x - p) <= max(0.05, 0.005 * abs(p)) for p in base):
            malas.append(x)
    return malas


def _coseno(a, b):
    num = sum(x * y for x, y in zip(a, b))
    da = sum(x * x for x in a) ** 0.5
    db = sum(y * y for y in b) ** 0.5
    return num / (da * db) if da and db else 0.0


EVASIVAS = re.compile(r"no (se|sé|tengo|puedo)|no hay informaci|no se menciona|no se especifica|"
                      r"el fragmento no|no está claro", re.I)


def _pares(texto):
    pares = re.findall(r"PREGUNTA\s*:\s*(.+?)\s*\n\s*RESPUESTA\s*:\s*(.+?)(?=\n\s*PREGUNTA\s*:|\Z)",
                       texto, re.S | re.I)
    return [(p.strip(), " ".join(r.split())) for p, r in pares]


def revisar_par(pregunta, respuesta, fragmento, emb_fragmento):
    if not (10 <= len(pregunta) <= 250) or not (25 <= len(respuesta) <= 1200):
        return "longitud fuera de rango"
    if EVASIVAS.search(respuesta):
        return "respuesta evasiva"
    inventadas = _cifras_inventadas(respuesta, fragmento)
    if inventadas:
        return f"cifras que no estan en la fuente: {inventadas[:5]}"
    sim = _coseno(embeber([respuesta])[0], emb_fragmento)
    if sim < SIMILITUD_MIN:
        return f"se aleja del fragmento (similitud {sim:.2f})"
    return None


# ─────────────────────────────────────────────────────────────────────────────
# COSECHA DE TEXTO (qwen3)
# ─────────────────────────────────────────────────────────────────────────────

def cosechar_texto(fin: float, reg: dict) -> dict:
    col = memoria()
    datos = {"ids": [], "documents": [], "metadatas": []}   # PARCHE_PAGINAS (12 nov): leer por páginas
    _desde, _total = 0, col.count()
    while _desde < _total:
        _pag = col.get(include=["documents", "metadatas"], limit=2000, offset=_desde)
        if not _pag["ids"]:
            break
        for _k in datos:
            datos[_k].extend(_pag[_k])
        _desde += len(_pag["ids"])
    clave = "texto" if MAESTRO_TEXTO == "qwen3:14b" else f"texto:{MAESTRO_TEXTO}"
    hechos = set(reg.get(clave, []))
    pendientes = [(i, d, m) for i, d, m in zip(datos["ids"], datos["documents"], datos["metadatas"])
                  if i not in hechos and d and len(d) >= 150]
    _log(f"TEXTO · maestro {MAESTRO_TEXTO} · {len(pendientes)} conceptos por cosechar "
         f"({len(hechos)} ya cosechados)")
    stats = {"fragmentos": 0, "aprobados": 0, "rechazados": 0}
    for id_frag, doc, meta in pendientes:
        if time.time() > fin:
            _log("⏰ tiempo cumplido (texto)")
            break
        fuente = Path(str(meta.get("fuente", ""))).name
        tipo = meta.get("tipo", "texto")
        try:
            salida = _chat(MAESTRO_TEXTO, [{"role": "system", "content": SISTEMA_TEXTO},
                                            {"role": "user", "content": f"FRAGMENTO ({fuente}):\n{doc}"}])
        except Exception as e:
            _log(f"⚠ Ollama: {e}; espero 30 s")
            time.sleep(30)
            continue
        stats["fragmentos"] += 1
        if salida.strip().upper().startswith("NADA"):
            reg.setdefault(clave, []).append(id_frag)
            continue
        emb_frag = embeber([doc])[0]
        for pregunta, respuesta in _pares(salida)[:3]:
            motivo = revisar_par(pregunta, respuesta, doc, emb_frag)
            if motivo:
                stats["rechazados"] += 1
                continue
            _agregar_jsonl(DATASET, {
                "instruction": pregunta, "output": respuesta, "maestro": MAESTRO_TEXTO,
                "tipo": tipo, "fuente": fuente, "concepto": id_frag,
                "nodo_fractal": meta.get("nodo", ""),
                "fecha": datetime.now().isoformat(timespec="seconds")})
            stats["aprobados"] += 1
        reg.setdefault(clave, []).append(id_frag)
        _guardar_json(REGISTRO, reg)
        if stats["fragmentos"] % 10 == 0:
            _log(f"   {stats['fragmentos']} fragmentos · {stats['aprobados']} pares aprobados · "
                 f"{stats['rechazados']} rechazados")
    return stats


# ─────────────────────────────────────────────────────────────────────────────
# COSECHA DE IMÁGENES (MedGemma) → cola de REVISIÓN del radiólogo
# ─────────────────────────────────────────────────────────────────────────────

def _plano(ds):
    try:
        o = [float(x) for x in ds.ImageOrientationPatient]
        fila, col = o[:3], o[3:]
        normal = [fila[1] * col[2] - fila[2] * col[1], fila[2] * col[0] - fila[0] * col[2],
                  fila[0] * col[1] - fila[1] * col[0]]
        eje = max(range(3), key=lambda i: abs(normal[i]))
        return ["SAGITAL", "CORONAL", "AXIAL"][eje]
    except Exception:
        return "plano no determinado"


def _png_de(ds):
    import numpy as np
    from PIL import Image
    from pydicom.pixels import apply_voi_lut
    img = apply_voi_lut(ds.pixel_array, ds).astype(float)
    if img.ndim == 3:                                   # multicuadro: tomar el del medio
        img = img[img.shape[0] // 2]
    img = (255 * (img - img.min()) / (img.max() - img.min() + 1e-6)).astype(np.uint8)
    return Image.fromarray(img)


def cosechar_imagenes(fin: float, reg: dict) -> dict:
    try:
        import pydicom
    except ImportError:
        _log("IMÁGENES: falta pydicom en este entorno (pip install pydicom pylibjpeg "
             "pylibjpeg-libjpeg pylibjpeg-openjpeg). Omito imágenes.")
        return {"series": 0}
    series = {}
    for f in DICOM_DIR.rglob("*.dcm"):
        try:
            ds = pydicom.dcmread(str(f), stop_before_pixels=True)
            series.setdefault(str(ds.get("SeriesInstanceUID", f.parent)), []).append(
                (int(ds.get("InstanceNumber", 0) or 0), f))
        except Exception:
            continue
    hechas = set(reg.get("imagenes", []))
    pendientes = {k: v for k, v in series.items() if k not in hechas}
    _log(f"IMÁGENES · maestro {MAESTRO_VISION} · {len(pendientes)} series por describir")
    IMGS.mkdir(parents=True, exist_ok=True)
    stats = {"series": 0}
    for uid, cortes in pendientes.items():
        if time.time() > fin:
            _log("⏰ tiempo cumplido (imágenes)")
            break
        cortes.sort()
        _, archivo = cortes[len(cortes) // 2]
        try:
            ds = pydicom.dcmread(str(archivo))
            png = IMGS / f"{hashlib.sha1(uid.encode()).hexdigest()[:16]}.png"
            _png_de(ds).save(png)
            plano = _plano(ds)
            contexto = (f"Esta imagen es un corte {plano} de {ds.get('Modality', '')} "
                        f"({ds.get('StudyDescription', '')} / {ds.get('SeriesDescription', '')}). "
                        f"Describe en español SOLO los hallazgos que observas en esta imagen "
                        f"(anatomía visible, señal o densidad, alteraciones). No concluyas que el "
                        f"estudio es normal: es un solo corte.")
            b64 = base64.b64encode(png.read_bytes()).decode()
            texto = _chat(MAESTRO_VISION, [{"role": "user", "content": contexto, "images": [b64]}],
                          temperatura=0.2, prediccion=800)
        except Exception as e:
            _log(f"⚠ serie {uid[-12:]}: {e}")
            reg.setdefault("imagenes", []).append(uid)
            continue
        _agregar_jsonl(REVISION, {
            "estado": "pendiente", "imagen": str(png), "contexto": contexto,
            "descripcion_medgemma": texto, "modalidad": str(ds.get("Modality", "")),
            "serie": str(ds.get("SeriesDescription", "")), "plano": plano,
            "maestro": MAESTRO_VISION, "fecha": datetime.now().isoformat(timespec="seconds"),
            "nota": "NO usar para entrenar hasta revisión del radiólogo"})
        reg.setdefault("imagenes", []).append(uid)
        _guardar_json(REGISTRO, reg)
        stats["series"] += 1
        _log(f"   {stats['series']} series descritas ({plano}, {ds.get('SeriesDescription', '')})")
    return stats


# ─────────────────────────────────────────────────────────────────────────────

def estado():
    n = sum(1 for _ in open(DATASET, encoding="utf-8")) if DATASET.exists() else 0
    rev = [json.loads(l) for l in open(REVISION, encoding="utf-8")] if REVISION.exists() else []
    reg = _cargar_json(REGISTRO, {})
    print(f"Pares de enseñanza aprobados (texto): {n}")
    print(f"Conceptos ya cosechados: {len(reg.get('texto', []))} de {memoria().count()}")
    print(f"Descripciones MedGemma: {len(rev)} "
          f"({sum(1 for r in rev if r.get('estado') == 'pendiente')} pendientes de revisión)")
    print(f"Archivos: {DIR}")


def muestra(n):
    if not DATASET.exists():
        print("Todavía no hay pares cosechados.")
        return
    lineas = open(DATASET, encoding="utf-8").read().splitlines()
    for l in lineas[-n:]:
        r = json.loads(l)
        print(f"\n[{r['fuente']}]\nP: {r['instruction']}\nR: {r['output']}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Cosecha de destilación — ARKANI")
    ap.add_argument("--horas", type=float, default=8)
    ap.add_argument("--solo-texto", action="store_true")
    ap.add_argument("--solo-imagenes", action="store_true")
    ap.add_argument("--estado", action="store_true")
    ap.add_argument("--muestra", type=int, default=0)
    a = ap.parse_args()
    DIR.mkdir(parents=True, exist_ok=True)
    if a.estado:
        estado(); sys.exit(0)
    if a.muestra:
        muestra(a.muestra); sys.exit(0)

    fin = time.time() + a.horas * 3600
    reg = _cargar_json(REGISTRO, {})
    _log(f"═══ COSECHA DE DESTILACIÓN · límite {a.horas} h ═══")
    if not a.solo_imagenes:
        s = cosechar_texto(fin, reg)
        _log(f"TEXTO listo: {s}")
    if not a.solo_texto and time.time() < fin:
        s = cosechar_imagenes(fin, reg)
        _log(f"IMÁGENES listo: {s}")
    _log("═══ FIN ═══")
    estado()
