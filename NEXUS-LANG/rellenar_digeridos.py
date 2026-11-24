#!/usr/bin/env python3
"""rellenar_digeridos.py — FASE 0 · prevención de la biblioteca (lo llama ciclo_maestros.sh al final)
Para los archivos que la digestión YA procesó en las últimas N horas y en los que rechazó fragmentos,
guarda el TEXTO ORIGINAL de esos fragmentos + su embedding (bge-m3, sin LLM), para que el bibliotecario
los encuentre. No toca el dataset. No se adelanta a la digestión: los archivos que todavía no pasan por
ella se dejan en paz (si se rellenaran antes, la digestión los saltaría y nunca se traducirían a fractal).
Uso:  cd /opt/arkani/NEXUS/NEXUS-LANG && venv/bin/python3 rellenar_digeridos.py [--horas 26] [--simular]"""
import argparse
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def main(argv=None, d=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--horas", type=float, default=26, help="archivos digeridos en las últimas N horas")
    ap.add_argument("--simular", action="store_true", help="solo cuenta; no escribe nada")
    a = ap.parse_args(argv)
    if d is None:
        import digestion_fractal as d
    limite = datetime.now() - timedelta(hours=a.horas)
    registro = d._cargar_registro()
    archivos = []
    for clave, info in registro.items():
        try:
            fecha = datetime.strptime(str(info.get("fecha", "")), "%Y-%m-%d %H:%M")
        except ValueError:
            continue
        ruta = Path(clave)
        if (fecha >= limite and int(info.get("rechazados", 0) or 0) > 0 and ruta.is_file()
                and ruta.suffix.lower() in d.EXTENSIONES and info.get("firma") == d._firma(ruta)):
            archivos.append(ruta)
    nuevos = ya = fallos = 0
    for ruta in sorted(archivos):
        fuente = str(ruta)
        try:
            fragmentos = d.fragmentar(d.leer_archivo(ruta))
        except Exception as e:
            print(f"  [WARN] no pude leer {ruta.name}: {e}")
            fallos += 1
            continue
        for idx, frag in enumerate(fragmentos):
            idf = d._id_fragmento(fuente, frag)
            if d.ya_digerido(idf):
                ya += 1
                continue
            if a.simular:
                nuevos += 1
                continue
            try:
                d.memoria().upsert(ids=[idf], embeddings=[d.embeber([frag])[0]], documents=[frag],
                                   metadatas=[{"fuente": fuente, "indice": idx, "nodo": "", "hash": idf, "nodos": 0,
                                               "instruction": "", "modelo": "indice", "tipo": "documentacion",
                                               "fecha": datetime.now().strftime("%Y-%m-%d %H:%M")}])
                nuevos += 1
            except Exception as e:
                fallos += 1
                print(f"  [WARN] {ruta.name} fragmento {idx}: {e}")
    print(f"✔ relleno: {len(archivos)} archivos digeridos en las últimas {a.horas:g} h con rechazos · "
          f"{nuevos} fragmentos {'por agregar' if a.simular else 'agregados'} · {ya} ya estaban · {fallos} fallos")
    print("RELLENO_DIGERIDOS_OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
