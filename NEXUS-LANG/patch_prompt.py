ENGINE_PATH = "arkani_engine.py"

with open(ENGINE_PATH) as f:
    codigo = f.read()

with open(ENGINE_PATH + ".backup_prompt", "w") as f:
    f.write(codigo)
print("Backup creado")

VIEJO = '''- guardar_reporte(titulo, contenido)
- vm_estado()                  — dict con neuronas/ejecuciones/evoluciones/uptime
- vm_ejecutar_todo()           — ejecuta todas las instrucciones del hipocampo
- vm_ejecutar_una(direccion)   — ejecuta una instruccion por numero de direccion
- vm_listar()                  — lista todas las instrucciones cargadas en VM
- aprender_internet(tema)      — busca y descarga conocimiento de la web
- crear_programa(descripcion)  — genera un programa Python completo

FORMATO (elige UNO):'''

NUEVO = '''- guardar_reporte(titulo, contenido)
- vm_estado()                  — dict con neuronas/ejecuciones/evoluciones/uptime
- vm_ejecutar_todo()           — ejecuta todas las instrucciones del hipocampo
- vm_ejecutar_una(direccion)   — ejecuta una instruccion por numero de direccion
- vm_listar()                  — lista todas las instrucciones cargadas en VM

REGLA DE PRIORIDAD: si una herramienta de la lista de arriba ya resuelve
lo que se pide, USALA DIRECTO. NUNCA uses "evolucionar" para tareas que
listar_archivos, leer_archivo o buscar_en_nexus ya resuelven.
"evolucionar" es SOLO para cuando el usuario pide crear una capacidad
que no existe en ninguna herramienta de la lista.

FORMATO (elige UNO):'''

if VIEJO in codigo:
    codigo = codigo.replace(VIEJO, NUEVO)
    print("Prompt actualizado")
else:
    print("No se encontro el bloque exacto")

with open(ENGINE_PATH, "w") as f:
    f.write(codigo)

import ast
try:
    ast.parse(codigo)
    print("Sintaxis valida")
except SyntaxError as e:
    print(f"Error de sintaxis: {e}")
