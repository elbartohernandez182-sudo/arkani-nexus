"""
receta.py — NEXUS-RAD
Genera recetas medicas en PDF a partir de una ConsultaPSOAP.
Formato basado en la plantilla estandar de receta mexicana
(encabezado del medico, datos del paciente, vitales, tratamiento, firma).
"""
import os
from datetime import datetime
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import cm
from reportlab.pdfgen import canvas

# ── Datos del medico / consultorio ───────────────────────────
# Edita esto con los datos reales del Constructor antes de imprimir recetas reales.
MEDICO_CONFIG = {
    "nombre": "DR. [NOMBRE DEL MEDICO]",
    "titulo": "MEDICO RADIOLOGO",
    "universidad": "UNIVERSIDAD [NOMBRE]",
    "cedula": "CED. PROF. [NUMERO]",
    "direccion": "[Direccion del consultorio]",
    "telefono": "[Telefono]",
}


def generar_receta_pdf(ruta_salida: str, paciente, consulta) -> str:
    """
    Genera un PDF de receta con el formato estandar mexicano.
    paciente: instancia de models.Paciente
    consulta: instancia de models.ConsultaPSOAP (trae nombre_medico/cedula_medico
              capturados automaticamente de la sesion cuando se creo la consulta)
    """
    c = canvas.Canvas(ruta_salida, pagesize=letter)
    ancho, alto = letter
    margen = 2 * cm
    y = alto - margen

    nombre_medico = consulta.nombre_medico or MEDICO_CONFIG["nombre"]
    especialidad = consulta.especialidad_medico or MEDICO_CONFIG["titulo"]
    cedula_medico = consulta.cedula_medico or MEDICO_CONFIG["cedula"]

    # ── Encabezado del medico ──
    c.setFont("Helvetica-Bold", 13)
    c.drawString(margen, y, nombre_medico)
    y -= 16
    c.setFont("Helvetica", 9)
    c.drawString(margen, y, especialidad)
    y -= 13
    c.drawString(margen, y, f"CED. PROF. {cedula_medico}")
    y -= 22

    c.line(margen, y, ancho - margen, y)
    y -= 20

    # ── Datos del paciente ──
    c.setFont("Helvetica", 10)
    c.drawString(margen, y, f"PACIENTE: {paciente.nombre}")
    c.drawString(ancho - margen - 5.5 * cm, y,
                 f"FECHA: {consulta.fecha.strftime('%d/%m/%Y')}")
    y -= 15
    c.drawString(margen, y, f"EXPEDIENTE: {paciente.numero_expediente}")
    c.drawString(ancho - margen - 5.5 * cm, y, f"FOLIO: R-{consulta.id:05d}")
    y -= 25

    # ── Signos vitales ──
    c.setFont("Helvetica-Bold", 9)
    c.drawString(margen, y, "SIGNOS VITALES")
    y -= 14
    c.setFont("Helvetica", 9)
    vitales = (
        f"T/A: {consulta.presion_arterial or '____'} mmHg   "
        f"FC: {consulta.frecuencia_cardiaca or '____'} lpm   "
        f"Temp: {consulta.temperatura or '____'} C   "
        f"Peso: {consulta.peso_kg or '____'} kg   "
        f"Talla: {consulta.talla_cm or '____'} cm"
    )
    c.drawString(margen, y, vitales)
    y -= 25

    c.line(margen, y, ancho - margen, y)
    y -= 20

    # ── Tratamiento / Plan (el cuerpo de la receta) ──
    c.setFont("Helvetica-Bold", 11)
    c.drawString(margen, y, "TRATAMIENTO")
    y -= 20
    c.setFont("Helvetica", 10)
    texto_plan = consulta.plan or "(Sin tratamiento especificado)"
    for linea in texto_plan.split("\n"):
        # Envolver lineas largas a mano, ~90 caracteres por linea
        while len(linea) > 90:
            corte = linea.rfind(" ", 0, 90)
            corte = corte if corte > 0 else 90
            c.drawString(margen, y, linea[:corte])
            linea = linea[corte:].strip()
            y -= 15
        c.drawString(margen, y, linea)
        y -= 15
        if y < 6 * cm:  # evitar chocar con la firma
            break

    # ── Firma y pie ──
    y_firma = 5 * cm
    c.line(margen + 4 * cm, y_firma, ancho - margen - 4 * cm, y_firma)
    c.setFont("Helvetica", 9)
    c.drawCentredString(ancho / 2, y_firma - 14, "Firma del Medico")

    c.setFont("Helvetica-Oblique", 8)
    c.drawCentredString(ancho / 2, 3 * cm,
                         '"Favor de presentar esta receta en su proxima consulta"')
    c.setFont("Helvetica", 8)
    c.drawCentredString(ancho / 2, 2.3 * cm,
                         f"{MEDICO_CONFIG['direccion']}  Tel. {MEDICO_CONFIG['telefono']}")

    c.showPage()
    c.save()
    return ruta_salida
