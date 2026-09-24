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
        "leer_archivo, listar_archivos, consultar_nexus_rad, listar_habilidades, y tus "
        "habilidades aprobadas (calculos probados). Si la pregunta necesita un dato de "
        "un archivo, un calculo que tengas como habilidad o informacion de tu memoria, "
        "USA la herramienta antes de responder; nunca inventes el resultado. "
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


def _limpiar(texto: str) -> str:
    return re.sub(r"<think>.*?</think>", "", texto or "", flags=re.S).strip()


def responder(pregunta: str, engine=None) -> str:
    """Respuesta del cerebro con herramientas. Lanza excepcion si Ollama falla
    (el bridge usa entonces el engine clasico)."""
    herramientas = H.esquemas_para_modelo()
    reciente = ""
    if engine is not None:
        try:
            reciente = engine.mem.memoria_corto_plazo(n=3) or ""
        except Exception:
            reciente = ""
    contenido = pregunta
    if reciente:
        contenido += f"\n\n[Conversacion reciente]\n{reciente}"
    contenido += _contexto_memoria(pregunta)
    contenido += f"\n\n{GUIA}"

    mensajes = [{"role": "user", "content": contenido}]
    usadas = []
    respuesta = ""
    for _ in range(MAX_RONDAS):
        msg = _chat(mensajes, herramientas)
        llamadas = msg.get("tool_calls") or []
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
