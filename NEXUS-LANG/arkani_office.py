#!/usr/bin/env python3
"""
arkani_office.py — NEXUS-OFFICE: documentos reales (v6)
=======================================================
Protocolo Wardenclyffe — ARKANI NEXUS

Arkani (qwen3) escribe el CONTENIDO en una estructura fija (JSON con esquema,
validado por Ollama) y este modulo lo convierte en archivos reales con diseño:
  word   -> .docx  (python-docx)     titulo, secciones, parrafos, viñetas
  excel  -> .xlsx  (openpyxl)        hojas con encabezados, filas, formulas
  ppt    -> .pptx  (python-pptx)     portada + diapositivas con viñetas y notas
  reporte-> .docx  plantilla de reporte radiologico con campos por completar

Nunca inventa datos de pacientes: los campos que no se dieron quedan como
[completar]. Los archivos se guardan en NEXUS/office_generados/.

Prueba:  python3 arkani_office.py word "carta de presentacion para congreso de radiologia"
"""

import os
import re
import sys
import json
import datetime
from pathlib import Path

import requests

OLLAMA = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
MODELO = os.environ.get("ARKANI_MODELO", "arkani:latest")


def _detectar_nexus() -> Path:
    for c in (Path(os.environ.get("ARKANI_DIR", "/opt/arkani/NEXUS")), Path.home() / "NEXUS"):
        if c.exists():
            return c
    return Path.home() / "NEXUS"


SALIDA_DIR = _detectar_nexus() / "office_generados"

# Paleta NEXUS (teal/cian sobrio, legible impreso)
TEAL, OSCURO, GRIS = (0x0E, 0x7C, 0x86), (0x10, 0x1A, 0x24), (0x5F, 0x6B, 0x75)

_TXT = {"type": "string"}
_LISTA = {"type": "array", "items": _TXT}
ESQUEMAS = {
    "word": {"type": "object", "required": ["titulo", "secciones"], "properties": {
        "titulo": _TXT, "subtitulo": _TXT,
        "secciones": {"type": "array", "items": {"type": "object", "required": ["titulo"],
                      "properties": {"titulo": _TXT, "parrafos": _LISTA, "vinetas": _LISTA}}}}},
    "excel": {"type": "object", "required": ["titulo", "hojas"], "properties": {
        "titulo": _TXT,
        "hojas": {"type": "array", "items": {"type": "object", "required": ["nombre", "encabezados", "filas"],
                  "properties": {"nombre": _TXT, "encabezados": _LISTA,
                                 "filas": {"type": "array", "items": _LISTA}}}}}},
    "ppt": {"type": "object", "required": ["titulo", "diapositivas"], "properties": {
        "titulo": _TXT, "subtitulo": _TXT,
        "diapositivas": {"type": "array", "items": {"type": "object", "required": ["titulo", "vinetas"],
                         "properties": {"titulo": _TXT, "vinetas": _LISTA, "notas": _TXT}}}}},
}
ESQUEMAS["reporte"] = ESQUEMAS["word"]

INSTRUCCIONES = {
    "word": "Redacta un documento Word completo y bien estructurado (3 a 8 secciones).",
    "excel": ("Diseña una hoja de calculo util: encabezados claros y filas de ejemplo realistas "
              "(5 a 15). Los numeros van como texto numerico ('12.5'). Puedes usar formulas de "
              "Excel en ingles que empiecen con '=' (ej. '=SUM(B2:B10)'). Si hay totales, usa formulas."),
    "ppt": "Diseña una presentacion de 6 a 12 diapositivas: viñetas cortas (maximo 6 por lamina) y notas del orador.",
    "reporte": ("Plantilla de REPORTE RADIOLOGICO en español de Mexico con estas secciones exactas: "
                "Datos del estudio, Tecnica, Hallazgos, Conclusion / Impresion diagnostica, Recomendaciones. "
                "NO inventes datos del paciente ni hallazgos: si la descripcion no los da, escribe "
                "'[completar]'. Usa terminologia radiologica correcta."),
}


def _pedir_contenido(tipo: str, descripcion: str) -> dict:
    sistema = (f"Eres NEXUS-OFFICE, el generador de documentos de ARKANI. {INSTRUCCIONES[tipo]} "
               "Escribe en español, contenido real y util, sin relleno. Nunca inventes datos "
               "personales de pacientes. Responde SOLO con el JSON pedido.")
    payload = {"model": MODELO, "stream": False, "think": False, "format": ESQUEMAS[tipo],
               "messages": [{"role": "system", "content": sistema},
                            {"role": "user", "content": descripcion}],
               "options": {"temperature": 0.5, "num_ctx": 8192, "num_predict": 4000}}
    r = requests.post(f"{OLLAMA}/api/chat", json=payload, timeout=600)
    if r.status_code == 400 and "think" in r.text.lower():
        payload.pop("think")
        r = requests.post(f"{OLLAMA}/api/chat", json=payload, timeout=600)
    r.raise_for_status()
    texto = re.sub(r"<think>.*?</think>", "", r.json().get("message", {}).get("content", ""), flags=re.S)
    return json.loads(texto)


def _nombre_archivo(titulo: str, ext: str) -> Path:
    SALIDA_DIR.mkdir(parents=True, exist_ok=True)
    import unicodedata
    base = unicodedata.normalize("NFKD", (titulo or "documento").lower())
    base = "".join(ch for ch in base if not unicodedata.combining(ch))
    slug = re.sub(r"[^a-z0-9]+", "_", base).strip("_")[:40] or "documento"
    return SALIDA_DIR / f"{datetime.datetime.now():%Y%m%d_%H%M%S}_{slug}.{ext}"


# ─────────────────────────────────────────────────────────────────────────────
# WORD
# ─────────────────────────────────────────────────────────────────────────────

def _docx(c: dict, ruta: Path, reporte: bool = False):
    from docx import Document
    from docx.shared import Pt, RGBColor
    doc = Document()
    estilo = doc.styles["Normal"]
    estilo.font.name = "Calibri"
    estilo.font.size = Pt(11)
    t = doc.add_heading(c.get("titulo", "Documento"), level=0)
    for run in t.runs:
        run.font.color.rgb = RGBColor(*OSCURO)
    if c.get("subtitulo"):
        p = doc.add_paragraph(c["subtitulo"])
        p.runs[0].font.color.rgb = RGBColor(*GRIS)
        p.runs[0].italic = True
    for s in c.get("secciones", []):
        h = doc.add_heading(s.get("titulo", ""), level=1)
        for run in h.runs:
            run.font.color.rgb = RGBColor(*TEAL)
        for par in s.get("parrafos", []) or []:
            doc.add_paragraph(par)
        for v in s.get("vinetas", []) or []:
            doc.add_paragraph(v, style="List Bullet")
    if reporte:
        doc.add_paragraph()
        doc.add_paragraph("_______________________________")
        doc.add_paragraph("Médico Radiólogo — Nombre, cédula profesional y firma")
    pie = doc.sections[0].footer.paragraphs[0]
    pie.text = ("Borrador generado con ARKANI · NEXUS-OFFICE — revisar antes de usar"
                if reporte else "Generado con ARKANI · NEXUS-OFFICE")
    pie.runs[0].font.size = Pt(8)
    pie.runs[0].font.color.rgb = RGBColor(*GRIS)
    doc.save(ruta)


# ─────────────────────────────────────────────────────────────────────────────
# EXCEL
# ─────────────────────────────────────────────────────────────────────────────

def _valor_celda(v: str):
    v = str(v).strip()
    if v.startswith("="):
        return v
    s = v.replace(",", "") if re.fullmatch(r"-?\d{1,3}(,\d{3})+(\.\d+)?", v) else v
    try:
        return int(s) if re.fullmatch(r"-?\d+", s) else float(s)
    except ValueError:
        return v


def _xlsx(c: dict, ruta: Path):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter
    wb = Workbook()
    wb.remove(wb.active)
    relleno = PatternFill("solid", fgColor="%02X%02X%02X" % TEAL)
    borde = Border(bottom=Side(style="thin", color="CCCCCC"))
    for hoja in c.get("hojas", [])[:10]:
        nombre = re.sub(r"[\[\]:*?/\\]", "", hoja.get("nombre", "Hoja"))[:31] or "Hoja"
        ws = wb.create_sheet(nombre)
        enc = hoja.get("encabezados", [])
        ws.append(enc)
        for celda in ws[1]:
            celda.font = Font(bold=True, color="FFFFFF")
            celda.fill = relleno
            celda.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        for fila in hoja.get("filas", [])[:1000]:
            ws.append([_valor_celda(v) for v in fila])
        for fila in ws.iter_rows(min_row=2):
            for celda in fila:
                celda.border = borde
        for i in range(1, max(len(enc), 1) + 1):
            letra = get_column_letter(i)
            largo = max((len(str(ws.cell(r, i).value or "")) for r in range(1, ws.max_row + 1)), default=8)
            ws.column_dimensions[letra].width = min(max(10, largo + 2), 50)
        ws.freeze_panes = "A2"
        if enc and ws.max_row > 1:
            ws.auto_filter.ref = ws.dimensions
    if not wb.sheetnames:
        wb.create_sheet("Hoja1")
    wb.save(ruta)


# ─────────────────────────────────────────────────────────────────────────────
# POWERPOINT
# ─────────────────────────────────────────────────────────────────────────────

def _pptx(c: dict, ruta: Path):
    from pptx import Presentation
    from pptx.util import Inches, Pt
    from pptx.dml.color import RGBColor
    from pptx.enum.shapes import MSO_SHAPE
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    vacio = prs.slide_layouts[6]

    def fondo(s, color):
        f = s.background.fill
        f.solid()
        f.fore_color.rgb = RGBColor(*color)

    def caja(s, texto, x, y, w, h, tam, color, negrita=False):
        tb = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
        tf = tb.text_frame
        tf.word_wrap = True
        p = tf.paragraphs[0]
        p.text = texto
        p.font.size, p.font.bold = Pt(tam), negrita
        p.font.color.rgb = RGBColor(*color)
        return tf

    portada = prs.slides.add_slide(vacio)
    fondo(portada, OSCURO)
    barra = portada.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, Inches(4.9), prs.slide_width, Inches(0.12))
    barra.fill.solid()
    barra.fill.fore_color.rgb = RGBColor(*TEAL)
    barra.line.fill.background()
    caja(portada, c.get("titulo", "Presentación"), 0.8, 2.3, 11.7, 1.8, 44, (255, 255, 255), True)
    if c.get("subtitulo"):
        caja(portada, c["subtitulo"], 0.8, 5.2, 11.7, 1, 20, (0xB8, 0xE6, 0xEA))

    for d in c.get("diapositivas", [])[:30]:
        s = prs.slides.add_slide(vacio)
        fondo(s, (0xFA, 0xFB, 0xFC))
        franja = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, Inches(0.25), prs.slide_height)
        franja.fill.solid()
        franja.fill.fore_color.rgb = RGBColor(*TEAL)
        franja.line.fill.background()
        caja(s, d.get("titulo", ""), 0.7, 0.45, 12, 1.0, 32, OSCURO, True)
        tf = caja(s, "", 0.9, 1.7, 11.6, 5.3, 20, OSCURO)
        for i, v in enumerate((d.get("vinetas") or [])[:8]):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.text = f"•  {v}"
            p.font.size = Pt(20)
            p.font.color.rgb = RGBColor(*OSCURO)
            p.space_after = Pt(10)
        if d.get("notas"):
            s.notes_slide.notes_text_frame.text = d["notas"]
    prs.save(ruta)


# ─────────────────────────────────────────────────────────────────────────────

def generar(tipo: str, descripcion: str) -> dict:
    tipo = {"powerpoint": "ppt", "pptx": "ppt", "docx": "word", "xlsx": "excel"}.get(tipo, tipo)
    if tipo not in ESQUEMAS:
        return {"ok": False, "error": f"tipo desconocido: {tipo}"}
    if len(descripcion.strip()) < 5:
        return {"ok": False, "error": "Describe el documento con mas detalle."}
    try:
        contenido = _pedir_contenido(tipo, descripcion)
    except Exception as e:
        return {"ok": False, "error": f"Arkani no pudo redactar el contenido: {e}"}
    ext = {"word": "docx", "reporte": "docx", "excel": "xlsx", "ppt": "pptx"}[tipo]
    ruta = _nombre_archivo(contenido.get("titulo", descripcion), ext)
    try:
        if ext == "docx":
            _docx(contenido, ruta, reporte=(tipo == "reporte"))
        elif ext == "xlsx":
            _xlsx(contenido, ruta)
        else:
            _pptx(contenido, ruta)
    except Exception as e:
        return {"ok": False, "error": f"No se pudo crear el archivo: {e}"}
    return {"ok": True, "archivo": ruta.name, "titulo": contenido.get("titulo", ""),
            "url": f"/office/descargar/{ruta.name}"}


def listar() -> list:
    if not SALIDA_DIR.exists():
        return []
    return [{"archivo": p.name, "url": f"/office/descargar/{p.name}",
             "kb": round(p.stat().st_size / 1024, 1)}
            for p in sorted(SALIDA_DIR.iterdir(), reverse=True)
            if p.suffix in (".docx", ".xlsx", ".pptx")][:50]


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print('Uso: python3 arkani_office.py word|excel|ppt|reporte "descripcion"')
        sys.exit(1)
    print(json.dumps(generar(sys.argv[1], " ".join(sys.argv[2:])), indent=2, ensure_ascii=False))
