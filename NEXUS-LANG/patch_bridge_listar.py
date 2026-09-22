BRIDGE_PATH = "arkani_bridge.py"

with open(BRIDGE_PATH) as f:
    codigo = f.read()

with open(BRIDGE_PATH + ".backup_atajo", "w") as f:
    f.write(codigo)
print("Backup creado")

VIEJO = '''def decidir_modo(pregunta):
    p = pregunta.lower()
    if any(k in p for k in KEYWORDS_EVOLVE):
        return "EVOLVE"
    if any(k in p for k in KEYWORDS_BRAIN):
        return "BRAIN"
    if any(k in p for k in KEYWORDS_AGENTE):
        return "AGENTE"
    if any(k in p for k in KEYWORDS_RAD):
        return "RAD"
    return "CORE"'''

NUEVO = '''KEYWORDS_LISTAR = [
    'lista los archivos', 'lista tus archivos', 'lista archivos',
    'muestra los archivos', 'muestra tus archivos', 'muestra el contenido',
    'que archivos tienes', 'ver tus archivos', 'ver mis archivos',
]

def decidir_modo(pregunta):
    p = pregunta.lower()
    # Atajo: pedidos claros de listar/ver archivos van directo a
    # herramientas reales -- nunca deben generar codigo nuevo con BRAIN,
    # sin importar si la frase tambien contiene la palabra "autoprograma".
    if any(k in p for k in KEYWORDS_LISTAR):
        return "LISTAR"
    if any(k in p for k in KEYWORDS_EVOLVE):
        return "EVOLVE"
    if any(k in p for k in KEYWORDS_BRAIN):
        return "BRAIN"
    if any(k in p for k in KEYWORDS_AGENTE):
        return "AGENTE"
    if any(k in p for k in KEYWORDS_RAD):
        return "RAD"
    return "CORE"'''

if VIEJO in codigo:
    codigo = codigo.replace(VIEJO, NUEVO)
    print("Paso 1 OK: modo LISTAR agregado a decidir_modo()")
else:
    print("FALLO paso 1: no se encontro decidir_modo() exacto")

VIEJO2 = '''    if modo == "BRAIN" and BRAIN_DISPONIBLE:'''

NUEVO2 = '''    if modo == "LISTAR":
        try:
            import sys, os as _os
            sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))
            from arkani_tools import listar_archivos
            directorio = "~/NEXUS/NEXUS-LANG"
            p = pregunta.lower()
            for palabra in p.replace(",", " ").split():
                candidato = f"~/NEXUS/NEXUS-LANG/{palabra}"
                if _os.path.isdir(_os.path.expanduser(candidato)):
                    directorio = candidato
                    break
            return f"Archivos en {directorio}:\\n{listar_archivos(directorio)}"
        except Exception as e:
            return f"Error listando archivos: {e}"

    if modo == "BRAIN" and BRAIN_DISPONIBLE:'''

if VIEJO2 in codigo:
    codigo = codigo.replace(VIEJO2, NUEVO2)
    print("Paso 2 OK: manejo de modo LISTAR agregado en procesar()")
else:
    print("FALLO paso 2: no se encontro el bloque BRAIN exacto")

with open(BRIDGE_PATH, "w") as f:
    f.write(codigo)

import ast
try:
    ast.parse(codigo)
    print("Sintaxis valida")
except SyntaxError as e:
    print(f"Error de sintaxis: {e}")
