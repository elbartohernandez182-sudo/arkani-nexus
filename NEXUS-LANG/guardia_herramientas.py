"""
guardia_herramientas.py — decide si un mensaje NO necesita herramientas (lo usan el cerebro y el examen)
Saludos/cortesía, cuentas, conversiones y "escribe código" se contestan directo: al modelo no se le
ofrecen herramientas, así no puede llamar estado_sistema a un "hola" ni generar_imagen a una función.
"""
import re

_CORTESIA = re.compile(r"^\W*(hola|buen[oa]s?( d[ií]as| tardes| noches)?|qu[eé] (onda|tal)|hey|oye|saludos|gracias|"
                       r"muchas gracias|ok|okay|va|vale|perfecto|listo|adi[oó]s|nos vemos|hasta (luego|ma[nñ]ana)|"
                       r"eso es todo|bien,? (y|gracias)|est[aá] bien)\b[\w\s,.!¡¿?áéíóúñ]{0,40}$", re.I)
_CUENTA = re.compile(r"^\W*(cu[aá]nto (es|son|da)|calcula|multiplica|divide|suma|resta|convierte|"
                     r"cu[aá]nt[oa]s? \w+ son)\b[\s\d.,%°+\-*/x×÷()a-záéíóúñ]*\??$", re.I)
_CODIGO = re.compile(r"\b(escribe|esc[ríi]beme|haz|hazme|crea|cr[eé]ame|programa|genera|dame|implementa|corrige|"
                     r"optimiza|explica)\b.{0,60}\b(funci[oó]n|c[oó]digo|script|clase|programa|algoritmo|juego|"
                     r"m[eé]todo|bucle|consulta sql|regex|api|endpoint|test|prueba unitaria)\b", re.I)
_PIDE_HERRAMIENTA = re.compile(r"(/|\.\w{2,4}\b|imagen|foto|dibuj|video|logo|ilustraci|archivo|carpeta|memoria|"
                               r"biblioteca|busca|internet|web|nexus-rad|worklist|paciente|expediente|gpu|vram|"
                               r"servidor|estado del|motor|precio|bolsa|acci[oó]n de|bitcoin|cripto|d[oó]lar|mercado|agenda|cita|recordatorio|recu[eé]rdame|evento|calendario|compromiso|documento|oficio|presentaci[oó]n|diapositiva|excel|hoja de c[aá]lculo|word|powerpoint|office)", re.I)


def sin_herramientas(pregunta: str) -> bool:
    t = re.sub(r"^\[Mensaje desde el modulo [^\]]*\]\s*", "", pregunta or "").strip()
    if not t or _PIDE_HERRAMIENTA.search(t):
        return False
    return bool(_CORTESIA.match(t) or _CUENTA.match(t) or _CODIGO.search(t))
