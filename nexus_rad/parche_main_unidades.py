"""Archivo 4 · conecta unidades.py a main.py (una sola vez, con respaldo)."""
from pathlib import Path
import shutil, datetime
p = Path(__file__).with_name("main.py"); s = p.read_text(encoding="utf-8")
if "import unidades" in s:
    print("YA ESTABA"); raise SystemExit
shutil.copy2(p, p.with_name(f"main.respaldo_{datetime.datetime.now():%Y%m%d_%H%M%S}.py"))
marca = 'app.mount("/static"'
assert s.count(marca) == 1, "no encontré app.mount(/static)"
bloque = '''# ── UNIDADES MÉDICAS (v2): filtro por unidad, buscador, administración ──
import unidades
app.middleware("http")(unidades.middleware_unidad)
app.include_router(unidades.router)
app.include_router(unidades.buscador)


@app.get("/unidad.html")
def pagina_unidad():
    return FileResponse(os.path.join(os.path.dirname(__file__), "templates", "unidad.html"))


'''
s = s.replace(marca, bloque + marca, 1)
p.write_text(s, encoding="utf-8")
print("OK: main.py conectado (respaldo creado)")
