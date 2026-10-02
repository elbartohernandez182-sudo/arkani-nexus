#!/usr/bin/env python3
"""
arkani_rad.py — Arkani como asistente radiologico de NEXUS-RAD (v6)
===================================================================
Protocolo Wardenclyffe — ARKANI NEXUS

Que hace:
  El radiologo escribe o dicta SUS hallazgos (aunque sean notas cortas) en
  NEXUS-RAD y pulsa "Redactar con Arkani". Arkani devuelve un BORRADOR con
  tecnica, hallazgos y conclusion en redaccion formal.

Reglas de seguridad clinica (en el prompt Y verificadas en codigo):
  - No agrega hallazgos, medidas ni diagnosticos que el medico no escribio.
  - Si calcula algo (ej. volumen con 3 diametros) usa una HABILIDAD aprobada
    y probada, nunca aritmetica "de memoria".
  - Toda cifra del borrador que no estaba en las notas del medico ni salio
    de una habilidad se señala en una NOTA para revision.
  - La conclusion propuesta va marcada; el reporte y la firma son del medico.
  - Arkani no guarda ni libera nada: solo devuelve texto al formulario.

Prueba en terminal:
  python3 arkani_rad.py
"""

import os
import re
import sys
import json
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
import arkani_habilidades as H

OLLAMA = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
MODELO = os.environ.get("ARKANI_MODELO", "arkani:latest")

SISTEMA_REPORTE = """Eres el asistente de redaccion radiologica de ARKANI. Conviertes las notas
de hallazgos DEL MEDICO RADIOLOGO en un reporte radiologico formal, en espanol de Mexico,
con terminologia radiologica correcta (ACR / RSNA / Fleischner cuando aplique).

REGLAS OBLIGATORIAS:
1. NO agregues hallazgos, medidas, localizaciones ni diagnosticos que el medico no escribio.
   Solo redacta, ordena y usa terminologia correcta.
2. Si una lesion tiene tres diametros y existe una herramienta de volumen, USALA y agrega
   el volumen calculado. Nunca calcules de memoria.
3. TECNICA: si el medico la escribio, puliela. Si no, escribe exactamente:
   "[Completar tecnica: modalidad, fase/contraste, grosor de corte, reconstrucciones]".
4. CONCLUSION: si el medico escribio conclusion, puliela. Si no, propon una impresion
   diagnostica basada SOLO en sus hallazgos y empiezala con "[Propuesta de Arkani - verificar]".
5. No inventes datos del paciente, fechas ni comparaciones con estudios previos.

FORMATO DE SALIDA (exactamente tres secciones, sin nada mas):
TECNICA:
...
HALLAZGOS:
...
CONCLUSION:
...
"""


def _numeros(texto: str) -> list:
    """[(texto_original, valor_float)] de cada numero en el texto."""
    salida = []
    for n in re.findall(r"\d+(?:[.,]\d+)?", texto or ""):
        try:
            salida.append((n, float(n.replace(",", "."))))
        except ValueError:
            pass
    return salida


def _cifras_nuevas(borrador: str, permitido: str) -> list:
    """Cifras del borrador que no coinciden (±1% o ±0.05) con ninguna de las
    notas del medico ni de los resultados de habilidades."""
    base = [v for _, v in _numeros(permitido)]
    nuevas = []
    for txt, x in _numeros(borrador):
        if x.is_integer() and 0 <= x <= 9:
            continue            # digitos sueltos: "segmento 7", "cm3", "T2"
        if any(abs(x - p) <= max(0.05, 0.01 * abs(p)) for p in base):
            continue
        if txt not in nuevas:
            nuevas.append(txt)
    return nuevas


def _secciones(texto: str) -> dict:
    texto = re.sub(r"<think>.*?</think>", "", texto or "", flags=re.S)
    texto = texto.replace("**", "")
    partes = {}
    # Solo encabezados al inicio de linea (evita cortar en "[Completar tecnica: ...]")
    patron = r"(?m)^[ \t#>*-]*(TECNICA|TÉCNICA|HALLAZGOS|CONCLUSION|CONCLUSIÓN)[ \t]*:[ \t]*"
    trozos = re.split(patron, texto, flags=re.I)
    for i in range(1, len(trozos) - 1, 2):
        clave = trozos[i].upper().replace("É", "E").replace("Ó", "O")
        partes[clave.lower()] = trozos[i + 1].strip()
    return partes


def _chat(mensajes, herramientas):
    payload = {"model": MODELO, "messages": mensajes, "tools": herramientas, "stream": False,
               "think": False, "keep_alive": -1,
               "options": {"temperature": 0.3, "num_ctx": 8192, "num_predict": 2000}}
    r = requests.post(f"{OLLAMA}/api/chat", json=payload, timeout=300)
    if r.status_code == 400 and "think" in r.text.lower():
        payload.pop("think")
        r = requests.post(f"{OLLAMA}/api/chat", json=payload, timeout=300)
    r.raise_for_status()
    return r.json().get("message", {})


def redactar_reporte(datos: dict) -> dict:
    """datos: modalidad, descripcion_estudio, tecnica, hallazgos, conclusion (del medico)."""
    notas = {k: str(datos.get(k, "") or "").strip() for k in
             ("modalidad", "descripcion_estudio", "tecnica", "hallazgos", "conclusion")}
    if len(notas["hallazgos"]) < 10:
        return {"error": "Faltan los hallazgos del medico."}

    usuario = (f"ESTUDIO: {notas['modalidad']} — {notas['descripcion_estudio']}\n\n"
               f"TECNICA (del medico): {notas['tecnica'] or '(no escrita)'}\n\n"
               f"HALLAZGOS (notas del medico):\n{notas['hallazgos']}\n\n"
               f"CONCLUSION (del medico): {notas['conclusion'] or '(no escrita)'}")
    # Solo habilidades de calculo (nada de leer archivos ni consultar pacientes)
    herramientas = [r["esquema"] for r in H.cargar_habilidades().values()]
    mensajes = [{"role": "system", "content": SISTEMA_REPORTE},
                {"role": "user", "content": usuario}]
    usadas, resultados_herr = [], []
    texto = ""
    for _ in range(4):
        msg = _chat(mensajes, herramientas)
        llamadas = msg.get("tool_calls") or []
        if not llamadas:
            texto = msg.get("content", "")
            break
        mensajes.append({"role": "assistant", "content": msg.get("content", ""),
                         "tool_calls": llamadas})
        for ll in llamadas:
            f = ll.get("function", {})
            res = H.ejecutar(f.get("name", ""), f.get("arguments", {}) or {})
            usadas.append(f.get("name", ""))
            resultados_herr.append(res)
            mensajes.append({"role": "tool", "tool_name": f.get("name", ""), "content": res})

    sec = _secciones(texto)
    if not sec.get("hallazgos"):
        return {"error": "Arkani no devolvio el formato esperado; intenta de nuevo."}

    # Verificacion de cifras: toda cifra nueva debe venir de las notas o de una habilidad
    nuevos = _cifras_nuevas(" ".join(sec.values()),
                            " ".join(notas.values()) + " " + " ".join(resultados_herr))
    nota = ""
    if nuevos:
        nota = ("⚠ Revisa estas cifras: no estaban en tus notas ni salieron de una habilidad: "
                + ", ".join(nuevos[:10]))
    return {"tecnica": sec.get("tecnica", ""), "hallazgos": sec.get("hallazgos", ""),
            "conclusion": sec.get("conclusion", ""),
            "herramientas": list(dict.fromkeys(usadas)), "nota": nota}


if __name__ == "__main__":
    ejemplo = {
        "modalidad": "CT", "descripcion_estudio": "Craneo simple",
        "tecnica": "",
        "hallazgos": ("atrofia cortico subcortical leve. ventriculos laterales amplios "
                      "proporcionales a la atrofia. hipodensidad periventricular bilateral "
                      "compatible con leucoaraiosis. quiste aracnoideo temporal izq de "
                      "23 x 18 x 15 mm. sin hemorragia. linea media centrada."),
        "conclusion": "",
    }
    print(json.dumps(redactar_reporte(ejemplo), indent=2, ensure_ascii=False))
