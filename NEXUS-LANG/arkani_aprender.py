"""
arkani_aprender.py — «aprender: archivo» de verdad  (APRENDER_V1)
Toma el archivo que subiste con 📎 (aunque haya quedado como temporal), lo guarda como permanente y mete
TODO su contenido, por secciones, a la memoria fractal (la misma que consulta Arkani al buscar), no solo 500 caracteres.
"""
import os, re, json, shutil, hashlib
from pathlib import Path
from datetime import datetime

MEMORIA_PERM_DIR = Path(os.path.expanduser("~/NEXUS/memoria_permanente/"))
PAPELERA_DIR = Path(os.path.expanduser("~/NEXUS/papelera/"))
INDICE_PATH = Path(os.path.expanduser("~/NEXUS/indice_archivos.json"))
TAM = 1400


def _indice():
    try:
        return json.loads(INDICE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {"permanentes": [], "papelera": []}


def _buscar(nombre):
    """Devuelve (ruta, meta, lista_donde_esta) del archivo subido más reciente con ese nombre."""
    n = nombre.strip().strip('"').strip("'").lower()
    idx = _indice()
    for lista in ("papelera", "permanentes"):
        for m in sorted(idx.get(lista, []), key=lambda x: x.get("fecha", ""), reverse=True):
            if m.get("nombre", "").lower() == n and Path(m.get("ruta", "")).is_file():
                return Path(m["ruta"]), m, lista
    for d in (PAPELERA_DIR, MEMORIA_PERM_DIR):
        hall = sorted((p for p in d.glob("*") if p.name.lower().endswith("_" + n.replace(" ", "_"))), reverse=True)
        if hall:
            return hall[0], None, None
    return None, None, None


def _leer(ruta, nombre):
    ext = Path(nombre).suffix.lower()
    if ext == ".pdf":
        try:
            from pypdf import PdfReader
            return "\n".join((p.extract_text() or "") for p in PdfReader(str(ruta)).pages)
        except Exception:
            pass
    if ext == ".docx":
        try:
            import docx
            return "\n".join(p.text for p in docx.Document(str(ruta)).paragraphs)
        except Exception:
            pass
    return ruta.read_text(encoding="utf-8", errors="replace")


def _trozos(texto):
    """Corta por títulos (#) y, si una sección es larga, por párrafos de ~TAM caracteres."""
    secciones, actual, titulo = [], [], ""
    for l in texto.splitlines():
        if re.match(r"^#{1,4}\s", l) and actual:
            secciones.append((titulo, "\n".join(actual).strip())); actual = []
        if re.match(r"^#{1,4}\s", l):
            titulo = l.lstrip("# ").strip()
        actual.append(l)
    if actual:
        secciones.append((titulo, "\n".join(actual).strip()))
    trozos = []
    for t, s in secciones:
        while s:
            corte = s.rfind("\n", 0, TAM) if len(s) > TAM else len(s)
            corte = corte if corte > TAM // 3 else min(TAM, len(s))
            if s[:corte].strip():
                trozos.append((t, s[:corte].strip()))
            s = s[corte:].strip()
    return trozos


def aprender_archivo(nombre, engine=None):
    nombre = (nombre or "").strip()
    if not nombre:
        return "¿Qué archivo aprendo? Súbelo con 📎 y luego escribe: aprender: nombre_del_archivo"
    ruta, meta, lista = _buscar(nombre)
    if not ruta:
        return (f"No encuentro «{nombre}» entre los archivos que me has subido. Súbelo con 📎 y luego escribe "
                f"aprender: {nombre}")
    texto = _leer(ruta, nombre)
    trozos = _trozos(texto)
    if not trozos:
        return f"«{nombre}» está vacío o no lo pude leer."
    try:
        from digestion_fractal import memoria, embeber
        col = memoria()
        base = "archivo_" + hashlib.sha1(nombre.lower().encode()).hexdigest()[:10]
        viejos = col.get(where={"nombre_archivo": nombre.lower()}, include=[])
        if viejos.get("ids"):
            col.delete(ids=viejos["ids"])                      # re-aprender = reemplazar la versión anterior
        docs = [f"ARCHIVO APRENDIDO: {nombre}" + (f" · {t}" if t else "") + f"\n{s}" for t, s in trozos]
        for i in range(0, len(docs), 16):
            parte = docs[i:i + 16]
            col.upsert(ids=[f"{base}_{i + k}" for k in range(len(parte))], documents=parte, embeddings=embeber(parte),
                       metadatas=[{"fuente": "archivo_aprendido", "tipo": "constructor", "nodo": "",
                                   "nombre_archivo": nombre.lower(), "fecha": datetime.now().isoformat(timespec="seconds")}
                                  for _ in parte])
    except Exception as e:
        return f"Leí «{nombre}» pero no pude guardarlo en la memoria fractal: {e}"
    # queda como permanente (ya no se borra en 30 días)
    try:
        MEMORIA_PERM_DIR.mkdir(parents=True, exist_ok=True)
        destino = MEMORIA_PERM_DIR / ruta.name
        if ruta.parent.resolve() != MEMORIA_PERM_DIR.resolve():
            shutil.copy2(ruta, destino)
        idx = _indice()
        if meta and lista == "papelera":
            idx["papelera"] = [m for m in idx["papelera"] if m.get("ruta") != meta.get("ruta")]
        m2 = dict(meta or {"nombre": nombre, "archivo": destino.name})
        m2.update({"ruta": str(destino), "aprende": True, "expira": None, "chars": len(texto),
                   "fragmentos": len(trozos), "fecha": datetime.now().isoformat()})
        idx["permanentes"] = [m for m in idx.get("permanentes", []) if m.get("nombre", "").lower() != nombre.lower()] + [m2]
        INDICE_PATH.write_text(json.dumps(idx, indent=2, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
    return (f"🧠 Aprendí «{nombre}»: {len(texto):,} caracteres en {len(trozos)} fragmentos, guardados en mi memoria fractal "
            f"y como archivo permanente. Ya puedo consultarlo cuando me preguntes sobre esto.")
