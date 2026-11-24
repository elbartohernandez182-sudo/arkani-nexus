#!/usr/bin/env python3
"""Rellena el índice del bibliotecario con los fragmentos que digestion_fractal RECHAZÓ.
   El filtro anti-invento descarta la traducción a fractal (bien: no entra basura al dataset),
   pero entonces ese texto tampoco queda buscable. Aquí se guarda el TEXTO ORIGINAL + embedding
   (bge-m3, sin LLM, rápido). No toca el dataset de alpha6. Lo ya guardado se salta.
   Uso:  cd /opt/arkani/NEXUS/NEXUS-LANG && venv/bin/python3 rellenar_indice.py --carpeta <carpeta>"""
import argparse, sys
from datetime import datetime
from pathlib import Path
sys.path.insert(0, "/opt/arkani/NEXUS/NEXUS-LANG")
import digestion_fractal as d

ap = argparse.ArgumentParser()
ap.add_argument("--carpeta", required=True)
a = ap.parse_args()
carpeta = Path(a.carpeta)
archivos = sorted(p for p in carpeta.rglob("*") if p.is_file() and p.suffix.lower() in d.EXTENSIONES
                  and not any(x in d.IGNORAR_DIRS for x in p.parts))
nuevos = ya = 0
for ruta in archivos:
    fuente = str(ruta)
    for idx, frag in enumerate(d.fragmentar(d.leer_archivo(ruta))):
        idf = d._id_fragmento(fuente, frag)
        if d.ya_digerido(idf):
            ya += 1; continue
        d.memoria().upsert(ids=[idf], embeddings=[d.embeber([frag])[0]], documents=[frag],
            metadatas=[{"fuente": fuente, "indice": idx, "nodo": "", "hash": idf, "nodos": 0,
                        "instruction": "", "modelo": "indice", "tipo": "documentacion",
                        "fecha": datetime.now().strftime("%Y-%m-%d %H:%M")}])
        nuevos += 1
print(f"✔ {len(archivos)} archivos · {nuevos} fragmentos agregados al índice · {ya} ya estaban")
print("RELLENO_OK")
