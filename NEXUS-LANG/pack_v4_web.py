"""
pack_v4_web.py — rutas /pack4/* para el panel NEXUS-PACK de la página de Arkani  (PACK_V4)
  .nxf4: corte por contenido + mejor de zstd/diccionario Arkani/LZMA + AES-256 opcional + verificación bit a bit
  Lee también .nxf3 (v4) y los .nxf viejos (con nexus_fractal_packager.py, como siempre).
"""
import os, re, shutil, tempfile, subprocess
from pathlib import Path
from flask import request, jsonify, send_file

AQUI = Path(__file__).resolve().parent
import nexus_pack as NP

SALIDA = Path.home() / "NEXUS" / "paquetes"
RECIBIDOS = Path.home() / "NEXUS" / "recibidos"
VIEJO = AQUI / "nexus_fractal_packager.py"


def _limpio(nombre, defecto="paquete_nexus"):
    n = re.sub(r"[^\w\-.]+", "_", (nombre or "").strip()).strip("._")
    return n[:80] or defecto


def _es_v4(ruta):
    with open(ruta, "rb") as f:
        return f.read(4) in (NP.MAGIA, NP.MAGIA_V3)


def _guardar_subidas(destino):
    """Guarda lo subido respetando subcarpetas (si eligieron una carpeta) sin permitir rutas ../"""
    n = 0
    for f in request.files.getlist("archivos"):
        partes = [p for p in (f.filename or "").replace("\\", "/").split("/") if p not in ("", ".", "..")]
        if not partes:
            continue
        ruta = destino.joinpath(*partes)
        ruta.parent.mkdir(parents=True, exist_ok=True)
        f.save(ruta); n += 1
    return n


def _hay_cifrado():
    try:
        import cryptography  # noqa
        return True
    except ImportError:
        return False


def registrar_rutas(app):
    @app.route("/pack4/estado")
    def pack4_estado():
        d = NP.buscar_diccionario()
        return jsonify({"ok": True, "version": "v4", "diccionario": d.name if d else None,
                        "cifrado_disponible": _hay_cifrado(), "carpeta": str(SALIDA)})

    @app.route("/pack4/comprimir", methods=["POST"])
    def pack4_comprimir():
        tmp = Path(tempfile.mkdtemp(prefix="pack4_"))
        try:
            pw = request.form.get("password") or None
            if pw and not _hay_cifrado():
                return jsonify({"ok": False, "error": "Para usar contraseña falta instalar cryptography en el venv"})
            if not _guardar_subidas(tmp):
                return jsonify({"ok": False, "error": "Sin archivos"})
            nombre = _limpio(request.form.get("nombre"))
            SALIDA.mkdir(parents=True, exist_ok=True)
            salida = SALIDA / f"{nombre}.nxf4"
            entradas = sorted(str(p) for p in tmp.iterdir())
            r = NP.comprimir(entradas, str(salida), pw)
            return jsonify({"ok": True, "archivo": salida.name, "ruta": str(salida), "archivos": r["archivos"],
                            "size_orig": r["original"], "size_comp": r["final"], "ratio": r["ahorro_pct"],
                            "bloques": f"{r['bloques_unicos']}/{r['bloques_totales']}", "cifrado": r["cifrado"],
                            "diccionario": r["diccionario"], "metodos": r["metodos"],
                            "descarga": f"/pack4/descargar/{salida.name}"})
        except Exception as e:
            return jsonify({"ok": False, "error": str(e)})
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    @app.route("/pack4/descargar/<nombre>")
    def pack4_descargar(nombre):
        f = SALIDA / _limpio(nombre)
        if not f.is_file():
            return jsonify({"ok": False, "error": "No existe"}), 404
        return send_file(str(f), as_attachment=True, download_name=f.name)

    def _recibido():
        archivo = request.files.get("archivo")
        if not archivo:
            return None, None
        tmp = tempfile.NamedTemporaryFile(suffix=Path(archivo.filename or "x.nxf").suffix, delete=False)
        archivo.save(tmp.name)
        return tmp.name, archivo.filename or "paquete.nxf"

    @app.route("/pack4/extraer", methods=["POST"])
    def pack4_extraer():
        ruta, nombre = _recibido()
        if not ruta:
            return jsonify({"ok": False, "error": "Sin archivo"})
        try:
            destino = RECIBIDOS / _limpio(Path(nombre).stem)
            destino.mkdir(parents=True, exist_ok=True)
            if _es_v4(ruta):
                n = NP.extraer(ruta, str(destino), request.form.get("password") or None)
                return jsonify({"ok": True, "formato": "v4", "destino": str(destino), "archivos": n, "verificado": True})
            r = subprocess.run(["python3", str(VIEJO), "--extraer", ruta, str(destino)], capture_output=True, text=True, timeout=120)
            n = sum(1 for p in destino.rglob("*") if p.is_file())
            return jsonify({"ok": r.returncode == 0 or n > 0, "formato": ".nxf viejo", "destino": str(destino),
                            "archivos": n, "error": (r.stderr or r.stdout)[-300:] if r.returncode else None})
        except Exception as e:
            return jsonify({"ok": False, "error": str(e)})
        finally:
            os.unlink(ruta)

    @app.route("/pack4/info", methods=["POST"])
    def pack4_info():
        ruta, nombre = _recibido()
        if not ruta:
            return jsonify({"ok": False, "error": "Sin archivo"})
        try:
            tam = os.path.getsize(ruta)
            if _es_v4(ruta):
                r = NP.listar(ruta, request.form.get("password") or None)
                orig = sum(t for _, t in r["archivos"])
                return jsonify({"ok": True, "formato": "v4", "nombre": nombre, "archivos": len(r["archivos"]),
                                "lista": r["archivos"][:200], "size_orig": orig, "size_comp": tam,
                                "ratio": round(100 * (1 - tam / orig), 1) if orig else 0, "cifrado": r["cifrado"],
                                "diccionario": r.get("diccionario"), "metodos": r.get("metodos", {})})
            r = subprocess.run(["python3", str(VIEJO), "--info", ruta], capture_output=True, text=True, timeout=60)
            return jsonify({"ok": True, "formato": ".nxf viejo", "nombre": nombre, "size_comp": tam, "raw": r.stdout[:800]})
        except Exception as e:
            return jsonify({"ok": False, "error": str(e)})
        finally:
            os.unlink(ruta)
