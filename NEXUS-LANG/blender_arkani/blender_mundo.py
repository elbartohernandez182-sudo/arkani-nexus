#!/usr/bin/env python3
"""
blender_mundo.py — NEXUS-WORLD: pídele a Arkani un objeto 3D y te deja el .glb en Blender/objetos/
  python3 blender_mundo.py "una farola estilo cyberpunk con luz azul"
  python3 blender_mundo.py "una banca de parque" --modelo qwen3.8:27b      (modo profundo: más preciso, más lento)
El script corre en el sandbox (sin red ni permisos). Deja: objetos/<nombre>.glb y objetos/<nombre>.py (el script, editable).
"""
import re, sys, argparse
from pathlib import Path
import blender_comun as B

OBJETOS = Path("/home/cesar/NEXUS/NEXUS-WORLD/Blender/objetos")


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("pedido"); ap.add_argument("--modelo", default="arkani:latest")
    ap.add_argument("--nombre", default=None); ap.add_argument("--carpeta", default=str(OBJETOS))
    a = ap.parse_args()
    if B.ocupado_gpu():
        sys.exit("⏸ Ahora se está entrenando o graduando un motor: intenta cuando termine.")
    nombre = a.nombre or re.sub(r"[^\w]+", "_", a.pedido.lower()).strip("_")[:40]
    destino = Path(a.carpeta) / f"{nombre}.glb"
    print(f"🧊 {a.pedido}  →  {destino}")
    ok, modulo, pruebas, n = B.resolver(a.modelo, a.pedido, guardar_glb=destino)
    if ok:
        destino.with_suffix(".py").write_text(modulo, encoding="utf-8")
        print(f"✅ Listo en {n} intento(s): {destino}\n   Script editable: {destino.with_suffix('.py')}")
    else:
        print("❌ No salió en 3 intentos. Prueba con --modelo qwen3.8:27b o un pedido más sencillo.")


if __name__ == "__main__":
    main()
