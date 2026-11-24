#!/usr/bin/env python3
"""Repara la biblioteca de Arkani (chromadb) cuando el índice vectorial truena (segfault).
   - Lee textos + metadatos DIRECTO del SQLite (sin tocar el índice dañado).
   - Recalcula los embeddings con bge-m3 (sin LLM; no se pierde la traducción fractal: va en los metadatos).
   - Arma una colección nueva aparte, la prueba en un proceso separado y solo entonces la cambia.
   - La vieja queda como chroma.danado_FECHA (no se borra nada).
   Uso (con Arkani detenido):  cd /opt/arkani/NEXUS/NEXUS-LANG && venv/bin/python3 reparar_biblioteca.py"""
import json, shutil, sqlite3, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import digestion_fractal as d

VIEJA = Path(d.CHROMA_DIR); NUEVA = VIEJA.with_name("chroma.nuevo")
LOTE = 32

def leer_sqlite():
    db = sqlite3.connect(f"file:{VIEJA / 'chroma.sqlite3'}?mode=ro", uri=True)
    cols = [r[0] for r in db.execute("SELECT name FROM collections")]
    print(f"Colecciones encontradas: {cols}")
    otras = [c for c in cols if c != d.COLECCION]
    if otras:
        sys.exit(f"⚠ Hay otras colecciones ({otras}). No sigo para no perderlas: mándale esto a Claude.")
    filas = db.execute("""
        SELECT e.id, e.embedding_id, m.key, m.string_value, m.int_value, m.float_value, m.bool_value
        FROM embeddings e
        JOIN segments s ON e.segment_id = s.id
        JOIN collections c ON s.collection = c.id
        LEFT JOIN embedding_metadata m ON m.id = e.id
        WHERE c.name = ?""", (d.COLECCION,)).fetchall()
    reg = {}
    for _, eid, k, sv, iv, fv, bv in filas:
        r = reg.setdefault(eid, {"doc": None, "meta": {}})
        if k is None: continue
        v = sv if sv is not None else iv if iv is not None else fv if fv is not None else (bool(bv) if bv is not None else None)
        if k == "chroma:document": r["doc"] = v
        elif not k.startswith("chroma:") and v is not None: r["meta"][k] = v
    return [(i, r["doc"], r["meta"]) for i, r in reg.items() if r["doc"]]

def main():
    if subprocess.run(["pgrep", "-f", "arkani_web|digestion_fractal|rellenar_indice|cosecha_"],
                      capture_output=True).returncode == 0:
        sys.exit("⚠ Hay procesos usando la biblioteca. Primero:  arkani detener   (y que no corra el ciclo nocturno)")
    regs = leer_sqlite()
    print(f"📚 {len(regs)} fragmentos leídos del SQLite")
    if not regs: sys.exit("No encontré fragmentos; no toqué nada.")
    if NUEVA.exists(): shutil.rmtree(NUEVA)
    import chromadb
    from chromadb.config import Settings
    col = chromadb.PersistentClient(path=str(NUEVA), settings=Settings(anonymized_telemetry=False)) \
        .get_or_create_collection(d.COLECCION, metadata={"hnsw:space": "cosine"})
    t0 = time.time()
    for a in range(0, len(regs), LOTE):
        b = regs[a:a + LOTE]
        col.upsert(ids=[x[0] for x in b], documents=[x[1] for x in b], metadatas=[x[2] or {"fuente": ""} for x in b],
                   embeddings=d.embeber([x[1] for x in b]))
        if (a // LOTE) % 20 == 0:
            print(f"   {a + len(b)}/{len(regs)}  ({time.time() - t0:.0f}s)", flush=True)
    print(f"✔ Colección nueva: {col.count()} fragmentos")
    del col
    prueba = (f"import chromadb;from chromadb.config import Settings;"
              f"c=chromadb.PersistentClient(path={str(NUEVA)!r},settings=Settings(anonymized_telemetry=False)).get_collection({d.COLECCION!r});"
              f"e=c.get(limit=1,include=['embeddings'])['embeddings'][0];"
              f"r=c.query(query_embeddings=[list(e)],n_results=3);print('PRUEBA', len(r['ids'][0]))")
    p = subprocess.run([sys.executable, "-c", prueba], capture_output=True, text=True)
    if p.returncode != 0 or "PRUEBA" not in p.stdout:
        sys.exit(f"⚠ La colección nueva no pasó la prueba (código {p.returncode}). NO cambié nada.\n{p.stderr[-800:]}")
    resp = VIEJA.with_name(f"chroma.danado_{time.strftime('%Y%m%d_%H%M')}")
    VIEJA.rename(resp); NUEVA.rename(VIEJA)
    print(f"🔁 Cambiada. La dañada quedó en {resp}")
    print("BIBLIOTECA_REPARADA")

if __name__ == "__main__":
    main()
