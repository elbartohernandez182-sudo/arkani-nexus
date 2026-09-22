ENGINE_PATH = "arkani_engine.py"

with open(ENGINE_PATH) as f:
    codigo = f.read()

with open(ENGINE_PATH + ".backup_memlargo", "w") as f:
    f.write(codigo)
print("Backup creado")

VIEJO = '''        keywords = {p.lower().strip("?¿.,") for p in pregunta.split()
                    if len(p) > 3 and p.lower() not in stopwords}
        if not keywords:
            return ""
        resultados = []
        for c in antiguas:
            texto = (c.get("pregunta","") + " " + c.get("respuesta","")).lower()
            score = sum(1 for k in keywords if k in texto)
            if score >= 1:
                resultados.append((score, c))'''

NUEVO = '''        keywords = {p.lower().strip("?¿.,") for p in pregunta.split()
                    if len(p) > 3 and p.lower() not in stopwords}
        if not keywords:
            return ""
        resultados = []
        for c in antiguas:
            texto = (c.get("pregunta","") + " " + c.get("respuesta","")).lower()
            score = sum(1 for k in keywords if k in texto)
            # Umbral elevado: antes bastaba 1 palabra en comun (score>=1),
            # ahora se requiere mayoria de las keywords para evitar
            # respuestas "recicladas" por coincidencia superficial.
            # Con GPU dedicada el modelo puede pensar de cero cada vez.
            if score >= max(2, len(keywords) - 1):
                resultados.append((score, c))'''

if VIEJO in codigo:
    codigo = codigo.replace(VIEJO, NUEVO)
    print("Parche A aplicado: umbral de coincidencia elevado")
else:
    print("No se encontro el bloque exacto de memoria_largo_plazo")

with open(ENGINE_PATH, "w") as f:
    f.write(codigo)

import ast
try:
    ast.parse(codigo)
    print("Sintaxis valida")
except SyntaxError as e:
    print(f"Error de sintaxis: {e}")
