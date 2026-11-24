#!/usr/bin/env python3
"""
NEXUS-OFFICE v1 (base para Bartuan) · Protocolo Wardenclyffe · puerto 8095
=========================================================================
Herramientas tipo Canva, locales y con Arkani:
  📄 Documento (texto enriquecido)        → exporta Word (.docx)
  📊 Presentación (diapositivas)           → exporta PowerPoint (.pptx)
  📈 Hoja de cálculo (tabla)               → exporta Excel (.xlsx)
  🎨 Diseño / Redes (lienzo: texto, formas, imágenes; tamaños post/póster/flyer) → PNG
  ✏️ Pizarrón (dibujo libre)               → PNG
  🗂 Plantillas y "Mis archivos" (guardar/abrir)
  ✨ "Generar con Arkani" en Documento, Presentación y Hoja (usa /api/modulo/chat con la llave "office")
Arranque:  /opt/arkani/NEXUS/NEXUS-LANG/venv/bin/python app.py   →  http://localhost:8095
"""
import io
import re
import json
import html as H
from pathlib import Path
from datetime import datetime

import requests
from flask import Flask, request, jsonify, send_file

AQUI = Path(__file__).resolve().parent
ARCHIVOS = AQUI / "archivos"; ARCHIVOS.mkdir(exist_ok=True)
MODULOS = Path("/opt/arkani/NEXUS/NEXUS-LANG/modulos.json")
ARKANI = "http://127.0.0.1:8081/api/modulo/chat"
app = Flask(__name__)


def _arkani(mensaje: str) -> str:
    try:
        llave = json.loads(MODULOS.read_text())["office"]["api_key"]
    except Exception:
        return "⚠ No encuentro la llave del módulo 'office' en NEXUS-LANG/modulos.json"
    try:
        r = requests.post(ARKANI, headers={"X-Arkani-Key": llave},
                          json={"modulo": "office", "mensaje": mensaje, "usuario": "office"}, timeout=600)
        return r.json().get("respuesta") or f"⚠ Arkani: {r.text[:200]}"
    except Exception as e:
        return f"⚠ Arkani no responde (¿está encendido?): {e}"


def _json_de(texto: str):
    m = re.search(r"(\[.*\]|\{.*\})", texto, re.S)
    return json.loads(m.group(1)) if m else None


@app.post("/api/arkani")
def api_arkani():
    d = request.json or {}
    tipo, pedido = d.get("tipo", "documento"), (d.get("pedido") or "").strip()
    if not pedido:
        return jsonify({"error": "Escribe qué quieres crear"}), 400
    if tipo == "presentacion":
        r = _arkani("Crea el contenido de una presentación sobre: " + pedido +
                    '. Responde SOLO con JSON: [{"titulo":"...","puntos":["...","..."]}, ...] de 5 a 8 diapositivas.')
        try:
            return jsonify({"diapositivas": _json_de(r) or []})
        except Exception:
            return jsonify({"diapositivas": [{"titulo": pedido, "puntos": [r[:300]]}]})
    if tipo == "hoja":
        r = _arkani("Crea una tabla para: " + pedido + '. Responde SOLO con JSON: [["Encabezado1","Encabezado2"],["dato","dato"]] '
                    "(máximo 20 filas y 8 columnas).")
        try:
            return jsonify({"filas": _json_de(r) or []})
        except Exception:
            return jsonify({"filas": [["Arkani"], [r[:300]]]})
    r = _arkani("Redacta en español, con títulos y párrafos claros (puedes usar ## para títulos): " + pedido)
    return jsonify({"html": _md_a_html(r)})


def _md_a_html(t: str) -> str:
    salida = []
    for l in t.splitlines():
        l = l.rstrip()
        if not l:
            continue
        e = H.escape(l.lstrip("#-* ").strip())
        e = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", e)
        if l.startswith("#"):
            salida.append(f"<h2>{e}</h2>")
        elif re.match(r"^\s*[-*•]\s", l):
            salida.append(f"<ul><li>{e}</li></ul>")
        else:
            salida.append(f"<p>{e}</p>")
    return "\n".join(salida)


# ── Exportar ────────────────────────────────────────────────────────────────
@app.post("/api/exportar/docx")
def exp_docx():
    from docx import Document
    d = request.json or {}
    doc = Document(); doc.add_heading(d.get("titulo") or "Documento", 0)
    for etiqueta, contenido in re.findall(r"<(h1|h2|h3|p|li|div)[^>]*>(.*?)</\1>", d.get("html", ""), re.S | re.I):
        texto = H.unescape(re.sub(r"<[^>]+>", "", contenido)).strip()
        if not texto:
            continue
        if etiqueta.lower() in ("h1", "h2", "h3"):
            doc.add_heading(texto, 1 if etiqueta.lower() != "h3" else 2)
        elif etiqueta.lower() == "li":
            doc.add_paragraph(texto, style="List Bullet")
        else:
            doc.add_paragraph(texto)
    b = io.BytesIO(); doc.save(b); b.seek(0)
    return send_file(b, as_attachment=True, download_name=f"{_nombre(d)}.docx")


@app.post("/api/exportar/pptx")
def exp_pptx():
    from pptx import Presentation
    from pptx.util import Pt
    d = request.json or {}
    p = Presentation()
    for i, s in enumerate(d.get("diapositivas", [])):
        lam = p.slides.add_slide(p.slide_layouts[0 if i == 0 else 1])
        lam.shapes.title.text = s.get("titulo", "")
        if i > 0 and len(lam.placeholders) > 1:
            cuerpo = lam.placeholders[1].text_frame; cuerpo.clear()
            for j, punto in enumerate(s.get("puntos", [])):
                par = cuerpo.paragraphs[0] if j == 0 else cuerpo.add_paragraph()
                par.text = punto; par.font.size = Pt(20)
        elif i == 0 and len(lam.placeholders) > 1:
            lam.placeholders[1].text = " · ".join(s.get("puntos", []))
    b = io.BytesIO(); p.save(b); b.seek(0)
    return send_file(b, as_attachment=True, download_name=f"{_nombre(d)}.pptx")


@app.post("/api/exportar/xlsx")
def exp_xlsx():
    from openpyxl import Workbook
    from openpyxl.styles import Font
    d = request.json or {}
    wb = Workbook(); ws = wb.active; ws.title = "Hoja1"
    for fila in d.get("filas", []):
        ws.append([_num(v) for v in fila])
    for c in ws[1] if ws.max_row else []:
        c.font = Font(bold=True)
    b = io.BytesIO(); wb.save(b); b.seek(0)
    return send_file(b, as_attachment=True, download_name=f"{_nombre(d)}.xlsx")


def _num(v):
    if isinstance(v, str) and v.startswith("="):
        return v                                   # fórmula de Excel tal cual
    try:
        return float(v) if re.fullmatch(r"-?\d+(\.\d+)?", str(v).strip()) else v
    except Exception:
        return v


def _nombre(d):
    return re.sub(r"[^\w\-]+", "_", d.get("titulo") or "nexus_office")[:60]


# ── Mis archivos ────────────────────────────────────────────────────────────
@app.post("/api/guardar")
def guardar():
    d = request.json or {}
    nombre = re.sub(r"[^\w\-]+", "_", d.get("nombre") or "sin_nombre")[:60]
    (ARCHIVOS / f"{nombre}.json").write_text(json.dumps({"tipo": d.get("tipo"), "datos": d.get("datos"),
                                                         "fecha": datetime.now().isoformat(timespec="seconds")},
                                                        ensure_ascii=False), encoding="utf-8")
    return jsonify({"ok": True, "nombre": nombre})


@app.get("/api/archivos")
def archivos():
    lista = []
    for f in sorted(ARCHIVOS.glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True):
        try:
            d = json.loads(f.read_text(encoding="utf-8")); lista.append({"nombre": f.stem, "tipo": d.get("tipo"), "fecha": d.get("fecha")})
        except Exception:
            pass
    return jsonify({"archivos": lista})


@app.get("/api/abrir")
def abrir():
    f = ARCHIVOS / (re.sub(r"[^\w\-]+", "_", request.args.get("nombre", "")) + ".json")
    return jsonify(json.loads(f.read_text(encoding="utf-8"))) if f.exists() else (jsonify({"error": "No existe"}), 404)


@app.get("/")
def inicio():
    return send_file(AQUI / "office.html")




# ═══ OFFICE_V2 · borrar (a papelera, reversible) ═══
@app.post("/api/borrar")
def borrar_archivo():
    nombre = re.sub(r"[^\w\-]+", "_", (request.json or {}).get("nombre", ""))
    f = ARCHIVOS / f"{nombre}.json"
    if not nombre or not f.exists():
        return jsonify({"error": "No existe"}), 404
    papelera = ARCHIVOS / ".papelera"; papelera.mkdir(exist_ok=True)
    f.rename(papelera / f"{nombre}_{datetime.now():%Y%m%d_%H%M%S}.json")
    return jsonify({"ok": True})
# ═══ fin OFFICE_V2 ═══

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8095)
