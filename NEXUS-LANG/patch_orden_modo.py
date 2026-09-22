ENGINE_PATH = "arkani_engine.py"

with open(ENGINE_PATH) as f:
    codigo = f.read()

with open(ENGINE_PATH + ".backup_orden_modo", "w") as f:
    f.write(codigo)
print("Backup creado")

VIEJO = '''    def _decidir_modo(self, texto: str) -> str:
        t = texto.lower()
        if any(p in t for p in self._PALABRAS_VM):
            return "VM"
        palabras_rag = ['archivo','codigo','autogen','mapa','funcion',
                        'modulo','nexus','brain','engine','tools']
        if any(p in t for p in palabras_rag):
            return 'RAG'
        if texto.startswith("autoprograma:"):    return "AGENTE"
        if texto.startswith("evoluciona:"):      return "EVOLUCION"
        if texto.startswith("aprende internet:"):   return "INTERNET"
        if texto.startswith("crea:"):               return "CREAR"
        if texto.startswith("auditar:"):            return "AUDITAR"
        if texto.startswith("olvida:"):             return "OLVIDA"'''

NUEVO = '''    def _decidir_modo(self, texto: str) -> str:
        t = texto.lower()
        # Prefijos de comando explicito PRIMERO -- si el usuario escribio
        # "autoprograma:", "evoluciona:", etc. esa intencion es inequivoca
        # y no debe perderse solo porque el texto tambien contenga una
        # palabra clave generica como "archivo" o "nexus".
        if texto.startswith("autoprograma:"):    return "AGENTE"
        if texto.startswith("evoluciona:"):      return "EVOLUCION"
        if texto.startswith("aprende internet:"):   return "INTERNET"
        if texto.startswith("crea:"):               return "CREAR"
        if texto.startswith("auditar:"):            return "AUDITAR"
        if texto.startswith("olvida:"):             return "OLVIDA"
        if any(p in t for p in self._PALABRAS_VM):
            return "VM"
        palabras_rag = ['archivo','codigo','autogen','mapa','funcion',
                        'modulo','nexus','brain','engine','tools']
        if any(p in t for p in palabras_rag):
            return 'RAG' '''

if VIEJO in codigo:
    codigo = codigo.replace(VIEJO, NUEVO)
    print("Parche C aplicado: prefijos de comando ahora tienen prioridad")
else:
    print("No se encontro el bloque exacto de _decidir_modo")

with open(ENGINE_PATH, "w") as f:
    f.write(codigo)

import ast
try:
    ast.parse(codigo)
    print("Sintaxis valida")
except SyntaxError as e:
    print(f"Error de sintaxis: {e}")
