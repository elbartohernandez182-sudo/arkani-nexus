#!/usr/bin/env python3
"""
funciones.py — NEXUS-FUNCIONES v1 · "➕ Agregar función" (puerto 8097)
======================================================================
El usuario escribe una función de Python + sus pruebas (pytest).
1. Se prueba en el sandbox Docker de Arkani (sin red, 512 MB, 30 s).
2. Solo si TODAS las pruebas pasan, se puede guardar.
3. Queda en NEXUS-LANG/funciones_usuario/<nombre>/ como PROPUESTA.
4. Alpha la revisa y la aprueba; solo entonces Arkani puede usarla.
   (Nada se ejecuta en el servidor real sin aprobación del Alpha.)

Seguridad: pide la clave que se imprime la primera vez que arranca
(guardada en NEXUS-FUNCIONES/.clave). Compártela solo con el equipo.

Uso:
  python3 funciones.py --servidor            # página web
  python3 funciones.py --lista               # ver funciones y su estado
  python3 funciones.py --aprobar <nombre>    # Alpha aprueba (queda disponible para Arkani)
"""
import os
import re
import sys
import json
import secrets
import argparse
import datetime
import tempfile
import subprocess
from pathlib import Path

BASE      = Path(os.environ.get("FUNCIONES_BASE", "/opt/arkani/NEXUS/NEXUS-FUNCIONES"))
DESTINO   = Path(os.environ.get("FUNCIONES_DESTINO", "/opt/arkani/NEXUS/NEXUS-LANG/funciones_usuario"))
IMAGEN    = os.environ.get("FUNCIONES_SANDBOX", "arkani-sandbox-ciencia:latest")
PUERTO    = int(os.environ.get("FUNCIONES_PUERTO", "8097"))
MODO_LOCAL = os.environ.get("FUNCIONES_LOCAL") == "1"   # SOLO para pruebas de desarrollo
NOMBRE_OK = re.compile(r"^[a-z][a-z0-9_]{2,40}$")


def clave() -> str:
    f = BASE / ".clave"
    if not f.exists():
        BASE.mkdir(parents=True, exist_ok=True)
        f.write_text(secrets.token_urlsafe(12))
        os.chmod(f, 0o600)
    return f.read_text().strip()


def validar(nombre, codigo, pruebas):
    if not NOMBRE_OK.match(nombre or ""):
        return "nombre: minúsculas, números y _ (3 a 41 caracteres, empieza con letra)"
    if not re.search(rf"^def {re.escape(nombre)}\s*\(", codigo or "", re.M):
        return f"el código debe definir  def {nombre}(...)"
    if not re.search(r"^def test_\w+\s*\(", pruebas or "", re.M):
        return "agrega al menos una prueba:  def test_algo():  con assert"
    if len(codigo) > 20000 or len(pruebas) > 20000:
        return "máximo 20,000 caracteres por campo"
    return None


def probar(nombre, codigo, pruebas) -> dict:
    """Ejecuta pytest en Docker aislado. Devuelve {ok, pasaron, fallaron, salida}."""
    error = validar(nombre, codigo, pruebas)
    if error:
        return {"ok": False, "pasaron": 0, "fallaron": 0, "salida": error}
    with tempfile.TemporaryDirectory() as d:
        Path(d, f"{nombre}.py").write_text(codigo, encoding="utf-8")
        Path(d, "test_funcion.py").write_text(f"from {nombre} import *\n\n" + pruebas, encoding="utf-8")
        os.chmod(d, 0o755)
        pytest = ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider", "test_funcion.py"]
        if MODO_LOCAL:
            cmd, cwd = [sys.executable] + pytest[1:], d
        else:
            cmd = ["docker", "run", "--rm", "--network", "none", "--memory", "512m",
                   "--cpus", "1", "--pids-limit", "128", "--read-only", "--tmpfs", "/tmp",
                   "-e", "PYTHONDONTWRITEBYTECODE=1", "-v", f"{d}:/w:ro", "-w", "/w",
                   IMAGEN] + pytest
            cwd = None
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=60, cwd=cwd)
            salida = (r.stdout + r.stderr)[-3000:]
        except subprocess.TimeoutExpired:
            return {"ok": False, "pasaron": 0, "fallaron": 0, "salida": "Tardó más de 60 s (¿bucle infinito?)"}
    pasaron = int((re.search(r"(\d+) passed", salida) or [0, 0])[1])
    fallaron = int((re.search(r"(\d+) (failed|error)", salida) or [0, 0])[1])
    return {"ok": r.returncode == 0 and pasaron > 0, "pasaron": pasaron,
            "fallaron": fallaron, "salida": salida}


def guardar(nombre, descripcion, codigo, pruebas, autor="equipo") -> dict:
    res = probar(nombre, codigo, pruebas)
    if not res["ok"]:
        return {"ok": False, "error": "solo se guardan funciones que pasan todas sus pruebas", **res}
    carpeta = DESTINO / nombre
    if (carpeta / "meta.json").exists() and json.loads((carpeta / "meta.json").read_text()).get("estado") == "aprobada":
        return {"ok": False, "error": f"'{nombre}' ya existe y está aprobada; usa otro nombre"}
    carpeta.mkdir(parents=True, exist_ok=True)
    (carpeta / f"{nombre}.py").write_text(codigo, encoding="utf-8")
    (carpeta / "test_funcion.py").write_text(pruebas, encoding="utf-8")
    meta = {"nombre": nombre, "descripcion": descripcion, "autor": autor, "estado": "propuesta",
            "pruebas_pasadas": res["pasaron"], "fecha": datetime.datetime.now().isoformat(timespec="seconds")}
    (carpeta / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"ok": True, **meta}


def lista() -> list:
    out = []
    if DESTINO.exists():
        for m in sorted(DESTINO.glob("*/meta.json")):
            try:
                out.append(json.loads(m.read_text()))
            except Exception:
                pass
    return out


def aprobar(nombre) -> str:
    m = DESTINO / nombre / "meta.json"
    if not m.exists():
        return f"No existe la función '{nombre}'"
    meta = json.loads(m.read_text())
    carpeta = DESTINO / nombre
    res = probar(nombre, (carpeta / f"{nombre}.py").read_text(), (carpeta / "test_funcion.py").read_text())
    if not res["ok"]:
        return "No la aprobé: sus pruebas ya no pasan.\n" + res["salida"]
    meta.update(estado="aprobada", aprobada=datetime.datetime.now().isoformat(timespec="seconds"))
    m.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return f"✅ '{nombre}' aprobada. Arkani la verá cuando se conecte el registro (paso siguiente del plan)."


PAGINA = """<!doctype html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Agregar función</title>
<style>body{font-family:system-ui;background:#0b0f14;color:#e6edf3;max-width:900px;margin:auto;padding:16px}
input,textarea{width:100%;background:#11161d;color:#e6edf3;border:1px solid #2d3a48;border-radius:8px;padding:8px;box-sizing:border-box}
textarea{font-family:ui-monospace,monospace;height:170px}label{display:block;margin-top:10px;color:#8b98a5}
button{background:#1f6feb;color:#fff;border:0;border-radius:8px;padding:10px 18px;margin:10px 8px 0 0;cursor:pointer}
button.v{background:#238636}pre{background:#11161d;padding:10px;border-radius:8px;white-space:pre-wrap;font-size:12px}
.f{border-bottom:1px solid #2d3a48;padding:6px 0}.prop{color:#d29922}.apr{color:#3fb950}</style></head><body>
<h2>➕ Agregar función</h2>
<p>Escribe tu función y sus pruebas. Se prueban en el sandbox aislado; si pasan, quedan como propuesta para que el Alpha las apruebe.</p>
<label>Clave del equipo</label><input id="k" type="password">
<label>Nombre (ej. volumen_quiste)</label><input id="n">
<label>¿Qué hace?</label><input id="d">
<label>Código</label><textarea id="c">def volumen_quiste(a_mm, b_mm, c_mm):
    \"\"\"Volumen elipsoide en cc\"\"\"
    return round(a_mm * b_mm * c_mm * 0.5236 / 1000, 2)</textarea>
<label>Pruebas (pytest)</label><textarea id="t">def test_basico():
    assert volumen_quiste(10, 10, 10) == 0.52</textarea>
<button onclick="enviar('/api/probar')">🧪 Probar</button><button class="v" onclick="enviar('/api/guardar')">💾 Guardar</button>
<pre id="r">—</pre><h3>Funciones del equipo</h3><div id="l"></div>
<script>
const v=i=>document.getElementById(i).value;
async function enviar(u){document.getElementById('r').textContent='Probando en el sandbox…';
 const r=await fetch(u,{method:'POST',headers:{'Content-Type':'application/json','X-Clave':v('k')},
 body:JSON.stringify({nombre:v('n'),descripcion:v('d'),codigo:v('c'),pruebas:v('t')})});
 const j=await r.json();document.getElementById('r').textContent=(j.ok?'✅ ':'❌ ')+
 (j.error?j.error+'\\n':'')+(j.pasaron!==undefined?`pasaron ${j.pasaron} · fallaron ${j.fallaron}\\n`:'')+(j.salida||'');cargar()}
async function cargar(){const j=await (await fetch('/api/lista')).json();
 document.getElementById('l').innerHTML=j.map(f=>`<div class="f"><b>${f.nombre}</b> — ${f.descripcion||''}
 <span class="${f.estado==='aprobada'?'apr':'prop'}">[${f.estado}]</span> <small>${f.autor} · ${f.fecha}</small></div>`).join('')||'Aún no hay.'}
cargar();
</script></body></html>"""


def servidor():
    from flask import Flask, request, jsonify
    app = Flask(__name__)
    k = clave()
    print(f"🔑 Clave del equipo: {k}   (también en {BASE/'.clave'})")

    def autorizado():
        return secrets.compare_digest(request.headers.get("X-Clave", ""), k)

    @app.get("/")
    def inicio():
        return PAGINA

    @app.get("/api/lista")
    def api_lista():
        return jsonify(lista())

    @app.post("/api/probar")
    def api_probar():
        if not autorizado():
            return jsonify(ok=False, error="clave incorrecta"), 403
        d = request.get_json(force=True) or {}
        return jsonify(probar(d.get("nombre", ""), d.get("codigo", ""), d.get("pruebas", "")))

    @app.post("/api/guardar")
    def api_guardar():
        if not autorizado():
            return jsonify(ok=False, error="clave incorrecta"), 403
        d = request.get_json(force=True) or {}
        return jsonify(guardar(d.get("nombre", ""), d.get("descripcion", ""), d.get("codigo", ""),
                               d.get("pruebas", ""), request.remote_addr or "equipo"))

    print(f"➕ NEXUS-FUNCIONES en http://0.0.0.0:{PUERTO}")
    app.run(host="0.0.0.0", port=PUERTO, threaded=False)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--servidor", action="store_true")
    ap.add_argument("--lista", action="store_true")
    ap.add_argument("--aprobar")
    a = ap.parse_args()
    if a.servidor:
        servidor()
    elif a.aprobar:
        print(aprobar(a.aprobar))
    else:
        for f in lista():
            print(f"{f['estado']:10} {f['nombre']:28} {f.get('descripcion','')[:50]}  ({f['autor']}, {f['fecha']})")
