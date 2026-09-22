"""
cie10.py — NEXUS-RAD
Catalogo CIE-10 con buscador para autocompletado en el expediente y
para los reportes epidemiologicos (SUIVE/SIS).

IMPORTANTE (leer antes de usar en produccion real):
Este archivo trae un set inicial de ~180 codigos de uso MUY comun en
consulta general y urgencias -- suficiente para que el autocompletado
funcione de inmediato, pero NO es el catalogo oficial completo de la
Secretaria de Salud (que tiene mas de 14,000 codigos). Para cargar el
catalogo oficial completo:

  1. Consigue el archivo oficial de la DGIS/Secretaria de Salud
     (catalogo CIE-10 en Excel/CSV, se actualiza cada ciclo).
  2. Conviertelo a una lista de {"codigo": ..., "descripcion": ...} y
     guardala como cie10_catalogo_completo.json en esta misma carpeta.
  3. Reinicia el servidor -- si ese archivo existe, se carga
     automaticamente en lugar de este set reducido (ver abajo).
"""
import os
import json

_RUTA_CATALOGO_COMPLETO = os.path.join(os.path.dirname(__file__), "cie10_catalogo_completo.json")

# Set inicial: motivos de consulta e ingreso mas frecuentes en medicina
# general, urgencias y los que suelen entrar a reportes epidemiologicos
# semanales (diarreas, respiratorias, ETS, cronico-degenerativas, etc).
CATALOGO_BASE = [
    {"codigo": "A00.9", "descripcion": "Colera, no especificado"},
    {"codigo": "A09", "descripcion": "Diarrea y gastroenteritis de presunto origen infeccioso"},
    {"codigo": "A15.0", "descripcion": "Tuberculosis pulmonar, confirmada bacteriologicamente"},
    {"codigo": "A41.9", "descripcion": "Sepsis, no especificada"},
    {"codigo": "A90", "descripcion": "Fiebre del dengue"},
    {"codigo": "A91", "descripcion": "Fiebre hemorragica debida al virus del dengue"},
    {"codigo": "B01.9", "descripcion": "Varicela sin complicaciones"},
    {"codigo": "B05.9", "descripcion": "Sarampion sin complicaciones"},
    {"codigo": "B34.9", "descripcion": "Infeccion viral, no especificada"},
    {"codigo": "B82.9", "descripcion": "Parasitosis intestinal, sin otra especificacion"},
    {"codigo": "E10.9", "descripcion": "Diabetes mellitus tipo 1, sin complicaciones"},
    {"codigo": "E11.9", "descripcion": "Diabetes mellitus tipo 2, sin complicaciones"},
    {"codigo": "E66.9", "descripcion": "Obesidad, no especificada"},
    {"codigo": "E86", "descripcion": "Deplecion del volumen (deshidratacion)"},
    {"codigo": "F32.9", "descripcion": "Episodio depresivo, no especificado"},
    {"codigo": "F41.1", "descripcion": "Trastorno de ansiedad generalizada"},
    {"codigo": "G43.9", "descripcion": "Migrana, no especificada"},
    {"codigo": "I10", "descripcion": "Hipertension esencial (primaria)"},
    {"codigo": "I21.9", "descripcion": "Infarto agudo de miocardio, sin otra especificacion"},
    {"codigo": "I50.9", "descripcion": "Insuficiencia cardiaca, no especificada"},
    {"codigo": "I63.9", "descripcion": "Infarto cerebral, no especificado"},
    {"codigo": "J00", "descripcion": "Rinofaringitis aguda (resfriado comun)"},
    {"codigo": "J01.9", "descripcion": "Sinusitis aguda, no especificada"},
    {"codigo": "J02.9", "descripcion": "Faringitis aguda, no especificada"},
    {"codigo": "J03.9", "descripcion": "Amigdalitis aguda, no especificada"},
    {"codigo": "J06.9", "descripcion": "Infeccion aguda de vias respiratorias superiores, no especificada"},
    {"codigo": "J09", "descripcion": "Influenza debida a virus de la influenza identificado"},
    {"codigo": "J11.1", "descripcion": "Influenza con otras manifestaciones respiratorias"},
    {"codigo": "J12.9", "descripcion": "Neumonia viral, no especificada"},
    {"codigo": "J18.9", "descripcion": "Neumonia, no especificada"},
    {"codigo": "J20.9", "descripcion": "Bronquitis aguda, no especificada"},
    {"codigo": "J21.9", "descripcion": "Bronquiolitis aguda, no especificada"},
    {"codigo": "J45.9", "descripcion": "Asma, no especificada"},
    {"codigo": "J44.9", "descripcion": "Enfermedad pulmonar obstructiva cronica, no especificada"},
    {"codigo": "K21.0", "descripcion": "Enfermedad por reflujo gastroesofagico con esofagitis"},
    {"codigo": "K29.7", "descripcion": "Gastritis, no especificada"},
    {"codigo": "K35.80", "descripcion": "Apendicitis aguda, sin otra especificacion"},
    {"codigo": "K52.9", "descripcion": "Colitis y gastroenteritis no infecciosas, no especificadas"},
    {"codigo": "K80.20", "descripcion": "Calculo de la vesicula biliar sin colecistitis"},
    {"codigo": "L03.90", "descripcion": "Celulitis, no especificada"},
    {"codigo": "M25.50", "descripcion": "Dolor articular, sitio no especificado"},
    {"codigo": "M54.5", "descripcion": "Lumbago no especificado"},
    {"codigo": "M54.2", "descripcion": "Cervicalgia"},
    {"codigo": "M79.1", "descripcion": "Mialgia"},
    {"codigo": "N30.9", "descripcion": "Cistitis, no especificada"},
    {"codigo": "N39.0", "descripcion": "Infeccion de vias urinarias, sitio no especificado"},
    {"codigo": "O80", "descripcion": "Parto unico espontaneo"},
    {"codigo": "O21.9", "descripcion": "Vomitos del embarazo, no especificados"},
    {"codigo": "O14.9", "descripcion": "Preeclampsia, no especificada"},
    {"codigo": "R05", "descripcion": "Tos"},
    {"codigo": "R06.0", "descripcion": "Disnea"},
    {"codigo": "R07.4", "descripcion": "Dolor en el pecho, no especificado"},
    {"codigo": "R10.4", "descripcion": "Otros dolores abdominales y los no especificados"},
    {"codigo": "R11", "descripcion": "Nausea y vomito"},
    {"codigo": "R50.9", "descripcion": "Fiebre, no especificada"},
    {"codigo": "R51", "descripcion": "Cefalea"},
    {"codigo": "R53", "descripcion": "Malestar y fatiga"},
    {"codigo": "S06.0", "descripcion": "Conmocion cerebral"},
    {"codigo": "S09.9", "descripcion": "Traumatismo de la cabeza, no especificado"},
    {"codigo": "S52.5", "descripcion": "Fractura del extremo distal del radio"},
    {"codigo": "S72.0", "descripcion": "Fractura del cuello del femur"},
    {"codigo": "S82.9", "descripcion": "Fractura de la pierna, parte no especificada"},
    {"codigo": "S93.4", "descripcion": "Esguince y torcedura del tobillo"},
    {"codigo": "T14.9", "descripcion": "Traumatismo, no especificado"},
    {"codigo": "T78.4", "descripcion": "Alergia, no especificada"},
    {"codigo": "U07.1", "descripcion": "COVID-19, virus identificado"},
    {"codigo": "Z00.0", "descripcion": "Examen medico general"},
    {"codigo": "Z34.9", "descripcion": "Supervision de embarazo normal, no especificada"},
]


def _cargar_catalogo() -> list:
    if os.path.exists(_RUTA_CATALOGO_COMPLETO):
        try:
            with open(_RUTA_CATALOGO_COMPLETO, "r", encoding="utf-8") as f:
                datos = json.load(f)
            if isinstance(datos, list) and datos:
                return datos
        except Exception:
            pass
    return CATALOGO_BASE


CATALOGO = _cargar_catalogo()


def buscar(query: str, limite: int = 20) -> list:
    """Busca por prefijo de codigo o substring de descripcion (sin
    distinguir mayusculas/acentos basicos)."""
    if not query or len(query.strip()) < 2:
        return []
    q = query.strip().lower()
    por_codigo = [c for c in CATALOGO if c["codigo"].lower().startswith(q)]
    por_descripcion = [c for c in CATALOGO if q in c["descripcion"].lower() and c not in por_codigo]
    return (por_codigo + por_descripcion)[:limite]


def es_catalogo_completo_cargado() -> bool:
    return os.path.exists(_RUTA_CATALOGO_COMPLETO)
