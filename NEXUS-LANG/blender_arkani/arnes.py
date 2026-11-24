"""arnes.py — corre DENTRO de Blender (sandbox). Escena vacía → MODULO → PRUEBAS → revisa el .glb.
Lee /trabajo/modulo.py y /trabajo/pruebas.py; escribe en /salida. Sale con código 0 solo si todo pasó."""
import sys, os, traceback
import bpy

TRABAJO = os.environ.get("ARNES_TRABAJO", "/trabajo")
SALIDA = os.environ.get("ARNES_SALIDA", "/salida")


def fallar(etapa, e):
    print(f"ARNES_FALLO[{etapa}]: {type(e).__name__}: {e}")
    traceback.print_exc(limit=4)
    sys.stdout.flush()
    os._exit(1)


try:
    bpy.ops.wm.read_factory_settings(use_empty=True)
except Exception as e:
    fallar("escena", e)
for etapa, archivo in (("modulo", "modulo.py"), ("pruebas", "pruebas.py")):
    try:
        codigo = open(os.path.join(TRABAJO, archivo), encoding="utf-8").read()
        codigo = codigo.replace("/salida/", SALIDA.rstrip("/") + "/")
        exec(compile(codigo, archivo, "exec"), {"__name__": "__main__", "bpy": bpy})
    except BaseException as e:
        fallar(etapa, e)
# verificación propia del arnés (no depende de las pruebas del maestro)
try:
    glbs = [f for f in os.listdir(SALIDA) if f.lower().endswith(".glb")]
    assert glbs, "no se exportó ningún .glb en /salida"
    g = os.path.join(SALIDA, glbs[0])
    assert os.path.getsize(g) > 400, f"{glbs[0]} está casi vacío"
    n_antes = len([o for o in bpy.data.objects if o.type == "MESH"])
    assert n_antes >= 1, "la escena no tiene ninguna malla"
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=g)
    n = len([o for o in bpy.data.objects if o.type == "MESH"])
    assert n >= 1, "el .glb no trae mallas al reimportarlo"
    print(f"ARNES_OK mallas={n_antes} glb={glbs[0]} bytes={os.path.getsize(g)} reimportadas={n}")
except BaseException as e:
    fallar("glb", e)
sys.stdout.flush()
os._exit(0)
