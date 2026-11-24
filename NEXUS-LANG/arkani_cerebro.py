#!/usr/bin/env python3
"""
arkani_cerebro.py — El chat decide con herramientas (Fase 2)
============================================================
Protocolo Wardenclyffe — ARKANI NEXUS

Antes: listas de palabras clave decidian que hacer ("si dice 'archivo'...").
Ahora: qwen3 recibe la pregunta + la lista de herramientas y habilidades,
y el mismo decide cual usar. Ciclo:

  pregunta ─▶ qwen3 ─▶ ¿necesita una herramienta?
                 │ si ─▶ se ejecuta (memoria, archivo, habilidad...) ─▶ vuelve a qwen3
                 │ no ─▶ respuesta final (con nota de que herramientas uso)

Ademas, antes de preguntar, se consulta la memoria fractal: si hay algo
muy relevante, se le entrega como contexto (el Bibliotecario ya "fue al
estante" antes de contestar).

Uso:
  from arkani_cerebro import responder
  texto = responder("volumen de una lesion de 23 x 18 x 15 mm", engine=arkani)

Prueba en terminal:
  python3 arkani_cerebro.py "que volumen tiene una lesion de 23 x 18 x 15 mm?"
"""

import os
import re
import sys
import json
import datetime
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
import arkani_habilidades as H
import arkani_salida as S          # FASE0

OLLAMA       = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
MODELO       = os.environ.get("ARKANI_MODELO", "arkani:latest")
MAX_RONDAS   = 5
UMBRAL_MEMORIA = 0.55

GUIA = ("[Guia interna] Tienes herramientas: buscar_memoria (tu biblioteca digerida), "
        "leer_archivo, listar_archivos, consultar_nexus_rad, listar_habilidades, "
        "proyectos_del_almacen, estado_sistema, y tus "
        "habilidades aprobadas (calculos probados). Si la pregunta necesita un dato de "
        "un archivo, un calculo que tengas como habilidad o informacion de tu memoria, "
        "USA la herramienta antes de responder; nunca inventes el resultado. "
        "Si preguntan por tu modelo, motor o hardware usa estado_sistema y reporta SOLO lo que "
        "devuelve (sin agregar detalles como tipo de memoria o marcas que no aparezcan). "
        "Si el mensaje no tiene una pregunta clara, pide que lo aclare en una frase. "
        "Tu no escribes archivos directamente: si piden modificar un archivo, indica el comando "
        "'modifica: <archivo> — <que cambiar>' (genera una propuesta que el Constructor aprueba). "
        "Para preguntas de cultura general, ciencia, medicina, historia o personajes responde con tu propio conocimiento: no necesitas archivos ni herramientas; si no estas seguro de un nombre, fecha o dato especifico, usa buscar_web antes de responder; nunca inventes nombres ni premios. La frase no he leido ese archivo es SOLO para preguntas sobre archivos del sistema. "
        "Nunca digas que hiciste una accion (olvidar, borrar, guardar, aprender, enviar) si no la hizo una herramienta: para olvidar indica el comando olvida: tema. Si preguntan que has aprendido usa lo_aprendido. "
        "Responde en espanol.")


def _chat(mensajes, herramientas, opciones=None):
    try:                                                   # CONSCIENCIA_V1_1: constitución como mensaje de sistema
        import arkani_consciencia as _CONSC
        mensajes = _CONSC.con_sistema(mensajes)
    except Exception as _e:
        print(f"[CONSCIENCIA] sistema fallo: {_e}")
    payload = {"model": MODELO, "messages": mensajes, "tools": herramientas,
               "stream": False, "think": False, "keep_alive": -1,
               "options": {"temperature": 0.6, "num_ctx": 8192, "num_predict": 1500}}
    if opciones:                                  # FASE0: el reintento usa opciones más estrictas
        payload["options"].update(opciones)
    r = requests.post(f"{OLLAMA}/api/chat", json=payload, timeout=600)
    if r.status_code == 400 and "think" in r.text.lower():
        payload.pop("think")
        r = requests.post(f"{OLLAMA}/api/chat", json=payload, timeout=600)
    r.raise_for_status()
    return r.json().get("message", {})


def _contexto_memoria(pregunta: str) -> str:
    sin_prefijo = re.sub(r"^\[Mensaje desde el modulo [^\]]*\]\s*", "", pregunta)
    if len(re.findall(r"\w+", sin_prefijo)) < 4:     # "hola Arkani", "gracias"…: no hace falta la biblioteca
        return ""
    try:
        from digestion_fractal import buscar
        refs = [x for x in buscar(pregunta, n=6) if x["similitud"] >= UMBRAL_MEMORIA]
        refs = S.filtrar_memoria(refs, pregunta)[:3]      # FASE0: sin notación fractal; lo médico solo a RAD
    except Exception:
        return ""
    if not refs:
        return ""
    partes = [f"({Path(str(x['fuente'])).name}, similitud {x['similitud']}): {x['texto'][:500]}"
              for x in refs]
    return "\n\n[Memoria relevante encontrada]\n" + "\n\n".join(partes)


_PATRON_DATO = re.compile(r"qui[eé]n (es|fue|era|son|invent|cre[oó]|descubri)|m[aá]s famos|m[aá]s conocid|"
                          r"premio|cu[aá]ndo (naci|muri|se fund)|biograf|capital de|presidente de", re.I)


_PATRON_MEDICO = re.compile(r"[ií]ndice de|signo de|s[ií]ndrome|clasificaci[oó]n|escala de|criterios|bi-?rads|ti-?rads|"
                            r"hallazgos|diagn[oó]stico diferencial|para qu[eé] sirve|qu[eé] es (el|la|un|una)|"
                            r"radiol|tomograf|resonancia|ecograf|ultrasonido|rx |radiograf", re.I)


def _contexto_wikipedia(pregunta: str):
    """Para preguntas de personas y datos concretos, el Bibliotecario va a VARIAS
    fuentes ANTES de contestar. Devuelve (contexto, usado, fuentes)."""
    medico = S.es_pregunta_medica(pregunta)      # FASE0C: "que es un sprite" ya no va a Radiopaedia
    if not (medico or _PATRON_DATO.search(pregunta)):
        return "", False, []
    try:
        texto, fuentes = H.buscar_fuentes_medicas(pregunta) if medico else H.buscar_fuentes(pregunta)
    except Exception:
        return "", False, []
    if not texto:
        return "", False, []
    return ("\n\n[Fuentes consultadas (compara entre ellas; usa solo lo que digan; cita [n]; "
            "si no coinciden o no responden, dilo. En temas medicos NUNCA inventes formulas, valores de corte ni "
            "definiciones: si las fuentes no lo explican, di que no estas seguro)]\n" + texto[:3500]), True, fuentes


PREFS_PATH = Path(__file__).resolve().parent / "preferencias_usuario.json"
PERSONALIDADES = {
    "formal": "Usa un tono formal y profesional.",
    "cercano": "Usa un tono cercano y amable, como un colega de confianza.",
    "breve": "Responde de forma breve y directa, en pocas lineas.",
    "detallado": "Responde con detalle y explicaciones completas.",
}


def _personalidad() -> str:
    try:
        p = json.loads(PREFS_PATH.read_text(encoding="utf-8")).get("personalidad", "")
        return PERSONALIDADES.get(p, "")
    except Exception:
        return ""


_PATRON_APRENDIDO = re.compile(r"aprendiste|has aprendido|te ense[nñ]|qu[eé] sabes de nuevo|lo aprendido", re.I)


def _norm(t: str) -> str:
    return re.sub(r"[^a-z0-9ñ]", "", t.lower())


def _reciente(engine, pregunta: str = "") -> str:
    """Ultimas 3 conversaciones DESPUES del ultimo 'nueva conversacion'."""
    try:
        convs = engine.mem.memoria.get("conversaciones", [])
        corte = int(engine.mem.memoria.get("corte_contexto", 0))
        ult = [c for c in convs[corte:] if _norm(c.get("pregunta", "")) != _norm(pregunta)][-3:]
        return "\n".join(f"Tu: {c.get('pregunta', '')[:300]}\nArkani: {c.get('respuesta', '').split(chr(10) * 2 + chr(128295))[0][:400]}"
                         for c in ult)
    except Exception:
        return ""

def _limpiar(texto: str) -> str:
    return re.sub(r"<think>.*?</think>", "", texto or "", flags=re.S).strip()


def _firma(ll) -> str:
    f = ll.get("function", {})
    a = f.get("arguments") or {}
    if isinstance(a, str):
        try:
            a = json.loads(a)
        except ValueError:
            pass
    return f.get("name", "") + json.dumps(a, sort_keys=True, ensure_ascii=False)


CIERRE = ("[Ya tienes los resultados de las herramientas arriba. Ahora responde al usuario en espanol, "
          "con tus palabras y diciendo de donde salio el dato. NO escribas JSON y NO llames herramientas. "
          "Si los resultados no responden la pregunta, dilo con honestidad.]")


def _respuesta_final(mensajes, resultados, validos) -> str:
    """Despues de usar herramientas: pide la respuesta en texto. Si el modelo insiste en
    escribir JSON, se entrega el resultado de la herramienta tal cual (nunca el JSON crudo)."""
    try:
        r = _limpiar(_chat(mensajes + [{"role": "user", "content": CIERRE}], []).get("content", ""))
    except Exception as e:
        print(f"[CEREBRO] respuesta final fallo: {e}")
        r = ""
    if r and not _llamadas_en_texto(r, validos):
        return r
    if resultados:
        return "Esto obtuve:\n\n" + "\n\n".join(f"**{n}**\n{res[:1500]}" for n, res in resultados[-2:])
    return ""


NOTA_LLANO = ("[Responde en espanol llano, en parrafos normales. NO uses notacion con :: ni llaves, NO pongas "
              "encabezados SPAWN, LINK o FOLD, NO escribas JSON y NO llames herramientas. Si no sabes la respuesta, "
              "dilo en una frase.]")
NOTA_GENERAL = ("[Contesta con tu conocimiento general, en espanol llano y sin herramientas. Si es ciencia, cultura, "
                "definiciones o programacion, explica lo que sabes. Solo si depende de datos personales o de hoy "
                "que no tienes, dilo en una frase.]")
NOTA_RESULTADOS = ("[Arriba estan los resultados de las herramientas. Contesta la pregunta en espanol llano, en 2 a 5 "
                   "frases, usando esos resultados y citando la fuente. Sin encabezados, sin la palabra CONCLUSION, sin "
                   "JSON. Si los resultados no responden la pregunta, dilo en una frase.]")


def _pie(usadas: list) -> str:
    return f"\n\n🔧 _Usé: {', '.join(dict.fromkeys(usadas))}_" if usadas else ""


def _asegurar(respuesta: str, pregunta: str, usadas: list, resultados: list, modulo=None) -> str:
    """FASE0 + 0B + FASE0C · Ultima revision antes de entregar. En orden:
    1. pulir: fuera encabezados SPAWN/LINK/FOLD, la etiqueta **CONCLUSION:** y "Analizando el problema,"
    2. si quedo bien, se entrega
    3. llamada a herramienta escrita como texto: se ejecuta de verdad
    4. si hay resultados de herramientas con contenido: se vuelve a pedir la respuesta CON esos resultados
    5. si el modelo niega teniendo el resultado de una herramienta directa (agenda, estado…): se entrega el resultado
    6. pregunta de conocimiento general: una oportunidad sin herramientas
    7. dato personal o de hoy: se respeta la negativa honesta; si no habia ni eso, un reintento en llano
    Nunca se entrega fractal, JSON, bucle, una cascara vacia ni resultados de busqueda en crudo."""
    original = S.sin_pie(respuesta)
    cuerpo = S.pulir(original)
    motivo = S.revisar(cuerpo)
    if not motivo and S.quitar_operaciones(original) != original and len(cuerpo) < 60:
        motivo = "corta"                                 # solo traia el encabezado SPAWN y casi nada mas
    if not motivo and S.es_negativa(cuerpo):
        motivo = "negativa"
    entrega_actual = respuesta if cuerpo == original else cuerpo + _pie(usadas)
    if not motivo:
        return entrega_actual
    print(f"[CEREBRO] 🛑 salida rechazada ({motivo}): {cuerpo[:90]!r}")

    def pedir(contenido, opciones):
        try:
            return S.pulir(_limpiar(_chat([{"role": "user", "content": contenido}], [], opciones).get("content", "")))
        except Exception as e:
            print(f"[CEREBRO] reintento fallo: {e}")
            return ""

    def buena(t):
        return bool(t) and not S.revisar(t) and not S.es_negativa(t)

    if motivo == "json":
        try:
            conocidas = set(H.HERRAMIENTAS) | set(H.cargar_habilidades())
        except Exception:
            conocidas = set(H.HERRAMIENTAS)
        for nombre, args in S.llamadas_json(cuerpo, conocidas)[:2]:
            res = S.ejecutar_herramienta(H, nombre, args, modulo)
            usadas.append(nombre)
            resultados.append((nombre, res))
            print(f"[CEREBRO] 🔧 (del texto) {nombre} -> {res[:120]}")
    con_contenido = [(n, r) for n, r in resultados if not S.sin_resultado(r)]
    if con_contenido and motivo != "negativa":          # 4. pedir la respuesta con los resultados a la vista
        bloque = "\n\n".join(f"[Resultado de {n}]\n{r[:3000]}" for n, r in con_contenido[-2:])
        nuevo = pedir(f"{pregunta}\n\n{bloque}\n\n{NOTA_RESULTADOS}", {"temperature": 0.3, "num_predict": 900})
        if buena(nuevo):
            return nuevo + _pie(usadas)
    utiles = [(n, r) for n, r in con_contenido if S.resultado_util(n, r)]
    if utiles:                                           # 5. el resultado de la herramienta ES la respuesta
        return utiles[-1][1][:2500] + _pie(usadas)
    if motivo == "negativa":
        if not S.pregunta_personal(pregunta):            # 6. conocimiento general: una oportunidad sin herramientas
            nuevo = pedir(f"{pregunta}\n\n{NOTA_GENERAL}", {"temperature": 0.4, "num_predict": 900})
            if buena(nuevo):
                return nuevo + _pie(usadas)
        return entrega_actual                            # 7. la negativa honesta se respeta
    nuevo = pedir(f"{pregunta}\n\n{NOTA_LLANO}", {"temperature": 0.3, "repeat_penalty": 1.3, "num_predict": 900})
    if S.revisar(nuevo):
        corto = S.recortar_bucle(cuerpo) if motivo == "bucle" else ""
        nuevo = corto if (corto and not S.revisar(corto)) else             "No logré formular una respuesta clara. ¿Puedes reformular la pregunta?"
    return nuevo + _pie(usadas)


def responder(pregunta: str, engine=None, sesion=None) -> str:
    """Respuesta del cerebro con herramientas. Lanza excepcion si Ollama falla
    (el bridge usa entonces el engine clasico)."""
    from guardia_herramientas import sin_herramientas
    modulo = S.modulo_de(pregunta)                 # FASE0
    herramientas = [] if sin_herramientas(pregunta) else S.herramientas_para(modulo, H.esquemas_para_modelo())
    try:                                                   # CONSCIENCIA_V1_1: preguntas sobre sí mismo, sin herramientas
        import arkani_consciencia as _CONSC
        _sobre_mi = _CONSC.sobre_mi(pregunta)
    except Exception:
        _sobre_mi = False
    if _sobre_mi:
        herramientas = []
    if sesion:                                     # FASE0: historial de ESTA sesion, no el de todos
        if engine is not None:
            S.SESIONES.sincronizar_corte(engine)
        reciente = S.SESIONES.reciente(sesion, pregunta)
    else:
        reciente = _reciente(engine, pregunta) if engine is not None else ""
    contenido = pregunta
    de_la_charla = S.sobre_la_charla(pregunta)      # FASE0B: "¿que te dije…?" se contesta con la charla
    if reciente:
        contenido = ("[Conversacion anterior de esta misma sesion. Usala si la pregunta actual se refiere a ella; "
                     f"no la repitas]\n{reciente}\n\n[PREGUNTA ACTUAL: contesta esta]\n{pregunta}")
    if de_la_charla:
        herramientas = []
        if not reciente:
            contenido += "\n\n[No hay conversacion anterior en esta sesion.]"
    elif not _sobre_mi:                                    # CONSCIENCIA_V1_1
        contenido += _contexto_memoria(pregunta)
    ctx_wiki, uso_wiki, fuentes = ("", False, []) if _sobre_mi else _contexto_wikipedia(pregunta)   # CONSCIENCIA_V1_1
    contenido += ctx_wiki
    uso_aprendido = False
    if _PATRON_APRENDIDO.search(pregunta):
        try:
            contenido += "\n\n[Lo aprendido, dato actual de la herramienta lo_aprendido]\n" + H.lo_aprendido(7)
            uso_aprendido = True
        except Exception:
            pass
    if _sobre_mi:                                          # CONSCIENCIA_V1_1 (la constitución ya va como mensaje de sistema)
        contenido += "\n\n[Pregunta sobre ti: contesta con tu constitución y tu mapa, en tus palabras, sin herramientas.]"
    contenido += f"\n\n{GUIA} {_personalidad()}"

    mensajes = [{"role": "user", "content": contenido}]
    usadas = (["buscar_web"] if uso_wiki else []) + (["lo_aprendido"] if uso_aprendido else [])
    validos = {e["function"]["name"] for e in herramientas}
    hechas, resultados = set(), []
    respuesta = ""
    for _ in range(MAX_RONDAS):
        msg = _chat(mensajes, herramientas)
        nativas = msg.get("tool_calls") or []
        llamadas = nativas or (_llamadas_en_texto(msg.get("content", ""), validos) if validos else [])
        if not llamadas:
            respuesta = _limpiar(msg.get("content", ""))
            break
        # Fix 23 oct: si repite una llamada que ya hizo, ya no se ejecuta otra vez: toca responder
        nuevas = [ll for ll in llamadas if _firma(ll) not in hechas]
        if not nuevas:
            break
        # si la llamada vino escrita como texto, se guarda en forma nativa (sin el JSON en el contenido)
        mensajes.append({"role": "assistant", "content": msg.get("content", "") if nativas else "",
                         "tool_calls": nuevas})
        for ll in nuevas:
            hechas.add(_firma(ll))
            f = ll.get("function", {})
            nombre, args = f.get("name", ""), f.get("arguments", {}) or {}
            resultado = S.ejecutar_herramienta(H, nombre, args, modulo)      # FASE0
            usadas.append(nombre)
            resultados.append((nombre, resultado))
            print(f"[CEREBRO] 🔧 {nombre}({json.dumps(args, ensure_ascii=False)[:120]}) -> {resultado[:120]}")
            mensajes.append({"role": "tool", "tool_name": nombre, "content": resultado[:6000]})
    if not respuesta:
        respuesta = _respuesta_final(mensajes, resultados, validos)

    if not respuesta:
        respuesta = "No logre formular una respuesta. ¿Puedes reformular la pregunta?"
    if usadas:
        vistas = list(dict.fromkeys(usadas))
        respuesta += f"\n\n🔧 _Usé: {', '.join(vistas)}_"
    if ("no he le" in respuesta.lower() and "archivo" in respuesta.lower()
            and not re.search(r"archivo|c[oó]digo|\.py|script|config|carpeta", pregunta, re.I)):
        # La frase de archivos se uso fuera de lugar: segunda oportunidad sin ella
        try:
            msg = _chat([{"role": "user", "content": contenido + "\n\n[Esta pregunta NO es sobre archivos. "
                          "No menciones archivos. Responde directamente o usa la herramienta adecuada.]"}],
                        herramientas)
            if msg.get("tool_calls"):
                for ll in msg["tool_calls"]:
                    f = ll.get("function", {})
                    if f.get("name") in H.HERRAMIENTAS:
                        r = S.ejecutar_herramienta(H, f["name"], f.get("arguments") or {}, modulo) if hasattr(H, "ejecutar") else \
                            str(H.HERRAMIENTAS[f["name"]](**(f.get("arguments") or {})))
                        respuesta = _limpiar(_chat([{"role": "user", "content": contenido},
                                                    {"role": "user", "content": "[Resultado de la herramienta]\n" + str(r)[:6000]}], herramientas)
                                             .get("content", "")) or respuesta
                        usadas.append(f["name"])
            elif msg.get("content"):
                respuesta = _limpiar(msg["content"])
        except Exception:
            pass
    respuesta = _asegurar(respuesta, pregunta, usadas, resultados, modulo)      # FASE0
    if fuentes:
        respuesta += "\n📚 Fuentes: " + " · ".join(f"[{i}] {t} — {u}" for i, (t, u) in enumerate(fuentes, 1))

    # Bitacora de conversacion (NO se "aprende" automaticamente: Fase 4, con aduana)
    if engine is not None:
        try:
            engine.mem.memoria["conversaciones"].append({
                "fecha": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
                "pregunta": pregunta, "respuesta": respuesta})
            engine.mem.memoria["estadisticas"]["preguntas"] = \
                engine.mem.memoria["estadisticas"].get("preguntas", 0) + 1
            engine.mem.guardar()
        except Exception:
            pass
    if sesion:                                     # FASE0
        S.SESIONES.agregar(sesion, pregunta, respuesta)
    try:                                                   # CONSCIENCIA_V1: bitácora que no se borra
        import arkani_consciencia as _CONSC
        _CONSC.registrar(pregunta, respuesta, sesion)
    except Exception as _e:
        print(f"[CONSCIENCIA] bitacora fallo: {_e}")
    return respuesta




_COMILLAS = re.compile(r'("name"\s*:\s*)([A-Za-z_]\w*)(?=\s*[,}])')


def _llamadas_en_texto(texto: str, validos=None):
    """Si el modelo escribio {"name": ..., "arguments": {...}} como texto (con o sin <tool_call>,
    con o sin ```json, una o varias), lo convierte en llamada real. Solo herramientas que existen."""
    validos = validos or set(H.HERRAMIENTAS)
    t = _COMILLAS.sub(r'\1"\2"', _limpiar(texto))       # {"name": buscar_memoria} → {"name": "buscar_memoria"}
    if '"name"' not in t:
        return []
    dec, i, out = json.JSONDecoder(), 0, []
    while (i := t.find("{", i)) != -1:
        try:
            d, fin = dec.raw_decode(t, i)
        except ValueError:
            i += 1
            continue
        if isinstance(d, dict) and d.get("name") in validos:
            a = d.get("arguments", d.get("parameters")) or {}
            if isinstance(a, str):
                try:
                    a = json.loads(a)
                except ValueError:
                    a = {}
            out.append({"function": {"name": d["name"], "arguments": a}})
            i = fin
        else:
            i += 1
    return out


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print('Uso: python3 arkani_cerebro.py "tu pregunta"')
        sys.exit(1)
    print(responder(" ".join(sys.argv[1:])))
