"""
NEXUS-HOME v1 (Fase 10, base) · Arkani controla tu casa a través de HOME ASSISTANT
==================================================================================
Requisitos: Home Assistant funcionando en tu red + un "token de acceso de larga duración"
(Perfil → Seguridad) en hogar.json. Los aparatos deben ser inteligentes o estar en enchufes inteligentes.
Entiende: "prende la televisión", "apaga la luz de la sala", "enciende la lavadora a las 18:30",
          "qué está encendido".
"""
import re
import json
import threading
import unicodedata
from pathlib import Path
from datetime import datetime, timedelta

import requests

CFG_F = Path(__file__).resolve().parent / "hogar.json"


def _cfg():
    return json.loads(CFG_F.read_text(encoding="utf-8"))


def _norm(t):
    return "".join(c for c in unicodedata.normalize("NFD", t.lower()) if unicodedata.category(c) != "Mn")


def _ha(metodo, ruta, datos=None):
    c = _cfg()
    r = requests.request(metodo, c["url"].rstrip("/") + ruta, json=datos, timeout=20,
                         headers={"Authorization": f"Bearer {c['token']}", "Content-Type": "application/json"})
    r.raise_for_status()
    return r.json()


def dispositivos():
    controlables = ("light", "switch", "media_player", "climate", "fan", "cover")
    return [e for e in _ha("GET", "/api/states") if e["entity_id"].split(".")[0] in controlables]


def buscar(texto, lista):
    t = _norm(texto)
    mejor, puntos = None, 0
    for e in lista:
        nombre = _norm(e["attributes"].get("friendly_name", e["entity_id"]))
        p = sum(1 for w in re.findall(r"\w{3,}", nombre) if w in t)
        if p > puntos:
            mejor, puntos = e, p
    return mejor


def interpretar(texto):
    t = _norm(texto)
    if re.search(r"\b(apaga|apagar|cierra|baja)\b", t):
        accion = "turn_off"
    elif re.search(r"\b(prende|enciende|abre|sube|activa)\b", t):
        accion = "turn_on"
    else:
        accion = "estado"
    m = re.search(r"a las (\d{1,2})(?::(\d{2}))?", t)
    hora = (int(m.group(1)), int(m.group(2) or 0)) if m else None
    return accion, hora


def _ejecutar(entidad, accion):
    dominio = entidad.split(".")[0]
    _ha("POST", f"/api/services/{dominio}/{accion}", {"entity_id": entidad})


def ejecutar_orden(texto):
    try:
        lista = dispositivos()
    except Exception as e:
        return f"🏠 No pude conectar con Home Assistant: {e}"
    accion, hora = interpretar(texto)
    if accion == "estado":
        encendidos = [e["attributes"].get("friendly_name", e["entity_id"]) for e in lista if e["state"] in ("on", "playing", "heat", "cool")]
        return "🏠 Encendido ahora: " + (", ".join(encendidos) if encendidos else "nada")
    e = buscar(texto, lista)
    if not e:
        return "🏠 No encontré ese aparato. Disponibles: " + ", ".join(x["attributes"].get("friendly_name", x["entity_id"]) for x in lista[:15])
    nombre = e["attributes"].get("friendly_name", e["entity_id"])
    verbo = "Encender" if accion == "turn_on" else "Apagar"
    if hora:
        ahora = datetime.now()
        cuando = ahora.replace(hour=hora[0], minute=hora[1], second=0, microsecond=0)
        if cuando <= ahora:
            cuando += timedelta(days=1)
        threading.Timer((cuando - ahora).total_seconds(), _ejecutar, args=(e["entity_id"], accion)).start()
        return f"🏠 Programado: {verbo} «{nombre}» a las {cuando:%H:%M}."
    _ejecutar(e["entity_id"], accion)
    return f"🏠 Listo: {verbo.lower()} «{nombre}»."
