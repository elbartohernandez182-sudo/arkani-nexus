ENGINE_PATH = "arkani_engine.py"

with open(ENGINE_PATH) as f:
    codigo = f.read()

with open(ENGINE_PATH + ".backup_atajo", "w") as f:
    f.write(codigo)
print("Backup creado")

VIEJO = '''    def agente(self, objetivo: str) -> str:
        return correr_agente(objetivo, mem=self.mem, motor=self.motor)'''

NUEVO = '''    def agente(self, objetivo: str) -> str:
        # Atajo deterministico: para pedidos claros de listar/leer archivos,
        # llamar la herramienta directo en vez de dejar que el modelo
        # (7B) decida -- con modelos pequenos la eleccion de herramienta
        # no siempre es confiable, esto garantiza el resultado correcto
        # para la intencion mas comun sin pasar por el LLM.
        obj_lower = objetivo.lower()
        pide_listar = any(kw in obj_lower for kw in
                          ["lista", "listar", "muestra", "muéstrame", "que archivos"])
        menciona_archivos = any(kw in obj_lower for kw in
                                ["archivo", "carpeta", "directorio"])
        if pide_listar and menciona_archivos:
            try:
                from arkani_tools import listar_archivos
                import re as _re
                m = _re.search(r'carpeta\\s+(\\S+)', obj_lower)
                directorio = f"~/NEXUS/NEXUS-LANG/{m.group(1)}" if m and m.group(1) != "nexus-lang" \\
                             else "~/NEXUS/NEXUS-LANG"
                resultado = listar_archivos(directorio)
                return f"Archivos en {directorio}:\\n{resultado}"
            except Exception as e:
                return f"Error listando archivos: {e}"
        return correr_agente(objetivo, mem=self.mem, motor=self.motor)'''

if VIEJO in codigo:
    codigo = codigo.replace(VIEJO, NUEVO)
    print("Parche B aplicado: atajo determinístico agregado")
else:
    print("No se encontro el bloque exacto de agente()")

with open(ENGINE_PATH, "w") as f:
    f.write(codigo)

import ast
try:
    ast.parse(codigo)
    print("Sintaxis valida")
except SyntaxError as e:
    print(f"Error de sintaxis: {e}")
