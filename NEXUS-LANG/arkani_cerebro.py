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


def _chat(mensajes, herramientas):
    payload = {"model": MODELO, "messages": mensajes, "tools": herramientas,
               "stream": False, "think": False, "keep_alive": -1,
               "options": {"temperature": 0.6, "num_ctx": 8192, "num_predict": 1500}}
    r = requests.post(f"{OLLAMA}/api/chat", json=payload, timeout=600)
    if r.status_code == 400 and "think" in r.text.lower():
        payload.pop("think")
        r = requests.post(f"{OLLAMA}/api/chat", json=payload, timeout=600)
    r.raise_for_status()
    return r.json().get("message", {})


def _contexto_memoria(pregunta: str) -> str:
    try:
        from digestion_fractal import buscar
        refs = [x for x in buscar(pregunta, n=3) if x["similitud"] >= UMBRAL_MEMORIA]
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
    medico = bool(_PATRON_MEDICO.search(pregunta))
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


def responder(pregunta: str, engine=None) -> str:
    """Respuesta del cerebro con herramientas. Lanza excepcion si Ollama falla
    (el bridge usa entonces el engine clasico)."""
    herramientas = H.esquemas_para_modelo()
    reciente = _reciente(engine, pregunta) if engine is not None else ""
    contenido = pregunta
    if reciente:
        contenido += f"\n\n[Conversacion reciente: usala SOLO si la pregunta actual se refiere a ella]\n{reciente}"
    contenido += _contexto_memoria(pregunta)
    ctx_wiki, uso_wiki, fuentes = _contexto_wikipedia(pregunta)
    contenido += ctx_wiki
    uso_aprendido = False
    if _PATRON_APRENDIDO.search(pregunta):
        try:
            contenido += "\n\n[Lo aprendido, dato actual de la herramienta lo_aprendido]\n" + H.lo_aprendido(7)
            uso_aprendido = True
        except Exception:
            pass
    contenido += f"\n\n{GUIA} {_personalidad()}"

    mensajes = [{"role": "user", "content": contenido}]
    usadas = (["buscar_web"] if uso_wiki else []) + (["lo_aprendido"] if uso_aprendido else [])
    respuesta = ""
    for _ in range(MAX_RONDAS):
        msg = _chat(mensajes, herramientas)
        llamadas = msg.get("tool_calls") or _llamadas_en_texto(msg.get("content", ""))
        if not llamadas:
            respuesta = _limpiar(msg.get("content", ""))
            break
        mensajes.append({"role": "assistant", "content": msg.get("content", ""),
                         "tool_calls": llamadas})
        for ll in llamadas:
            f = ll.get("function", {})
            nombre, args = f.get("name", ""), f.get("arguments", {}) or {}
            resultado = H.ejecutar(nombre, args)
            usadas.append(nombre)
            print(f"[CEREBRO] 🔧 {nombre}({json.dumps(args, ensure_ascii=False)[:120]}) -> {resultado[:120]}")
            mensajes.append({"role": "tool", "tool_name": nombre, "content": resultado[:6000]})
    else:
        respuesta = _limpiar(_chat(mensajes, []).get("content", ""))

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
                        r = H.ejecutar(f["name"], f.get("arguments") or {}) if hasattr(H, "ejecutar") else \
                            str(H.HERRAMIENTAS[f["name"]](**(f.get("arguments") or {})))
                        respuesta = _limpiar(_chat([{"role": "user", "content": contenido},
                                                    {"role": "user", "content": "[Resultado de la herramienta]\n" + str(r)[:6000]}], herramientas)
                                             .get("content", "")) or respuesta
                        usadas.append(f["name"])
            elif msg.get("content"):
                respuesta = _limpiar(msg["content"])
        except Exception:
            pass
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
    return respuesta


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print('Uso: python3 arkani_cerebro.py "tu pregunta"')
        sys.exit(1)
    print(responder(" ".join(sys.argv[1:])))


def _llamadas_en_texto(texto: str):
    """Si el modelo escribió {"name": ..., "arguments": {...}} como texto, lo convierte en llamada real."""
    import json as _j, re as _r
    t = _r.sub(r"^```(?:json)?|```$", "", (texto or "").strip(), flags=_r.M).strip()
    t = _r.sub(r"^<tool_call>|</tool_call>$", "", t).strip()
    if not (t.startswith("{") and '"name"' in t):
        return []
    try:
        d = _j.loads(t)
    except Exception:
        return []
    if isinstance(d, dict) and d.get("name") in H.HERRAMIENTAS:
        return [{"function": {"name": d["name"], "arguments": d.get("arguments") or {}}}]
    return []
