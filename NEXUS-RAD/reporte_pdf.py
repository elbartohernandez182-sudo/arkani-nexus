"""
reporte_pdf.py — NEXUS-RAD
Genera el PDF del reporte radiologico y del reporte de electrocardiograma,
con el mismo formato (encabezado paciente/estudio + cuerpo + firma del
medico) que la plantilla de ejemplo del Constructor.
"""
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import cm
from reportlab.pdfgen import canvas

from receta import MEDICO_CONFIG


def _envolver_texto(c, texto, x, y, margen_derecho, alto_linea=14, y_minimo=3 * cm):
    """Escribe un bloque de texto envolviendo lineas largas a mano, y
    respetando saltos de linea/parrafo ya escritos por el medico."""
    if not texto:
        texto = "(Sin hallazgos capturados)"
    for parrafo in texto.split("\n"):
        palabras = parrafo.split(" ")
        linea = ""
        for palabra in palabras:
            prueba = (linea + " " + palabra).strip()
            if c.stringWidth(prueba, "Helvetica", 10) > margen_derecho:
                c.drawString(x, y, linea)
                y -= alto_linea
                linea = palabra
                if y < y_minimo:
                    return y
            else:
                linea = prueba
        c.drawString(x, y, linea)
        y -= alto_linea
        if y < y_minimo:
            return y
    return y


def _encabezado_medico_paciente(c, ancho, alto, margen, paciente, titulo_examen,
                                 modalidad, fecha_estudio, nombre_medico,
                                 especialidad_medico, cedula_medico, folio):
    y = alto - margen

    c.setFont("Helvetica-Bold", 14)
    c.drawCentredString(ancho / 2, y, titulo_examen)
    y -= 26

    c.setFont("Helvetica-Bold", 9)
    c.drawString(margen, y, "Paciente")
    c.drawString(margen + 8 * cm, y, "Edad")
    c.drawString(margen + 11 * cm, y, "Expediente")
    c.drawString(margen + 15 * cm, y, "Fecha")
    y -= 13
    c.setFont("Helvetica", 10)
    c.drawString(margen, y, paciente.nombre[:40])
    c.drawString(margen + 8 * cm, y, str(paciente.fecha_nacimiento or "-"))
    c.drawString(margen + 11 * cm, y, paciente.numero_expediente or "-")
    c.drawString(margen + 15 * cm, y, fecha_estudio.strftime("%d/%m/%Y"))
    y -= 22

    c.setFont("Helvetica-Bold", 9)
    c.drawString(margen, y, "Medico de referencia")
    c.drawString(margen + 11 * cm, y, "Modalidad")
    c.drawString(margen + 15 * cm, y, "Folio")
    y -= 13
    c.setFont("Helvetica", 10)
    c.drawString(margen, y, especialidad_medico or "-")
    c.drawString(margen + 11 * cm, y, modalidad or "-")
    c.drawString(margen + 15 * cm, y, folio)
    y -= 20

    c.line(margen, y, ancho - margen, y)
    y -= 22
    return y


def _firma(c, ancho, y_firma, nombre_medico, especialidad_medico, cedula_medico):
    c.line(ancho / 2 - 5 * cm, y_firma, ancho / 2 + 5 * cm, y_firma)
    c.setFont("Helvetica-Bold", 10)
    c.drawCentredString(ancho / 2, y_firma - 14, nombre_medico or MEDICO_CONFIG["nombre"])
    c.setFont("Helvetica", 9)
    c.drawCentredString(ancho / 2, y_firma - 27, especialidad_medico or MEDICO_CONFIG["titulo"])
    c.drawCentredString(ancho / 2, y_firma - 40, f"Ced. Prof. {cedula_medico or MEDICO_CONFIG['cedula']}")


def generar_reporte_radiologico_pdf(ruta_salida: str, paciente, estudio, reporte) -> str:
    """
    paciente: models.Paciente
    estudio: models.EstudioPACS
    reporte: models.ReporteRadiologico
    """
    c = canvas.Canvas(ruta_salida, pagesize=letter)
    ancho, alto = letter
    margen = 2 * cm

    nombre_medico = reporte.nombre_medico or MEDICO_CONFIG["nombre"]
    especialidad_medico = reporte.especialidad_medico or MEDICO_CONFIG["titulo"]
    cedula_medico = reporte.cedula_medico or MEDICO_CONFIG["cedula"]

    y = _encabezado_medico_paciente(
        c, ancho, alto, margen, paciente,
        titulo_examen=f"{estudio.modalidad} — {estudio.descripcion_estudio}",
        modalidad=estudio.modalidad, fecha_estudio=estudio.fecha_estudio,
        nombre_medico=nombre_medico, especialidad_medico=especialidad_medico,
        cedula_medico=cedula_medico, folio=f"RX-{estudio.id:05d}",
    )

    ancho_util = ancho - 2 * margen

    if reporte.tecnica:
        c.setFont("Helvetica-Bold", 10)
        c.drawString(margen, y, "TECNICA:")
        y -= 14
        c.setFont("Helvetica", 10)
        y = _envolver_texto(c, reporte.tecnica, margen, y, ancho_util)
        y -= 10

    c.setFont("Helvetica-Bold", 10)
    c.drawString(margen, y, "HALLAZGOS:")
    y -= 14
    c.setFont("Helvetica", 10)
    y = _envolver_texto(c, reporte.hallazgos, margen, y, ancho_util)
    y -= 14

    c.setFont("Helvetica-Bold", 10)
    c.drawString(margen, y, "CONCLUSION / IMPRESION DIAGNOSTICA:")
    y -= 14
    c.setFont("Helvetica", 10)
    y = _envolver_texto(c, reporte.conclusion, margen, y, ancho_util)

    _firma(c, ancho, 4 * cm, nombre_medico, especialidad_medico, cedula_medico)

    c.setFont("Helvetica-Oblique", 7)
    estado_txt = "REPORTE LIBERADO" if reporte.estado == "liberado" else "BORRADOR — AUN NO LIBERADO"
    c.drawCentredString(ancho / 2, 1.3 * cm, estado_txt)

    c.showPage()
    c.save()
    return ruta_salida


def generar_ecg_pdf(ruta_salida: str, paciente, ecg) -> str:
    """
    paciente: models.Paciente
    ecg: models.Electrocardiograma (con ruta_imagen ya guardada en disco)
    """
    c = canvas.Canvas(ruta_salida, pagesize=letter)
    ancho, alto = letter
    margen = 2 * cm

    nombre_medico = ecg.nombre_medico or MEDICO_CONFIG["nombre"]
    especialidad_medico = ecg.especialidad_medico or MEDICO_CONFIG["titulo"]
    cedula_medico = ecg.cedula_medico or MEDICO_CONFIG["cedula"]

    y = _encabezado_medico_paciente(
        c, ancho, alto, margen, paciente,
        titulo_examen="ELECTROCARDIOGRAMA",
        modalidad="ECG", fecha_estudio=ecg.fecha_creacion,
        nombre_medico=nombre_medico, especialidad_medico=especialidad_medico,
        cedula_medico=cedula_medico, folio=f"ECG-{ecg.id:05d}",
    )

    if ecg.ruta_imagen:
        try:
            alto_img = 7 * cm
            ancho_img = ancho - 2 * margen
            c.drawImage(ecg.ruta_imagen, margen, y - alto_img,
                        width=ancho_img, height=alto_img,
                        preserveAspectRatio=True, anchor='n')
            y -= alto_img + 16
        except Exception:
            c.setFont("Helvetica-Oblique", 9)
            c.drawString(margen, y, "(No se pudo insertar la imagen del ECG)")
            y -= 18

    c.setFont("Helvetica-Bold", 10)
    c.drawString(margen, y, "INTERPRETACION:")
    y -= 14
    c.setFont("Helvetica", 10)
    y = _envolver_texto(c, ecg.interpretacion, margen, y, ancho - 2 * margen)

    _firma(c, ancho, 4 * cm, nombre_medico, especialidad_medico, cedula_medico)

    c.setFont("Helvetica-Oblique", 7)
    estado_txt = "REPORTE LIBERADO" if ecg.estado == "liberado" else "BORRADOR — AUN NO LIBERADO"
    c.drawCentredString(ancho / 2, 1.3 * cm, estado_txt)

    c.showPage()
    c.save()
    return ruta_salida
