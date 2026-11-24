import bpy
# Banca de parque low-poly: asiento, respaldo y 4 patas, con material de madera
mat = bpy.data.materials.new("Madera")
mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"].default_value = (0.45, 0.28, 0.12, 1)

def caja(nombre, ubic, escala):
    bpy.ops.mesh.primitive_cube_add(location=ubic)
    o = bpy.context.active_object
    o.name = nombre
    o.scale = escala
    o.data.materials.append(mat)
    return o

caja("Asiento", (0, 0, 0.45), (1.0, 0.25, 0.04))
caja("Respaldo", (0, -0.22, 0.8), (1.0, 0.03, 0.25))
for i, (x, y) in enumerate([(-0.9, -0.2), (0.9, -0.2), (-0.9, 0.2), (0.9, 0.2)]):
    caja(f"Pata_{i + 1}", (x, y, 0.22), (0.04, 0.04, 0.22))
bpy.ops.export_scene.gltf(filepath="/salida/escena.glb", export_format="GLB")
