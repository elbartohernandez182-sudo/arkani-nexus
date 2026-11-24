#!/usr/bin/env python3
"""
cosecha_blender.py — lecciones de Blender 5.2 VERIFICADAS (igual que cosecha_codigo, pero con Blender de verdad)
  proponente (llama3.1:8b) inventa un pedido concreto → maestro (Qwen 3.8) escribe script + pruebas →
  el sandbox de Blender lo corre y reimporta el .glb → solo lo que pasa se guarda en dataset_blender.jsonl
Uso:  python3 cosecha_blender.py --horas 1          (maestro: ARKANI_MAESTRO_CODIGO, por defecto qwen3.8:27b)
"""
import os, sys, json, time, random, argparse
from datetime import datetime
from pathlib import Path
import blender_comun as B

D = Path("/opt/arkani/NEXUS/memoria_fractal/destilacion")
DATASET, PEDIDOS = D / "dataset_blender.jsonl", D / "pedidos_blender.jsonl"
MAESTRO = os.environ.get("ARKANI_MAESTRO_CODIGO", "qwen3.8:27b")
PROPONENTE = os.environ.get("ARKANI_PROPONENTE", "llama3.1:8b")
TEMAS = ["mueble low-poly para una sala (silla, mesa, sillón, librero)", "elementos de parque (banca, farola, bote de basura, fuente)",
         "árboles y plantas low-poly con tronco y copa", "rocas y terreno sencillo (plano con desplazamiento por vértices)",
         "edificio o casa con puertas y ventanas hechas de primitivas", "puesto de mercado con toldo y mostrador",
         "avatar humanoide básico low-poly hecho de primitivas, con nombres por parte del cuerpo",
         "letrero con texto convertido a malla", "materiales de colores con Principled BSDF (metal, rugosidad, emisión)",
         "modificadores aplicados: bevel, array, mirror, solidify, subdivision", "portal o arco con anillo (torus) y columnas",
         "escena de sala de chat virtual: piso, paredes, asientos en círculo", "objetos repetidos en patrón (cuadrícula, círculo) con bucles",
         "malla creada vértice por vértice con bmesh (pirámide, prisma, escalera)", "animación sencilla con keyframes (rotación, rebote) exportable a glTF",
         "jerarquía padre-hijo (un auto de juguete con llantas como hijas)", "reducción de polígonos con decimate para versión ligera (LOD)",
         "vehículo low-poly (bicicleta, auto, patineta)", "objeto de escritorio (lámpara, laptop, taza)", "colección organizada de objetos con nombres y colecciones"]


def log(m):
    print(f"[{datetime.now():%H:%M:%S}] {m}", flush=True)


def proponer(tema, vistos):
    for _ in range(3):
        p = B.pedir(PROPONENTE, "Inventa UN pedido corto (una sola oración de máximo 30 palabras, en español) para un script "
                    f"de Blender sobre el tema: {tema}. Reglas: de 2 a 6 piezas, solo formas básicas (cubo, cilindro, esfera, "
                    "cono, toro, plano) y colores lisos; sin fuentes de letra, sin texturas de imagen, sin vidrio ni transparencias, "
                    "sin luces ni cámara. Di cómo se llama cada pieza. Responde solo el pedido.", temperatura=0.8, limite=300)
        p = p.strip().strip('"').splitlines()[0][:240] if p.strip() else ""
        if 20 < len(p) and len(p.split()) <= 45 and p not in vistos:
            return p
    return None


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--horas", type=float, default=1.0)
    a = ap.parse_args(); fin = time.time() + a.horas * 3600
    vistos = {json.loads(l).get("pedido") for l in PEDIDOS.open(encoding="utf-8")} if PEDIDOS.exists() else set()
    ok_n = mal_n = 0
    log(f"🧊 Cosecha Blender · maestro {MAESTRO} · proponente {PROPONENTE} · {a.horas} h")
    while time.time() < fin:
        if B.ocupado_gpu():
            log("⏸ Hay entrenamiento o graduación: la cosecha de Blender se detiene."); break
        tema = random.choice(TEMAS)
        pedido = proponer(tema, vistos)
        if not pedido:
            continue
        vistos.add(pedido); log(f"📝 {pedido}")
        t0 = time.time()
        try:
            ok, modulo, pruebas, n = B.resolver(MAESTRO, pedido, log=log)
        except Exception as e:
            log(f"   ⚠ {e}"); ok, modulo, pruebas, n = False, None, None, 0
        with PEDIDOS.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"pedido": pedido, "tema": tema, "ok": ok, "fecha": datetime.now().isoformat(timespec="seconds")}, ensure_ascii=False) + "\n")
        if ok:
            ok_n += 1
            with DATASET.open("a", encoding="utf-8") as f:
                f.write(json.dumps({"instruction": f"Escribe un script de Blender 5.2 (bpy) que haga: {pedido}",
                                    "output": f"```python\n{modulo}\n```", "pruebas": pruebas, "origen": f"blender:{MAESTRO}",
                                    "tema": tema, "intentos": n, "segundos": round(time.time() - t0),
                                    "fecha": datetime.now().isoformat(timespec="seconds")}, ensure_ascii=False) + "\n")
        else:
            mal_n += 1
        log(f"   (verificados {ok_n} · fallidos {mal_n})")
    total = sum(1 for _ in DATASET.open(encoding="utf-8")) if DATASET.exists() else 0
    log(f"🏁 Lecciones de Blender VERIFICADAS en total: {total}")


if __name__ == "__main__":
    main()
