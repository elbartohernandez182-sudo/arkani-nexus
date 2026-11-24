#!/usr/bin/env python3
"""
nexus_m2m.py — PUERTA M2M DEL ALPHA, puerto 8110 (v1 + v3 firmado)
====================================================================
  v3 (nuevo, firmado):  POST /m2m3   cuerpo = paquete M2M v3 (m2m_v3.py)
      Beta → Alpha:  tipo "llamada", herramienta "consultar_alpha", args {"q": pregunta, "id": "…", "ctx": [...], "n": 3}
      Alpha → Beta:  tipo "respuesta" {"llamada": id, "ok": true, "texto": "…", "fuente": "motor · segundos"}
                     o tipo "error" {"codigo": "…", "texto": "…"}
      Firma Ed25519 en los dos sentidos, anti-repetición, destino, esquema, nada de datos de pacientes.
  v1 (se conserva mientras los Betas se cambian):  POST /m2m con X-Nodo + X-Llave (modulos.json) y Fractal4.
  GET /m2m/salud → {"ok", "diccionario", "motor", "v3", "alpha_pub"}

Los Betas preguntan como MÓDULO restringido: sin herramientas ni fuentes médicas (regla de arkani_salida).
Una pregunta a la vez (la GPU es una): las demás esperan su turno.
"""
import json
import os
import re
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

NEXUS = Path(os.environ.get("ARKANI_NEXUS", "/opt/arkani/NEXUS"))
LANG = NEXUS / "NEXUS-LANG"
sys.path.insert(0, str(LANG))
sys.path.insert(0, str(LANG / "m2m_v3"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from fractal4 import Fractal4, Fractal4Error   # noqa: E402

DICC = os.environ.get("M2M_DICCIONARIO", str(NEXUS / "memoria_fractal" / "m2m" / "arkani_v2.dict"))
PUERTO = int(os.environ.get("M2M_PUERTO", "8110"))
MAX_BYTES = 64 * 1024
F4 = Fractal4([DICC])
HUELLA = Fractal4.info(F4.comprimir("x"))["diccionario"]
TURNO = threading.Lock()

try:                                   # v3: si falta la llave del Alpha, la puerta sigue en v1 y lo avisa
    import m2m_v3 as V3
    PUERTA3 = V3.Puerta("alpha", Path(DICC).parent, dict_path=DICC)
    PUERTA3.llavero.privada("alpha")
    ALPHA_PUB = PUERTA3.llavero.lista().get("alpha", {}).get("pub", "")
    V3_ERROR = ""
except Exception as e:                 # noqa: BLE001
    PUERTA3, ALPHA_PUB, V3_ERROR = None, "", f"{type(e).__name__}: {e}"


def llaves():
    try:
        d = json.loads((LANG / "modulos.json").read_text(encoding="utf-8"))
        return {k: v.get("api_key") for k, v in d.items() if k.startswith("beta_") and v.get("api_key")}
    except Exception:
        return {}


def motor():
    try:
        return json.loads((NEXUS / "modelos" / "campeon.json").read_text())["campeon"]
    except Exception:
        return "arkani"


def separar(texto):
    """La respuesta del cerebro trae al final '🔧 _Usé: …_' y '📚 Fuentes: …': se pasan a campos aparte."""
    herr, fuentes = [], []
    m = re.search(r"\n*📚 Fuentes: (.+)$", texto, re.S)
    if m:
        fuentes = [x.strip() for x in m.group(1).split(" · ") if x.strip()]
        texto = texto[:m.start()]
    m = re.search(r"\n*🔧 _Usé: (.+?)_\s*$", texto, re.S)
    if m:
        herr = [x.strip() for x in m.group(1).split(",")]
        texto = texto[:m.start()]
    return texto.strip(), fuentes, herr


def resolver(nodo, p, ctx):
    """El Beta pregunta como módulo restringido: arkani_salida le quita herramientas y fuentes médicas."""
    from arkani_cerebro import responder
    p = str(p or "").strip()[:4000]
    ctx = [str(c)[:1500] for c in (ctx or [])][:5]
    pregunta = (f"[Mensaje desde el modulo {nodo}] [M2M: responde breve y denso, con fuente si la hay] {p}"
                + ("\n\n[Contexto que manda el Beta]\n" + "\n".join(ctx) if ctx else ""))
    t = time.time()
    with TURNO:
        texto = responder(pregunta, engine=None)
    r, f, h = separar(texto)
    return {"v": 1, "r": r, "f": f, "h": h, "m": motor(), "t": round(time.time() - t, 1)}


class M2M(BaseHTTPRequestHandler):
    def _enviar(self, codigo, cuerpo, tipo="application/octet-stream"):
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)

    def _error(self, codigo, texto):
        self._enviar(codigo, json.dumps({"error": texto}, ensure_ascii=False).encode(), "application/json")

    def _leer(self, extra=0):
        n = int(self.headers.get("Content-Length") or 0)
        if not 0 < n <= MAX_BYTES + extra:
            return None
        return self.rfile.read(n)

    def do_GET(self):
        if self.path == "/m2m/salud":
            return self._enviar(200, json.dumps({"ok": True, "diccionario": HUELLA, "motor": motor(),
                                                 "v3": PUERTA3 is not None, "alpha_pub": ALPHA_PUB}).encode(),
                                "application/json")
        self._error(404, "no existe")

    def do_POST(self):
        if self.path == "/m2m3":
            return self._v3()
        if self.path != "/m2m":
            return self._error(404, "no existe")
        nodo, llave = self.headers.get("X-Nodo", ""), self.headers.get("X-Llave", "")
        if not nodo or llaves().get(nodo) != llave:
            return self._error(403, "nodo o llave inválidos")
        datos = self._leer()
        if datos is None:
            return self._error(413, "paquete vacío o demasiado grande")
        try:
            msg = F4.descomprimir(datos)
            if not isinstance(msg, dict) or not msg.get("p"):
                raise Fractal4Error("falta el campo p (pregunta)")
        except Fractal4Error as e:
            return self._error(400, str(e))
        try:
            res = resolver(nodo, msg.get("p"), msg.get("ctx"))
        except Exception as e:
            res = {"v": 1, "r": "", "error": f"El Alpha no pudo responder: {type(e).__name__}: {e}"}
        paquete = F4.comprimir(res)
        print(f"[M2M v1] {nodo}: {str(msg.get('p'))[:60]!r} → {len(paquete)} B en {res.get('t', '?')} s", flush=True)
        self._enviar(200, paquete)

    def _v3(self):
        if PUERTA3 is None:
            return self._error(503, f"M2M v3 apagado en el Alpha ({V3_ERROR}). Crea la llave: m2m_v3.py --llave alpha")
        datos = self._leer(extra=V3.CAB.size)
        if datos is None:
            return self._error(413, "paquete vacío o demasiado grande")
        try:
            m = PUERTA3.abrir(datos)             # firma, repetición, destino, tiempo, esquema, bomba…
        except V3.ErrorM2M as e:
            print(f"[M2M v3] rechazado: {e}", flush=True)
            return self._error(403 if e.codigo in ("firma", "revocada", "nodo", "rol") else 400, str(e))
        nodo, c = m["origen"], m["cuerpo"]
        if m["tipo"] != "llamada" or c.get("herramienta") != "consultar_alpha":
            return self._error(400, "por ahora el Alpha solo atiende llamadas a consultar_alpha")
        a = c.get("args") or {}
        q, ident = str(a.get("q", "")).strip(), str(a.get("id", ""))[:80] or "sin_id"
        if not q:
            return self._error(400, "falta args.q (la pregunta)")
        ctx = a.get("ctx") if isinstance(a.get("ctx"), list) else ([a["ctx"]] if isinstance(a.get("ctx"), str) else [])
        try:
            res = resolver(nodo, q, ctx)
            texto = res["r"] + ("\nFuentes: " + " · ".join(res["f"]) if res["f"] else "")
            cuerpo = {"llamada": ident, "ok": bool(res["r"]), "texto": texto[:19000],
                      "fuente": f"{res['m']} · {res['t']} s"[:80]}
            paquete = PUERTA3.empaquetar("respuesta", nodo, cuerpo)
        except V3.ErrorM2M as e:                 # p. ej. datos de paciente o llaves en la respuesta: no salen
            paquete = PUERTA3.empaquetar("error", nodo, {"codigo": e.codigo, "texto": e.texto[:480]})
        except Exception as e:                   # noqa: BLE001
            paquete = PUERTA3.empaquetar("error", nodo, {"codigo": "alpha", "texto": f"El Alpha no pudo responder: {type(e).__name__}"})
        print(f"[M2M v3] {nodo}: {q[:60]!r} → {len(paquete)} B firmado", flush=True)
        self._enviar(200, paquete)

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    print(f"🛰  NEXUS-M2M en :{PUERTO} · diccionario {HUELLA} · motor {motor()} · nodos v1 {sorted(llaves())}")
    print(f"   v3 firmado: {'ACTIVO · alpha ' + ALPHA_PUB[:16] + '…' if PUERTA3 else 'APAGADO (' + V3_ERROR + ')'}"
          + (f" · nodos v3 {sorted(n for n in PUERTA3.llavero.lista() if n != 'alpha')}" if PUERTA3 else ""), flush=True)
    ThreadingHTTPServer(("0.0.0.0", PUERTO), M2M).serve_forever()
