"""
ARKANI BRIDGE v1.3
Conecta core + agent + brain + NEXUS-RAD
"""
import requests

try:
    from nexus_brain import NexusBrain
    brain = NexusBrain()
    BRAIN_DISPONIBLE = True
except Exception:
    BRAIN_DISPONIBLE = False

try:
    from nexus_evolve import NexusEvolve
    evolve = NexusEvolve()
    EVOLVE_DISPONIBLE = True
except Exception:
    EVOLVE_DISPONIBLE = False

NEXUS_RAD_URL = "http://127.0.0.1:8090"

KEYWORDS_AGENTE = [
    'busca en internet', 'navega', 'descarga', 'ejecuta',
    'crea un archivo', 'lista archivos', 'instala', 'agente'
]

KEYWORDS_BRAIN = [
    'autoprograma', 'evoluciona', 'escribe codigo',
    'crea funcion', 'genera modulo'
]
KEYWORDS_EVOLVE = [
    'autocuracion', 'autocuracion', 'repara errores',
    'escanea errores', 'ciclo autocuracion', 'auto-curacion',
    'ciclo autocuración', 'escaner', 'escanear archivos', 'escanea'
]
KEYWORDS_RAD = [
    'expediente', 'paciente', 'estudio radiologico', 'estudios radiologicos',
    'worklist', 'historial clinico', 'antecedentes del paciente',
    'nexus-rad', 'nexus rad'
]

KEYWORDS_LISTAR = [
    'lista los archivos', 'lista tus archivos', 'lista archivos',
    'muestra los archivos', 'muestra tus archivos', 'muestra el contenido',
    'que archivos tienes', 'ver tus archivos', 'ver mis archivos',
    # v6: variantes que caian en CORE y hacian inventar la lista
    'muestrame los archivos', 'muéstrame los archivos', 'muestrame tus archivos',
    'muéstrame tus archivos', 'muestrame todos los archivos',
    'muéstrame todos los archivos', 'archivos que usas', 'archivos que uses',
    'que archivos usas', 'qué archivos usas', 'qué archivos tienes',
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
    return "CORE"

def _consultar_nexus_rad(pregunta):
    """
    Consulta basica de solo lectura a NEXUS-RAD. No interpreta lenguaje
    natural todavia (ej. no distingue "el paciente Juan Perez" de otro
    nombre) — eso queda para cuando el servidor GPU permita mejor NLU.
    Por ahora: si menciona 'worklist' devuelve la lista de estudios
    pendientes; si no, devuelve la lista general de pacientes.
    """
    try:
        p = pregunta.lower()
        if 'worklist' in p or 'estudios pendientes' in p:
            r = requests.get(f"{NEXUS_RAD_URL}/pacs/worklist/", timeout=5)
            r.raise_for_status()
            estudios = r.json()
            if not estudios:
                return "No hay estudios en el worklist de NEXUS-RAD."
            lineas = [f"- {e['modalidad']} | {e['descripcion_estudio']} | estado: {e['estado']}"
                      for e in estudios[:10]]
            return "Worklist NEXUS-RAD:\n" + "\n".join(lineas)
        else:
            r = requests.get(f"{NEXUS_RAD_URL}/pacientes/", timeout=5)
            r.raise_for_status()
            pacientes = r.json()
            if not pacientes:
                return "No hay pacientes registrados todavia en NEXUS-RAD."
            lineas = [f"- {p['numero_expediente']}: {p['nombre']}" for p in pacientes[:10]]
            return "Pacientes en NEXUS-RAD:\n" + "\n".join(lineas)
    except requests.exceptions.ConnectionError:
        return ("No pude conectar con NEXUS-RAD (127.0.0.1:8090). "
                "¿Esta corriendo? (uvicorn main:app --port 8090 en ~/NEXUS/NEXUS-RAD)")
    except Exception as e:
        return f"Error consultando NEXUS-RAD: {e}"

def procesar(pregunta, engine=None):
    modo = decidir_modo(pregunta)

    if modo == "LISTAR":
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
            return f"Archivos en {directorio}:\n{listar_archivos(directorio)}"
        except Exception as e:
            return f"Error listando archivos: {e}"

    if modo == "BRAIN" and BRAIN_DISPONIBLE:
        try:
            partes = pregunta.split(':', 1)
            if len(partes) > 1:
                tarea = partes[1].strip().split('\n')[0].replace(' ','_')
                logica = partes[1].strip() if '\n' in partes[1] else f"def {tarea}():\n    pass"
            else:
                tarea = pregunta.replace('autoprograma','').replace('evoluciona','').strip().replace(' ','_')
                logica = f"def {tarea}():\n    pass"
            resultado = brain.auto_evolve(tarea, logica)
            return f"✅ Brain: {resultado}"
        except Exception as e:
            return f"Error brain: {e}"

    elif modo == "EVOLVE" and EVOLVE_DISPONIBLE:
        try:
            p = pregunta.lower()
            if 'escanea' in p:
                r = evolve.escanear_autogen()
                return f"Escaneo: {len(r[chr(111)+chr(107)])} OK, {len(r[chr(101)+chr(114)+chr(114)+chr(111)+chr(114)+chr(101)+chr(115)])} errores"
            else:
                return evolve.ciclo_autocuracion()
        except Exception as e:
            return f"Error evolve: {e}"
    elif modo == "AGENTE":
        try:
            from arkani_agent import correr_agente
            return correr_agente(pregunta)
        except Exception as e:
            return f"Error agente: {e}"

    elif modo == "RAD":
        return _consultar_nexus_rad(pregunta)

    else:
        try:
            if engine:
                return engine.chat(pregunta)
            return "Engine no disponible"
        except Exception as e:
            return f"Error core: {e}"

def estado_bridge():
    try:
        from arkani_agent import correr_agente
        agente_ok = True
    except:
        agente_ok = False
    try:
        r = requests.get(f"{NEXUS_RAD_URL}/pacientes/", timeout=2)
        rad_ok = r.status_code == 200
    except Exception:
        rad_ok = False
    return {
        "bridge": "ONLINE",
        "brain": BRAIN_DISPONIBLE,
        "agente": agente_ok,
        "nexus_rad": rad_ok,
        "version": "1.3"
    }

if __name__ == "__main__":
    print("Bridge v1.3", estado_bridge())
