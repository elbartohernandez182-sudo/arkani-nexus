"""
arkani_conversaciones.py — Gestor de conversaciones de Arkani (v6)
=================================================================
Rutas (se registran en arkani_web.py):
  GET  /conversaciones                     lista completa (fijadas primero)
  GET  /conversaciones/<id>                una conversación completa
  POST /conversaciones/borrar   {ids:[]}   borra SOLO las seleccionadas
  POST /conversaciones/fijar    {id, fijada}
  POST /conversaciones/renombrar {id, titulo}
  GET  /conversaciones/<id>/exportar       descarga en texto (para compartir)
Las fijadas se respetan también con "olvida: conversaciones" desde este gestor.
"""
import json
import hashlib
from pathlib import Path
from datetime import datetime

from flask import request, jsonify, Response


def _id(c: dict) -> str:
    base = f"{c.get('fecha', '')}|{c.get('pregunta', '')[:300]}"
    return hashlib.sha1(base.encode("utf-8")).hexdigest()[:12]


def desaprender(arkani, tema: str = "", cid: str = "") -> int:
    """Quita conocimiento verificado (aprendido) de la memoria fractal y del
    material de entrenamiento. Por tema (texto) o por conversacion (cid)."""
    from digestion_fractal import memoria, NEXUS_DIR
    col = memoria()
    datos = col.get(where={"fuente": "conversacion_aprobada"}, include=["documents"])
    t = tema.lower().strip()
    borrar = [i for i, d in zip(datos["ids"], datos["documents"])
              if (cid and i == f"aprendida_{cid}") or (t and t in (d or "").lower())]
    if borrar:
        col.delete(ids=borrar)
    f = Path(NEXUS_DIR) / "memoria_fractal" / "destilacion" / "aprobadas_constructor.jsonl"
    if f.exists() and t:
        lineas = [l for l in f.read_text(encoding="utf-8").splitlines() if t not in l.lower()]
        f.write_text("".join(l + "\n" for l in lineas), encoding="utf-8")
    for c in arkani.mem.memoria.get("conversaciones", []):
        if c.get("aprendida") and ((cid and _id(c) == cid) or
                                   (t and t in (c.get("pregunta", "") + c.get("respuesta", "")).lower())):
            c["aprendida"] = False
    arkani.mem.guardar()
    return len(borrar)


def _visible(c) -> bool:
    """Con cuentas activas, un manager solo ve SUS conversaciones; Alpha ve todas."""
    try:
        import arkani_cuentas as AC
        if not AC.activas():
            return True
        u, d = AC.usuario_actual()
        return bool(d) and (d.get("rol") == "alpha" or c.get("usuario") == u)
    except Exception:
        return True


def registrar(app, arkani):
    def convs():
        return arkani.mem.memoria.setdefault("conversaciones", [])

    def buscar(cid):
        for c in convs():
            if not _visible(c):
                continue
            if _id(c) == cid:
                return c
        return None

    @app.route("/conversaciones")
    def conv_lista():
        if not arkani:
            return jsonify({"conversaciones": []})
        salida = []
        for c in reversed(convs()):
            if not _visible(c):
                continue
            salida.append({"id": _id(c), "fecha": c.get("fecha", ""),
                           "titulo": c.get("titulo") or c.get("pregunta", "")[:60],
                           "pregunta": c.get("pregunta", "")[:200],
                           "fijada": bool(c.get("fijada")), "aprendida": bool(c.get("aprendida"))})
        salida.sort(key=lambda x: not x["fijada"])          # fijadas arriba, orden estable
        return jsonify({"conversaciones": salida})

    @app.route("/conversaciones/<cid>")
    def conv_una(cid):
        c = buscar(cid)
        if not c:
            return jsonify({"error": "no existe"}), 404
        return jsonify({"id": cid, "fecha": c.get("fecha", ""), "titulo": c.get("titulo", ""),
                        "pregunta": c.get("pregunta", ""), "respuesta": c.get("respuesta", ""),
                        "fijada": bool(c.get("fijada"))})

    @app.route("/conversaciones/borrar", methods=["POST"])
    def conv_borrar():
        ids = set((request.json or {}).get("ids", []))
        antes = len(convs())
        arkani.mem.memoria["conversaciones"] = [c for c in convs() if not (_id(c) in ids and _visible(c))]
        arkani.mem.guardar()
        return jsonify({"ok": True, "borradas": antes - len(convs())})

    @app.route("/conversaciones/fijar", methods=["POST"])
    def conv_fijar():
        d = request.json or {}
        c = buscar(d.get("id", ""))
        if not c:
            return jsonify({"ok": False}), 404
        c["fijada"] = bool(d.get("fijada", True))
        arkani.mem.guardar()
        return jsonify({"ok": True})

    @app.route("/conversaciones/renombrar", methods=["POST"])
    def conv_renombrar():
        d = request.json or {}
        c = buscar(d.get("id", ""))
        if not c:
            return jsonify({"ok": False}), 404
        c["titulo"] = str(d.get("titulo", "")).strip()[:80]
        arkani.mem.guardar()
        return jsonify({"ok": True})

    @app.route("/conversaciones/nueva", methods=["POST"])
    def conv_nueva():
        """Nueva conversacion: Arkani deja de usar como contexto lo anterior
        (no se borra nada; solo se marca el corte)."""
        arkani.mem.memoria["corte_contexto"] = len(convs())
        arkani.mem.guardar()
        return jsonify({"ok": True})

    @app.route("/conversaciones/desaprender", methods=["POST"])
    def conv_desaprender():
        cid = (request.json or {}).get("id", "")
        try:
            n = desaprender(arkani, cid=cid)
        except Exception as e:
            return jsonify({"ok": False, "mensaje": f"No pude: {e}"})
        return jsonify({"ok": True, "mensaje": f"🧹 Desaprendido ({n} registro(s) quitados de la memoria verificada)."})

    @app.route("/conversaciones/aprender", methods=["POST"])
    def conv_aprender():
        """El Constructor marca una conversacion como conocimiento verificado:
        entra a la memoria fractal (busqueda) y al material de entrenamiento."""
        c = buscar((request.json or {}).get("id", ""))
        if not c:
            return jsonify({"ok": False, "mensaje": "no existe"}), 404
        pregunta, respuesta = c.get("pregunta", ""), c.get("respuesta", "")
        respuesta = respuesta.split("\n\n🔧")[0].split("\n📚")[0].strip()
        try:
            from digestion_fractal import memoria, embeber, NEXUS_DIR
            col = memoria()
            doc = f"PREGUNTA: {pregunta}\nRESPUESTA (verificada por el Constructor): {respuesta}"
            col.upsert(ids=[f"aprendida_{_id(c)}"], documents=[doc], embeddings=embeber([doc]),
                       metadatas=[{"fuente": "conversacion_aprobada", "tipo": "constructor",
                                   "nodo": "", "fecha": datetime.now().isoformat(timespec="seconds")}])
            d = Path(NEXUS_DIR) / "memoria_fractal" / "destilacion"
            d.mkdir(parents=True, exist_ok=True)
            with open(d / "aprobadas_constructor.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps({"instruction": pregunta, "output": respuesta,
                                    "origen": "constructor"}, ensure_ascii=False) + "\n")
        except Exception as e:
            return jsonify({"ok": False, "mensaje": f"No pude guardarla en la memoria: {e}"})
        c["aprendida"] = True
        arkani.mem.guardar()
        return jsonify({"ok": True, "mensaje": "🧠 Aprendida: ya forma parte de la memoria verificada de Arkani."})

    # ── PREFERENCIAS DE PERSONALIZACION (tema, letra, menus, personalidad) ──
    prefs_path = Path(__file__).resolve().parent / "preferencias_usuario.json"

    @app.route("/preferencias", methods=["GET", "POST"])
    def preferencias():
        if request.method == "POST":
            permitidas = {"tono", "fuente", "tamano", "ocultos", "personalidad"}
            datos = {k: v for k, v in (request.json or {}).items() if k in permitidas}
            prefs_path.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
            return jsonify({"ok": True})
        try:
            return jsonify(json.loads(prefs_path.read_text(encoding="utf-8")))
        except Exception:
            return jsonify({})

    @app.route("/conversaciones/<cid>/exportar")
    def conv_exportar(cid):
        c = buscar(cid)
        if not c:
            return jsonify({"error": "no existe"}), 404
        texto = (f"ARKANI NEXUS — conversación del {c.get('fecha', '')}\n"
                 f"{'=' * 60}\n\nTÚ:\n{c.get('pregunta', '')}\n\nARKANI:\n{c.get('respuesta', '')}\n")
        return Response(texto, mimetype="text/plain; charset=utf-8",
                        headers={"Content-Disposition": f"attachment; filename=conversacion_{cid}.txt"})
