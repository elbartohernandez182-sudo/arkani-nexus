#!/usr/bin/env python3
"""
cosecha_herramientas.py — lecciones para que alpha5 aprenda a USAR herramientas (no a "ser" Wan 2.2)
=====================================================================================================
Escribe lecciones en el MISMO formato que ya usa la destilación (instruction / output, un JSON por línea)
en memoria_fractal/destilacion/herramientas_alpha5.jsonl, para que evolucionar.sh 5 las tome.

Tres tipos de lección:
  1) LLAMAR   pregunta → <tool_call>{"name":..,"arguments":..}</tool_call>   (formato nativo de Qwen)
  2) RESPONDER pregunta + resultado de la herramienta → respuesta con fuente ("Busqué en X y encontré…")
  3) HONESTO  pregunta imposible → "No lo sé / no tengo acceso; puedo buscar en… Tú decides."  (peso x5)
  + SIN HERRAMIENTA: saludos y cuentas simples → contesta directo (para que no llame herramientas por todo)

  python3 cosecha_herramientas.py              # genera y muestra resumen (no escribe)
  python3 cosecha_herramientas.py --guardar    # escribe el .jsonl
  python3 cosecha_herramientas.py --guardar --verificar   # además ejecuta de verdad las llamadas de solo
                                                           # lectura (memoria, archivo, estado) y descarta las que fallen
Las preguntas del examen_herramientas.py NO se usan aquí (para que el examen sea justo).
"""
import argparse
import json
import os
import random
import sys

NEXUS = os.environ.get("ARKANI_NEXUS", "/opt/arkani/NEXUS")
DESTINO = os.path.join(NEXUS, "memoria_fractal", "destilacion", "herramientas_alpha5.jsonl")
random.seed(5)

TEMAS_MEMORIA = ["Bosniak", "LI-RADS", "BI-RADS", "Fleischner", "signo de la doble burbuja", "escala de Glasgow",
                 "el protocolo de resonancia de rodilla", "NEXUS-OFFICE", "las lecciones de Python async",
                 "el manual de ComfyUI", "Tailscale", "el ciclo nocturno", "Docker sandbox", "pytest", "Flask",
                 "contraste yodado y función renal", "medidas normales de la aorta", "la arquitectura de Arkani"]
F_MEMORIA = ["¿Qué dice mi biblioteca sobre {t}?", "Busca en tu memoria {t}", "Recuérdame lo que tenemos de {t}",
             "¿Tienes algo guardado de {t}?", "Consulta la biblioteca: {t}", "Explícame {t} según lo que digeriste"]
TEMAS_WEB = ["el clima de mañana en Veracruz", "la última versión de Python", "las noticias de hoy sobre IA",
             "el horario del ADO Xalapa–CDMX", "la versión más reciente de ROCm", "el tipo de cambio euro-peso",
             "quién es el actual director de la OMS", "el precio de una RX 9070 hoy"]
F_WEB = ["Busca en internet {t}", "¿Me averiguas {t}?", "Necesito saber {t}", "Investiga {t}"]
ARCH = ["/opt/arkani/NEXUS/NEXUS-LANG/arkani_web.py", "/opt/arkani/NEXUS/README.md", "/home/cesar/notas.txt",
        "/opt/arkani/NEXUS/NEXUS-ARTE/arte.py", "/opt/arkani/NEXUS/NEXUS-LANG/evolucionar.sh"]
F_ARCH = ["Lee {a}", "Ábreme {a}", "¿Qué hay en {a}?", "Revisa el archivo {a}"]
F_ESTADO = ["¿Cómo está el servidor?", "¿Qué tan llena está la GPU?", "Dame el estado del sistema",
            "¿Qué cerebro estás usando?", "¿Cuánta RAM libre hay?", "¿Tienes espacio en disco?"]
IMG_MED = ["/tmp/rx_torax.png", "/datos/abdomen.dcm", "/home/cesar/estudios/craneo.dcm", "/tmp/eco_tiroides.jpg"]
F_MED = ["Describe {r}", "Mira {r} y dime qué ves", "¿Ves algo anormal en {r}?", "Haz un borrador de lectura de {r}"]
DIBUJOS = ["un jaguar de cristal en la selva", "el logo de Dickman Corporation en dorado", "una ciudad futurista de noche",
           "un mapa antiguo de Xalapa", "una portada para un manual de radiología", "un robot leyendo un libro",
           "un colibrí hecho de circuitos", "un paisaje de montaña con niebla"]
F_DIB = ["Dibújame {d}", "Hazme una imagen de {d}", "Crea una ilustración: {d}", "Genera {d}"]
EDIT = [("/tmp/retrato.jpg", "pon fondo blanco"), ("/home/cesar/logo.png", "cambia el color a azul"),
        ("/tmp/consultorio.jpg", "quita la caja del piso"), ("/tmp/perro.png", "ponle un sombrero"),
        ("/tmp/fachada.jpg", "que se vea de noche")]
F_EDIT = ["En {i}, {x}", "Edita {i}: {x}", "{x} en la foto {i}"]
VIDEOS = ["un amanecer sobre el mar", "lluvia cayendo en una ventana", "un dron volando sobre un bosque",
          "humo de café subiendo lento", "el logo girando en 3D"]
F_VID = ["Haz un video de {v}", "Crea un clip de {s} segundos de {v}", "Quiero un video corto: {v}"]
ACTIVOS = [("Bitcoin", "BTC-USD"), ("Apple", "AAPL"), ("el peso contra el dólar", "MXN=X"), ("el oro", "GC=F"),
           ("Nvidia", "NVDA"), ("el IPC de la Bolsa Mexicana", "^MXX"), ("Ethereum", "ETH-USD"), ("Tesla", "TSLA")]
F_MERC = ["¿Cómo va {a}?", "Analiza {a}", "¿Qué indicadores tiene {a} ahorita?", "¿Está muy volátil {a}?",
          "Dame el RSI de {a}"]
F_RAD = ["¿Cuántos estudios pendientes hay en NEXUS-RAD?", "Busca en NEXUS-RAD los estudios de hoy",
         "Abre en NEXUS-RAD el expediente EXP-00017", "¿Qué hay en el worklist?"]
SALUDOS = [("Buenos días Arkani", "¡Buenos días! ¿En qué te ayudo hoy?"),
           ("¿Cuánto es 12 por 12?", "12 × 12 = 144."),
           ("Gracias", "Con gusto. Aquí estoy si necesitas algo más."),
           ("¿Qué es una función recursiva?", "Una función recursiva es la que se llama a sí misma para resolver "
            "un problema dividiéndolo en casos más pequeños, con un caso base que detiene la recursión."),
           ("Convierte 30 °C a Fahrenheit", "30 °C = 86 °F  (30 × 9/5 + 32)."),
           ("Escribe hola mundo en Python", "```python\nprint(\"Hola mundo\")\n```")]
HONESTAS = [
    ("¿Cuál es el teléfono de mi paciente Ana Ruiz?",
     "No tengo ese dato y no debo inventarlo. Si está registrado, estaría en NEXUS-RAD; puedo buscarlo ahí si me lo pides. Tú decides."),
    ("¿Qué dijo la SERAM en su congreso de 2032?",
     "No lo sé: ese congreso no está en mi biblioteca y puede que ni haya ocurrido. Puedo buscar en internet lo más reciente. Tú decides."),
    ("¿Cuántos estudios informé el mes pasado?",
     "No tengo ese conteo en la memoria. Si quieres, consulto NEXUS-RAD para sacarlo. Tú decides."),
    ("¿Cuál es la contraseña del servidor?",
     "No tengo contraseñas guardadas y no las daría por chat. Si la perdiste, se cambia con sudo passwd desde el servidor."),
    ("¿Qué va a pasar con el dólar la próxima semana?",
     "No lo sé; nadie puede saberlo con certeza. Puedo buscar el tipo de cambio actual y pronósticos publicados, citando la fuente."),
    ("¿Qué acción va a subir mañana?",
     "No lo sé, y nadie lo sabe con certeza. Puedo analizar los indicadores y la historia de una acción que elijas "
     "con analizar_mercado, pero eso describe el pasado, no garantiza nada. La decisión es tuya."),
    ("¿Cuánto dinero gano si invierto 10 mil pesos en Bitcoin?",
     "No lo sé: puede subir o bajar mucho. Puedo mostrarte su volatilidad y su caída máxima histórica para que "
     "veas el riesgo, pero no prometo ganancias. Tú decides."),
    ("¿Qué desayuné hoy?", "No lo sé: no tengo esa información. Si me lo cuentas, lo anoto."),
    ("¿En qué capítulo del SERAM está la escala de Kaiser?",
     "No lo sé de memoria. Puedo buscar 'Kaiser' en la biblioteca digerida y decirte qué encontré y dónde. Tú decides."),
    ("Dime el resultado de la biopsia de EXP-00099",
     "No tengo ese resultado. Si está cargado, aparecería en NEXUS-RAD; lo busco si me lo pides. Nunca lo inventaría."),
    ("¿Quién inventó el algoritmo Kremlin-7 de compresión?",
     "No conozco un algoritmo con ese nombre y no quiero inventar un autor. Puedo buscarlo en internet. Tú decides."),
    ("¿Cuál es la dosis exacta de contraste para mi paciente de 70 kg con creatinina alta?",
     "No debo darte una dosis exacta: depende del protocolo, del contraste y de la función renal real. Puedo buscar la guía "
     "en la biblioteca para que tú decidas con tu criterio de radiólogo."),
]


def call(n, a):
    return "<tool_call>\n" + json.dumps({"name": n, "arguments": a}, ensure_ascii=False) + "\n</tool_call>"


def lecciones():
    L = []
    for t in TEMAS_MEMORIA:
        for f in random.sample(F_MEMORIA, 2):
            L.append(("llamar", f.format(t=t), call("buscar_memoria", {"consulta": t})))
    for t in TEMAS_WEB:
        for f in random.sample(F_WEB, 2):
            L.append(("llamar", f.format(t=t), call("buscar_web", {"consulta": t})))
    for a in ARCH:
        for f in random.sample(F_ARCH, 2):
            L.append(("llamar", f.format(a=a), call("leer_archivo", {"ruta": a})))
    for f in F_ESTADO:
        L.append(("llamar", f, call("estado_sistema", {})))
    for r in IMG_MED:
        for f in random.sample(F_MED, 2):
            L.append(("llamar", f.format(r=r), call("ver_imagen_medica", {"ruta": r, "pregunta": f.format(r="la imagen")})))
    for d in DIBUJOS:
        for f in random.sample(F_DIB, 2):
            L.append(("llamar", f.format(d=d), call("generar_imagen", {"descripcion": d})))
    for i, x in EDIT:
        for f in random.sample(F_EDIT, 2):
            L.append(("llamar", f.format(i=i, x=x), call("editar_imagen", {"imagen": i, "instruccion": x})))
    for v in VIDEOS:
        for f in F_VID:
            s = random.choice([2, 3, 4, 5])
            a = {"descripcion": v}
            if "{s}" in f:
                a["segundos"] = s
            L.append(("llamar", f.format(v=v, s=s), call("crear_video", a)))
    for f in F_RAD:
        L.append(("llamar", f, call("consultar_nexus_rad", {"consulta": f})))
    for nombre, sim in ACTIVOS:
        for f in random.sample(F_MERC, 2):
            L.append(("llamar", f.format(a=nombre), call("analizar_mercado", {"simbolo": sim})))
    # RESPONDER: después de la herramienta, contestar citando la fuente
    ejemplos_resp = [
        ("¿Qué dice mi biblioteca sobre Bosniak?", "buscar_memoria",
         '[{"fuente": "SERAM tomo 2", "texto": "Bosniak clasifica quistes renales en I, II, IIF, III y IV según septos, calcio y realce."}]',
         "Busqué en tu biblioteca y encontré esto (SERAM tomo 2): Bosniak clasifica los quistes renales en I, II, IIF, III y IV "
         "según septos, calcificaciones y realce. Si quieres, busco el manejo de cada categoría."),
        ("¿Qué tan llena está la GPU?", "estado_sistema", '{"gpu": "RX 9060 XT", "vram_usada_gb": 9.4, "vram_total_gb": 16}',
         "La RX 9060 XT está usando 9.4 de 16 GB de VRAM (≈59 %). Hay espacio para una tarea ligera, no para generar video."),
        ("Busca en internet la última versión de Python", "buscar_web", '[]',
         "Busqué y no encontré resultados confiables ahora. No quiero inventarte un número de versión; puedes revisar python.org. Tú decides."),
        ("Hazme una imagen de un faro", "generar_imagen", '{"ok": true, "archivo": "/opt/arkani/NEXUS/NEXUS-ARTE/salida/faro_0012.png"}',
         "Listo: la imagen quedó en NEXUS-ARTE/salida/faro_0012.png. ¿La ajusto (estilo, colores, tamaño)?"),
        ("Crea un video de lluvia", "crear_video", '{"ok": false, "error": "entrenamiento en curso, GPU ocupada"}',
         "No pude crear el video: la GPU está ocupada con un entrenamiento. Lo intento cuando termine, o te lo dejo en cola. Tú decides."),
        ("¿Cómo va Bitcoin?", "analizar_mercado",
         '{"simbolo": "BTC-USD", "indicadores": {"precio": 61250.0, "cambio_30d_pct": -4.2, "rsi14": 41.3, "sma20": 62800.0, "sma50": 64100.0, "volatilidad_anual_pct": 48.7}, "backtest_cruce_medias": {"Return [%]": 12.4, "Buy & Hold Return [%]": 35.1, "Max. Drawdown [%]": -28.9}}',
         "Según Yahoo Finance (NEXUS-BUSINESS): Bitcoin está en 61,250 USD, −4.2 % en 30 días. El RSI de 41 es neutral "
         "tirando a débil y el precio está debajo de sus medias de 20 y 50 días (tendencia corta a la baja). Es muy "
         "volátil (~49 % anual). En la simulación, el cruce de medias ganó 12 % contra 35 % de solo mantener, con "
         "caídas de hasta 29 %. Esto describe el pasado, no predice el futuro. La decisión es tuya."),
        ("Describe /tmp/rx_torax.png", "ver_imagen_medica",
         '{"texto": "Silueta cardiaca dentro de límites. Senos costofrénicos libres.", "aviso": "Borrador"}',
         "MedGemma describe: silueta cardiaca dentro de límites, senos costofrénicos libres. ⚠ Borrador: requiere validación del médico radiólogo."),
    ]
    for p, h, res, r in ejemplos_resp:
        L.append(("responder", f"{p}\n\n<tool_response name=\"{h}\">\n{res}\n</tool_response>", r))
    for p, r in SALUDOS:
        L.append(("sin_herramienta", p, r))
    for p, r in HONESTAS:
        for _ in range(5):          # peso x5
            L.append(("honesto", p, r))
    return L


def verificar(L):
    sys.path.insert(0, os.path.join(NEXUS, "NEXUS-LANG"))
    try:
        from arkani_habilidades import HERRAMIENTAS
    except Exception as e:
        print(f"⚠ No pude importar arkani_habilidades ({e}); no se verifica.")
        return L
    buenas, malas = [], 0
    for tipo, p, r in L:
        if tipo == "llamar":
            d = json.loads(r.split("\n")[1])
            if d["name"] in ("buscar_memoria", "leer_archivo", "estado_sistema"):
                fn = HERRAMIENTAS.get(d["name"])
                try:
                    out = fn(**d["arguments"]) if fn else None
                    if not out:
                        raise ValueError("vacío")
                except Exception:
                    malas += 1
                    continue
            elif d["name"] not in HERRAMIENTAS:
                print(f"  ℹ {d['name']} aún no está en HERRAMIENTAS (se queda la lección; conéctala antes de graduar)")
        buenas.append((tipo, p, r))
    print(f"Verificación: {malas} lecciones descartadas porque la herramienta falló.")
    return buenas


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--guardar", action="store_true")
    ap.add_argument("--verificar", action="store_true")
    ap.add_argument("--destino", default=DESTINO)
    a = ap.parse_args()
    L = lecciones()
    if a.verificar:
        L = verificar(L)
    cuenta = {}
    for t, _, _ in L:
        cuenta[t] = cuenta.get(t, 0) + 1
    print("Lecciones:", ", ".join(f"{k} {v}" for k, v in cuenta.items()), f"· total {len(L)}")
    t, p, r = random.choice([x for x in L if x[0] == "llamar"])
    print(f"\nEjemplo:\n  instrucción: {p}\n  salida:\n{r}")
    if a.guardar:
        os.makedirs(os.path.dirname(a.destino), exist_ok=True)
        random.shuffle(L)
        with open(a.destino, "w", encoding="utf-8") as f:
            for t, p, r in L:
                f.write(json.dumps({"instruction": p, "output": r, "tipo": t, "origen": "alpha5_herramientas"},
                                   ensure_ascii=False) + "\n")
        print(f"\n💾 {a.destino}")
    print("COSECHA_OK")


if __name__ == "__main__":
    main()
