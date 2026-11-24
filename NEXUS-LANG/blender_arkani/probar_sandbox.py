#!/usr/bin/env python3
"""probar_sandbox.py — prueba el sandbox con una lección conocida (banca de parque). No usa la GPU ni a ningún maestro."""
from pathlib import Path
import blender_comun as B
aqui = Path(__file__).resolve().parent / "ejemplo"
ok, r = B.correr((aqui / "modulo.py").read_text(), (aqui / "pruebas.py").read_text())
print(r); print("✅ SANDBOX DE BLENDER FUNCIONA" if ok else "❌ El sandbox falló (arriba está el motivo)")
mal = "import bpy\nbpy.ops.mesh.primitive_cube_add()\nbpy.ops.export_scene.gltf(filepath='/salida/escena.glb', export_format='GLB')"
ok2, r2 = B.correr(mal, "import bpy\nassert 'Mesa' in bpy.data.objects\nassert len(bpy.data.objects) == 3")
print("✅ y detecta pruebas que no pasan" if not ok2 else "❌ dejó pasar una lección mala")
