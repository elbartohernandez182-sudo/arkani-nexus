import os, bpy
nombres = {o.name for o in bpy.data.objects}
assert {"Asiento", "Respaldo"} <= nombres, nombres
assert sum(1 for n in nombres if n.startswith("Pata_")) == 4
assert bpy.data.materials.get("Madera") is not None
assert os.path.exists("/salida/escena.glb")
