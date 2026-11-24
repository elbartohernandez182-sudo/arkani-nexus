#!/usr/bin/env python3
"""
cosecha_codigo.py — Destilación de PROGRAMACIÓN verificada por ejecución
=======================================================================
1. Un maestro "proponente" (por defecto llama3.1:8b) inventa ejercicios variados por tema.
2. El maestro de código (por defecto qwen2.5-coder:14b, ganador del examen) escribe
   la solución + pruebas pytest, en el formato del taller.
3. Se ejecuta en el SANDBOX Docker del taller (sin red, memoria limitada).
4. SOLO lo que pasa sus pruebas entra a memoria_fractal/destilacion/dataset_codigo.jsonl.
   Si falla, el maestro recibe el error y tiene 1 intento de corrección (también se aprende).
Nunca usa las tareas del examen (examen_programacion.py): se excluyen por nombre.

Uso:
  python3 cosecha_codigo.py --horas 6
  python3 cosecha_codigo.py --estado
  ARKANI_MAESTRO_CODIGO=qwen3:14b python3 cosecha_codigo.py --horas 3   (otro maestro)
"""
import os
import re
import sys
import json
import time
import random
import hashlib
import argparse
from pathlib import Path
from datetime import datetime

if "ciencia" in sys.argv or "todos" in sys.argv or "web" in sys.argv:          # sandbox ampliado, antes de cargar el taller
    os.environ.setdefault("ARKANI_SANDBOX_IMAGEN", "arkani-sandbox-ciencia:latest")
    os.environ.setdefault("ARKANI_SANDBOX_MEMORIA", "2g")
    os.environ.setdefault("ARKANI_SANDBOX_TIEMPO", "120")
sys.path.insert(0, str(Path(__file__).resolve().parent))
import arkani_taller as T

MAESTRO = os.environ.get("ARKANI_MAESTRO_CODIGO", "qwen2.5-coder:14b")
PROPONENTE = os.environ.get("ARKANI_PROPONENTE", "llama3.1:8b")
D = T.NEXUS_DIR / "memoria_fractal" / "destilacion"
DATASET = D / "dataset_codigo.jsonl"
VISTOS = D / "codigo_vistos.json"
EXAMEN = {"ventana_hu", "fusionar_intervalos", "edad_dicom", "cache_lru", "evaluador_expresiones",
          "busqueda_binaria", "agrupar_estudios", "rle", "orden_dependencias", "dijkstra"}

TEMAS = [
    "manejo de cadenas de texto", "listas y diccionarios", "fechas y horas con datetime",
    "validación de datos de entrada", "recursión", "ordenamiento personalizado", "búsqueda en estructuras",
    "pilas y colas", "árboles binarios", "grafos y recorridos BFS/DFS", "programación dinámica",
    "expresiones regulares", "parseo de CSV en memoria", "JSON y estructuras anidadas",
    "clases y programación orientada a objetos", "manejo de errores y excepciones",
    "matemáticas: primos, MCD, combinatoria", "matrices y geometría 2D", "estadística básica",
    "conversión de unidades médicas", "cálculos de dosis y superficie corporal",
    "procesamiento de arreglos numéricos con numpy", "imágenes como matrices con numpy",
    "metadatos de estudios de imagen (diccionarios tipo DICOM)", "cálculos radiológicos (volúmenes, índices)",
    "generadores e iteradores", "decoradores", "caché y memoización", "simulación con estado",
    "lógica de juegos de tablero (tetris, gato, laberintos)", "colisiones y física simple 2D",
    "planificación de tareas y horarios", "inventarios y facturación", "texto: tokenizar y contar palabras",
]

TEMAS_CIENCIA = [
    "pandas: limpiar y agrupar tablas de datos", "pandas: estadísticas de estudios por modalidad y fecha",
    "numpy: álgebra lineal y estadística", "numpy: procesar imágenes como matrices (ventanas, máscaras, histogramas)",
    "scikit-learn: clasificación con validación cruzada", "scikit-learn: regresión y métricas de error",
    "scikit-learn: preprocesamiento y pipelines", "PyTorch: tensores y operaciones básicas",
    "PyTorch: una red neuronal pequeña que aprende una función simple", "PyTorch: Dataset y DataLoader propios",
    "Keras (backend torch): modelo secuencial pequeño y su entrenamiento", "Keras: capas y forma de las salidas",
    "Flask: API con rutas y JSON probada con el cliente de pruebas", "FastAPI: endpoints con validación probados con TestClient",
    "SQL con sqlite3: crear tablas, consultas con JOIN y agregados", "SQLAlchemy: modelos y consultas",
    "pruebas con pytest: parametrize y fixtures", "juegos: lógica de Tetris (piezas, rotación, líneas completas)",
    "juegos: lógica de serpiente, colisiones y puntuación", "pygame (sin pantalla): sprites y colisiones",
    "imágenes médicas: ventanas de Hounsfield y normalización con numpy",
    "imágenes médicas: medir áreas y diámetros en máscaras binarias",
    "imágenes médicas: metadatos tipo DICOM y anonimización de diccionarios",
    "OpenCV (headless): filtros, umbrales y contornos sobre imágenes sintéticas",
]
TEMAS_WEB = [
    "HTML semántico: generar una página completa (head, meta viewport, header, main, footer) como texto",
    "HTML: formulario de registro de pacientes con validaciones (required, type email, pattern)",
    "HTML: tabla dinámica generada desde una lista de diccionarios, con encabezados y filas",
    "CSS: hoja de estilos responsiva con media queries, flexbox y grid generada como texto",
    "CSS: tema claro y oscuro con variables CSS (:root) generado como texto",
    "Flask + Jinja2: página con plantilla, variables, ciclos for y condicionales, probada con el cliente de pruebas",
    "Flask: formulario POST que valida datos y muestra errores en el HTML",
    "FastAPI: endpoint que devuelve HTMLResponse con una tabla de estudios",
    "dashboard web: generar HTML con tarjetas de indicadores (KPI) a partir de datos",
    "accesibilidad web: etiquetas label, atributos alt y aria en HTML generado",
    "JavaScript como texto: generar un script que agregue eventos a botones (verificar estructura con expresiones regulares)",
    "SEO básico: generar etiquetas meta, título y encabezados jerárquicos correctos",
]
TEMAS_MUNDO = [   # TEMAS_MUNDO: lo que necesita el Memoverso (todo verificable en Python, sin red)
    "tiempo real: sala de chat en memoria con asyncio (usuarios conectados, salas, mensajes a todos y privados)",
    "FastAPI WebSocket: endpoint de chat probado con TestClient.websocket_connect",
    "geolocalización: distancia haversine y usuarios cercanos dentro de un radio",
    "privacidad de ubicación: redondear coordenadas a una cuadrícula y retrasar las actualizaciones",
    "Bluetooth: identificadores efímeros que rotan cada N minutos (HMAC por intervalo) y distancia aproximada por RSSI",
    "perfiles: visibilidad pública, privada y oculta, y quién puede ver o escribir a quién",
    "market: inventario, carrito, órdenes y saldo con validaciones",
    "matching social: solo mayores de 18, intereses en común, bloqueos y likes mutuos",
    "moderación: bloquear y reportar usuarios, límite de mensajes por minuto (rate limiting)",
    "salas virtuales: entrar y salir, capacidad máxima, posiciones de avatares en una cuadrícula",
    "multijugador: estados de posición con marca de tiempo, interpolación y descarte de mensajes viejos",
    "glTF: leer un archivo .glb con struct (encabezado, chunk JSON) y validar sus mallas",
    "mapas: generar y validar GeoJSON de puntos de interés",
    "three.js como texto: generar una página HTML con escena, cámara, luz y un objeto (verificar estructura)",
    "WebXR como texto: página con botón de realidad aumentada y comprobación de soporte (verificar estructura)",
]
SISTEMA_PROPONENTE = ("Eres un profesor de programación en Python. Propón ejercicios CLAROS y AUTOCONTENIDOS "
                      "(una función o clase; sin archivos externos ni red; si el tema menciona una biblioteca, úsala; "
                      "los datos de prueba se generan dentro del código; para HTML/CSS las pruebas revisan la estructura con "
                      "BeautifulSoup o con búsquedas de texto). "
                      "Responde SOLO con una lista numerada, un ejercicio por línea, empezando con "
                      "'función <nombre>(...) que ...' o 'clase <Nombre> que ...'.")


def _ollama(modelo, mensajes, temperatura=0.4, prediccion=3000):
    import requests
    p = {"model": modelo, "messages": mensajes, "stream": False, "think": False,
         "options": {"temperature": temperatura, "num_predict": prediccion, "num_ctx": 8192}}
    r = requests.post(f"{T.OLLAMA}/api/chat", json=p, timeout=900)
    if r.status_code == 400 and "think" in r.text.lower():
        p.pop("think"); r = requests.post(f"{T.OLLAMA}/api/chat", json=p, timeout=900)
    r.raise_for_status()
    return re.sub(r"<think>.*?</think>", "", r.json().get("message", {}).get("content", ""), flags=re.S).strip()


def _cargar(ruta, defecto):
    try:
        return json.loads(Path(ruta).read_text(encoding="utf-8"))
    except Exception:
        return defecto


def proponer(tema, n=5):
    txt = _ollama(PROPONENTE, [{"role": "system", "content": SISTEMA_PROPONENTE},
                               {"role": "user", "content": f"Propón {n} ejercicios distintos de nivel intermedio sobre: {tema}."}],
                  temperatura=0.9, prediccion=900)
    pedidos = []
    for l in txt.splitlines():
        l = re.sub(r"^\s*\d+[\.\)]\s*", "", l).strip(" -*")
        if re.match(r"^(funci[oó]n|clase)\s+\w+", l, re.I) and 25 < len(l) < 400:
            nombre = re.match(r"^(?:funci[oó]n|clase)\s+(\w+)", l, re.I).group(1).lower()
            if not any(e in nombre for e in EXAMEN):
                pedidos.append(l)
    return pedidos


_ESTANDAR = {"pytest", "math", "re", "numpy", "np", "collections", "itertools", "functools", "typing", "datetime",
             "json", "random", "unittest", "heapq", "copy", "os", "sys", "string", "statistics", "fractions",
             "decimal", "dataclasses", "enum", "bisect", "time", "operator", "csv", "io", "textwrap", "abc"}


def _normalizar_pruebas(pruebas: str) -> str:
    """El sandbox guarda la solución como modulo.py: corrige 'from quicksort import *' → 'from modulo import *'."""
    def from_(m):
        mod = m.group(2)
        return m.group(0) if mod.split(".")[0] in _ESTANDAR or mod == "modulo" else f"{m.group(1)}from modulo import"
    def imp(m):
        mod = m.group(2)
        return m.group(0) if mod in _ESTANDAR or mod == "modulo" else f"{m.group(1)}import modulo as {mod}"
    pruebas = re.sub(r"^(\s*)from\s+([\w\.]+)\s+import", from_, pruebas, flags=re.M)
    pruebas = re.sub(r"^(\s*)import\s+(\w+)\s*$", imp, pruebas, flags=re.M)
    if "modulo" not in pruebas:
        pruebas = "from modulo import *\n" + pruebas
    return pruebas


def resolver(pedido):
    """Maestro de código resuelve con el formato del taller; 1 corrección si falla."""
    mensajes = [{"role": "system", "content": T._sistema()},
                {"role": "user", "content": f"PEDIDO: {pedido}\nIMPORTANTE: el archivo de la solución se llama modulo.py; "
                                            f"en PRUEBAS importa SIEMPRE con: from modulo import *. Si el código genera HTML o CSS, las pruebas deben revisar la estructura con BeautifulSoup o buscar fragmentos con in; NUNCA compares el texto completo exacto."}]
    for intento in (1, 2):
        texto = _ollama(MAESTRO, mensajes, temperatura=0.2)
        try:
            prop = T.extraer_propuesta(texto)
        except ValueError as e:
            err = str(e); res = None
        else:
            prop["pruebas"] = _normalizar_pruebas(prop["pruebas"])
            err = T._revisar_sintaxis(prop)
            res = None if err else T.ejecutar_en_sandbox(prop["modulo"], prop["pruebas"])
            if res and res.get("ok"):
                return prop, intento, None
            if res:
                err = res.get("resumen") or res.get("detalle") or "fallaron pruebas"
        mensajes += [{"role": "assistant", "content": texto},
                     {"role": "user", "content": f"Falló:\n{str(err)[:1500]}\nCorrige y responde con el mismo formato."}]
    return None, 2, err


def estado():
    n = sum(1 for _ in open(DATASET, encoding="utf-8")) if DATASET.exists() else 0
    print(f"Ejercicios de código VERIFICADOS (pasaron en Docker): {n}")
    print(f"Pedidos ya intentados: {len(_cargar(VISTOS, []))}")
    print(f"Archivo: {DATASET}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--horas", type=float, default=6)
    ap.add_argument("--estado", action="store_true")
    ap.add_argument("--temas", choices=["general", "ciencia", "web", "todos"], default="general")
    a = ap.parse_args()
    D.mkdir(parents=True, exist_ok=True)
    if a.estado:
        return estado()
    if not T._imagen_existe(T.imagen_sandbox()):
        sys.exit("❌ No existe la imagen del sandbox; corre primero el taller una vez.")
    fin = time.time() + a.horas * 3600
    vistos = set(_cargar(VISTOS, []))
    ok = falla = 0
    print(f"[{datetime.now():%H:%M}] COSECHA DE CÓDIGO · proponente {PROPONENTE} · maestro {MAESTRO} · {a.horas} h", flush=True)
    while time.time() < fin:
        tema = random.choice({"general": TEMAS, "ciencia": TEMAS_CIENCIA, "web": TEMAS_WEB}.get(a.temas, TEMAS + TEMAS_CIENCIA + TEMAS_WEB + TEMAS_MUNDO))
        try:
            pedidos = proponer(tema)
        except Exception as e:
            print(f"⚠ proponente: {e}", flush=True); time.sleep(20); continue
        for pedido in pedidos:
            if time.time() > fin:
                break
            h = hashlib.sha1(pedido.lower().encode()).hexdigest()[:16]
            if h in vistos:
                continue
            vistos.add(h)
            try:
                prop, intentos, err = resolver(pedido)
            except Exception as e:
                print(f"⚠ maestro: {e}", flush=True); time.sleep(10); continue
            if prop:
                ok += 1
                with open(DATASET, "a", encoding="utf-8") as f:
                    f.write(json.dumps({"instruction": f"Escribe en Python: {pedido}. Incluye pruebas pytest.",
                                        "output": f"### MODULO\n```python\n{prop['modulo']}```\n### PRUEBAS\n```python\n{prop['pruebas']}```",
                                        "origen": f"codigo:{MAESTRO}", "tema": tema, "intentos": intentos,
                                        "fecha": datetime.now().isoformat(timespec="seconds")}, ensure_ascii=False) + "\n")
            else:
                falla += 1
            Path(VISTOS).write_text(json.dumps(sorted(vistos)), encoding="utf-8")
            print(f"[{datetime.now():%H:%M}] {'✅' if prop else '❌'} {pedido[:90]}  (verificados {ok} · fallidos {falla})", flush=True)
            if not prop and err:
                print("      motivo: " + " ".join(str(err).split())[:220], flush=True)
    print(f"═══ FIN · verificados {ok} · fallidos {falla} ═══", flush=True)
    estado()


if __name__ == "__main__":
    main()
