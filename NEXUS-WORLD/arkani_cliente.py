#!/usr/bin/env python3
"""
arkani_cliente.py — usar a Arkani alpha como CEREBRO de tu módulo
=================================================================
Habla con la "puerta del cerebro" de Arkani Web (POST /api/modulo/chat). Arkani contesta con
sus herramientas (memoria, web, imágenes, cálculos…). Tu llave está en .llave (NO la subas a git
ni la compartas).

  from arkani_cliente import preguntar
  print(preguntar("dame 3 ideas de nombre para un juego de naves"))

Terminal:  python3 arkani_cliente.py "hola Arkani"
Desde otra PC (Tailscale):  ARKANI_URL=http://100.90.11.69:8081 python3 arkani_cliente.py "hola"
"""
import json
import os
import sys
import urllib.error
import urllib.request

AQUI = os.path.dirname(os.path.abspath(__file__))
URL = os.environ.get("ARKANI_URL", "http://127.0.0.1:8081").rstrip("/")


def _config():
    with open(os.path.join(AQUI, ".arkani_modulo.json"), encoding="utf-8") as f:
        c = json.load(f)
    with open(os.path.join(AQUI, ".llave"), encoding="utf-8") as f:
        c["llave"] = f.read().strip()
    return c


def preguntar(mensaje: str, usuario: str = "", timeout: int = 600) -> str:
    """Manda un mensaje al cerebro de Arkani y devuelve su respuesta en texto."""
    c = _config()
    cuerpo = json.dumps({"modulo": c["modulo"], "mensaje": mensaje,
                         "usuario": usuario or os.environ.get("USER", "")}).encode()
    req = urllib.request.Request(URL + "/api/modulo/chat", cuerpo,
                                 {"Content-Type": "application/json", "X-Arkani-Key": c["llave"]})
    try:
        r = json.loads(urllib.request.urlopen(req, timeout=timeout).read())
    except urllib.error.HTTPError as e:
        r = json.loads(e.read() or b"{}")
        raise RuntimeError(f"Arkani respondió {e.code}: {r.get('error', r)}") from None
    return r.get("respuesta", "")


if __name__ == "__main__":
    print(preguntar(" ".join(sys.argv[1:]) or "Hola Arkani, preséntate en una línea."))
