#!/usr/bin/env python3
"""Agrega la cosecha de Blender (1 h, Qwen 3.8) al ciclo nocturno, justo después de la cosecha de código.
  python3 instalar_ciclo_blender.py --revisar | (aplicar) | --deshacer"""
import sys, shutil, subprocess
from pathlib import Path
C = Path("/opt/arkani/NEXUS/NEXUS-LANG/ciclo_maestros.sh"); MARCA = "# BLENDER_ARKANI"
LINEA = ("( cd /opt/arkani/NEXUS/NEXUS-LANG/blender_arkani && ARKANI_MAESTRO_CODIGO=qwen3.8:27b "
         "timeout 70m python3 cosecha_blender.py --horas 1 )   " + MARCA)
t = C.read_text(encoding="utf-8"); L = t.splitlines()
if "--deshacer" in sys.argv:
    C.write_text("\n".join(l for l in L if MARCA not in l) + "\n", encoding="utf-8"); print("↩ Quitada la cosecha de Blender del ciclo."); sys.exit()
if MARCA in t:
    sys.exit("ℹ Ya estaba instalada.")
i = next((k for k, l in enumerate(L) if "cosecha_codigo.py" in l and not l.lstrip().startswith("#")), None)
if i is None:
    sys.exit("❌ No encontré la línea de cosecha_codigo.py en ciclo_maestros.sh: no toco nada.")
print(f"Después de la línea {i + 1}:\n   {L[i].strip()}\nse agregaría:\n   {LINEA}")
if "--revisar" in sys.argv:
    sys.exit("✔ Revisión terminada (no se cambió nada).")
shutil.copy2(C, C.with_name(C.name + ".antes_blender"))
L.insert(i + 1, LINEA); C.write_text("\n".join(L) + "\n", encoding="utf-8")
if subprocess.run(["bash", "-n", str(C)]).returncode != 0:
    shutil.copy2(C.with_name(C.name + ".antes_blender"), C); sys.exit("❌ Error de sintaxis: restauré el respaldo.")
print("✅ Instalada (respaldo: ciclo_maestros.sh.antes_blender)")
