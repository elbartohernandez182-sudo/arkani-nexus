"""
arkani_office_chat.py — herramienta del chat de Arkani: generar_documento  (OFFICE_V2)
Arkani redacta (sin herramientas, directo al motor) y guarda el resultado en NEXUS-OFFICE → "Mis archivos".
El usuario recibe un enlace que abre el archivo ya cargado en OFFICE, listo para editar y exportar.
"""
import os, re, json, socket, urllib.request
import html as H
from datetime import datetime

OFFICE = os.environ.get("ARKANI_OFFICE_URL", "http://127.0.0.1:8095")
OLLAMA = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434")
MOTOR = os.environ.get("ARKANI_MOTOR_OFFICE", "arkani:latest")


def _ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.connect(("10.255.255.255", 1)); ip = s.getsockname()[0]; s.close()
        return ip
    except Exception:
        return "localhost"


def _pedir(prompt):
    d = json.dumps({"model": MOTOR, "prompt": prompt, "stream": False,
                    "options": {"temperature": 0.4, "num_ctx": 8192, "num_predict": 2500}}).encode()
    r = urllib.request.urlopen(urllib.request.Request(OLLAMA + "/api/generate", data=d,
                                                      headers={"Content-Type": "application/json"}), timeout=280)
    return re.sub(r"<think>.*?</think>", "", json.loads(r.read()).get("response", ""), flags=re.S).strip()


def _json_de(t):
    m = re.search(r"(\[.*\]|\{.*\})", t, re.S)
    return json.loads(m.group(1)) if m else None


def _md_a_html(t):
    s = []
    for l in t.splitlines():
        l = l.rstrip()
        if not l:
            continue
        e = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", H.escape(l.lstrip("#-* ").strip()))
        s.append(f"<h2>{e}</h2>" if l.startswith("#") else f"<ul><li>{e}</li></ul>" if re.match(r"^\s*[-*•]\s", l) else f"<p>{e}</p>")
    return "\n".join(s)


def generar_documento(tipo: str, tema: str, titulo: str = "") -> str:
    """Crea un documento Word, una presentación PowerPoint o una hoja de Excel en NEXUS-OFFICE y la deja en "Mis archivos" con un enlace para abrirla y editarla.

    tipo: documento (oficios, cartas, informes, reportes), presentacion (diapositivas) u hoja (tablas, horarios, controles)
    tema: qué debe contener, con todos los detalles que dio el usuario
    titulo: nombre corto del archivo (opcional)
    """
    tipo = (tipo or "documento").lower().strip()
    tipo = {"word": "documento", "docx": "documento", "presentación": "presentacion", "powerpoint": "presentacion",
            "pptx": "presentacion", "excel": "hoja", "xlsx": "hoja", "tabla": "hoja"}.get(tipo, tipo)
    if tipo not in ("documento", "presentacion", "hoja"):
        return "Tipo no válido: usa documento, presentacion u hoja."
    if len((tema or "").strip()) < 5:
        return "Necesito saber qué debe contener el archivo."
    titulo = (titulo or tema)[:60].strip()
    try:
        if tipo == "presentacion":
            r = _pedir(f"Crea el contenido de una presentación en español sobre: {tema}. Responde SOLO con JSON: "
                       '[{"titulo":"...","puntos":["...","..."]}, ...] de 5 a 8 diapositivas.')
            diap = _json_de(r) or [{"titulo": titulo, "puntos": [r[:300]]}]
            datos = {"titulo": titulo, "D": diap}; resumen = f"{len(diap)} diapositivas"
        elif tipo == "hoja":
            r = _pedir(f"Crea una tabla en español para: {tema}. Responde SOLO con JSON: "
                       '[["Encabezado1","Encabezado2"],["dato","dato"]] (máximo 20 filas y 8 columnas).')
            filas = [[str(c) for c in f] for f in (_json_de(r) or [["Arkani"], [r[:300]]])]
            datos = {"titulo": titulo, "F": filas}; resumen = f"{len(filas)} filas × {len(filas[0]) if filas else 0} columnas"
        else:
            r = _pedir(f"Redacta en español, con títulos y párrafos claros (usa ## para títulos), listo para usarse: {tema}")
            datos = {"titulo": titulo, "html": _md_a_html(r)}; resumen = f"{len(r.split())} palabras"
    except Exception as e:
        return f"No pude redactarlo (¿está libre el motor?): {e}"
    nombre = re.sub(r"[^\w\-]+", "_", titulo)[:50] + datetime.now().strftime("_%m%d_%H%M")
    try:
        cuerpo = json.dumps({"nombre": nombre, "tipo": tipo, "datos": datos}).encode()
        urllib.request.urlopen(urllib.request.Request(OFFICE + "/api/guardar", data=cuerpo,
                                                      headers={"Content-Type": "application/json"}), timeout=20)
    except Exception as e:
        return f"Lo redacté pero NEXUS-OFFICE no respondió ({e}). ¿Está encendido? (arkani estado)"
    url = f"http://{_ip()}:8095/?abrir={nombre}"
    return (f"✅ Listo: {({'documento': 'documento', 'presentacion': 'presentación', 'hoja': 'hoja de cálculo'}[tipo])} "
            f"«{titulo}» ({resumen}). Quedó en NEXUS-OFFICE → Mis archivos como {nombre}. Ábrelo aquí: {url} "
            f"(ahí lo editas y lo exportas a {'Word' if tipo == 'documento' else 'PowerPoint' if tipo == 'presentacion' else 'Excel'}).")


generar_documento._arkani_timeout = 300
HERRAMIENTAS_OFFICE = {"generar_documento": generar_documento}
