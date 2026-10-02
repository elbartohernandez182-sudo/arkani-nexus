#!/usr/bin/env python3
"""
almacen_fractal.py — Almacen Fractal v3 · "Arquitectura Sierpinski"
===================================================================
Protocolo Wardenclyffe — ARKANI NEXUS

Todo proyecto (codigo, builds de Unity, documentos, estudios) se guarda como
un ARBOL AUTOSIMILAR de huellas (arbol de Merkle), escrito en la misma
notacion fractal que usa la memoria de Arkani:

    ::version{proyecto=nexus-world,autor=dail,raiz=9f2c…}
          └── ::carpeta{}[::e{n="Assets",k=carpeta,h=…}, ::e{n="main.cs",k=archivo,h=…}]
                    └── ::archivo{tam=2400512}[::b{h=…,t=1048576}, ::b{h=…,t=1048576}, …]
                              └── bloques de bytes (comprimidos, guardados UNA sola vez)

Cada nivel tiene la misma forma que el de arriba (como la piramide de
Sierpinski) y cada nodo se identifica por la huella (blake2b) de su texto
canonico. Consecuencias:
  - Un bloque identico se guarda UNA vez en todo el servidor (todos los
    proyectos, todos los usuarios).
  - Publicar de nuevo tras cambiar un archivo solo guarda lo que cambio.
  - Comparar dos versiones salta de golpe las ramas iguales (misma huella).
  - Sincronizar M2M: solo viajan los objetos que la otra maquina no tiene.
  - Todo se verifica: si un byte cambia, cambia la huella.
  - La huella incluye el TIPO (nodo o bloque): un archivo cualquiera nunca
    puede hacerse pasar por un nodo del arbol.
  - Arkani puede LEER cualquier nodo (es texto fractal); las maquinas lo
    intercambian comprimido.

USO (terminal):
  python3 almacen_fractal.py publicar <carpeta> --proyecto nexus-world -m "avatar nuevo"
  python3 almacen_fractal.py proyectos
  python3 almacen_fractal.py versiones nexus-world
  python3 almacen_fractal.py ver <huella|proyecto>          # muestra el nodo en notacion fractal
  python3 almacen_fractal.py diferencias <v1> <v2>
  python3 almacen_fractal.py restaurar <version|proyecto> <carpeta_destino>
  python3 almacen_fractal.py exportar <version|proyecto> paquete.nxf3 [--base <version>]
  python3 almacen_fractal.py importar paquete.nxf3
  python3 almacen_fractal.py enviar <proyecto> --a http://100.90.11.69:8081 --llave XXXX
  python3 almacen_fractal.py traer  <proyecto> --de http://100.90.11.69:8081 --llave XXXX
  python3 almacen_fractal.py verificar
  python3 almacen_fractal.py estadisticas
"""

import os
import io
import re
import sys
import json
import zlib
import time
import getpass
import hashlib
import argparse
import tempfile
import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fractal_lang import validar, renderizar, Nodo, ErrorSintaxis

VERSION_FORMATO = "NXF3"
TAM_BLOQUE = 1024 * 1024             # 1 MiB
IGNORAR = {".git", "venv", ".venv", "__pycache__", "node_modules", ".pytest_cache",
           "Library", "Temp", "Obj", "Logs", "UserSettings", ".vs", ".idea"}
MAX_NODO = dict(max_profundidad=2, max_hijos=100000, max_props=16)


def _detectar_nexus() -> Path:
    if os.environ.get("ARKANI_DIR"):
        return Path(os.environ["ARKANI_DIR"]).expanduser()
    for c in (Path("/opt/arkani/NEXUS"), Path.home() / "NEXUS"):
        if c.exists():
            return c
    return Path.home() / "NEXUS"


NODO, BLOQUE = b"N", b"B"      # el tipo forma parte de la huella: un bloque de
                               # datos jamas se confunde con un nodo del arbol


def huella(datos: bytes, tipo: bytes = BLOQUE) -> str:
    return hashlib.blake2b(tipo + datos, digest_size=20).hexdigest()


# ─────────────────────────────────────────────────────────────────────────────
# ALMACEN DE OBJETOS
# ─────────────────────────────────────────────────────────────────────────────

class Almacen:
    def __init__(self, raiz: Path = None):
        self.raiz = Path(raiz) if raiz else _detectar_nexus() / "almacen_fractal"
        self.objetos = self.raiz / "objetos"
        self.refs = self.raiz / "proyectos"
        for d in (self.raiz, self.objetos, self.refs):
            d.mkdir(parents=True, exist_ok=True)
            try:
                os.chmod(d, 0o2775)          # grupo arkani: todos pueden publicar
            except PermissionError:
                pass
        self.llave_path = self.raiz / ".llave_sync"
        if not self.llave_path.exists():
            import secrets
            self.llave_path.write_text(secrets.token_hex(20))
            try:
                os.chmod(self.llave_path, 0o640)
            except PermissionError:
                pass

    # ── objetos crudos ───────────────────────────────────────────────────────
    def _ruta(self, h: str) -> Path:
        if not re.fullmatch(r"[0-9a-f]{40}", h or ""):
            raise ValueError(f"huella invalida: {h!r}")
        return self.objetos / h[:2] / h[2:]

    def tiene(self, h: str) -> bool:
        return self._ruta(h).exists()

    def guardar_bytes(self, datos: bytes, tipo: bytes = BLOQUE) -> tuple:
        """Guarda un objeto. Devuelve (huella, nuevo?).
        Archivo en disco: tipo(1) + compresion(1: z|r) + contenido."""
        h = huella(datos, tipo)
        ruta = self._ruta(h)
        if ruta.exists():
            return h, False
        comp = zlib.compress(datos, 6)
        cuerpo = tipo + (b"z" + comp if len(comp) < len(datos) else b"r" + datos)
        ruta.parent.mkdir(exist_ok=True)
        try:
            os.chmod(ruta.parent, 0o2775)
        except PermissionError:
            pass
        fd, tmp = tempfile.mkstemp(dir=ruta.parent, prefix=".tmp_")
        with os.fdopen(fd, "wb") as f:
            f.write(cuerpo)
        os.chmod(tmp, 0o664)
        os.replace(tmp, ruta)
        return h, True

    @staticmethod
    def _abrir(cuerpo: bytes) -> tuple:
        tipo, flag, carga = cuerpo[:1], cuerpo[1:2], cuerpo[2:]
        return tipo, (zlib.decompress(carga) if flag == b"z" else carga)

    def leer_objeto(self, h: str, verificar: bool = True) -> tuple:
        tipo, datos = self._abrir(self._ruta(h).read_bytes())
        if verificar and huella(datos, tipo) != h:
            raise IOError(f"objeto corrupto: {h}")
        return tipo, datos

    def leer_bytes(self, h: str, verificar: bool = True) -> bytes:
        return self.leer_objeto(h, verificar)[1]

    def tam_guardado(self, h: str) -> int:
        return self._ruta(h).stat().st_size

    # ── nodos fractales ──────────────────────────────────────────────────────
    def guardar_nodo(self, nodo: Nodo) -> tuple:
        return self.guardar_bytes(renderizar(nodo).encode("utf-8"), NODO)

    def leer_nodo(self, h: str) -> Nodo:
        return validar(self.leer_bytes(h).decode("utf-8"), **MAX_NODO)


    # ── referencias de proyecto ──────────────────────────────────────────────
    def _ref(self, proyecto: str) -> Path:
        if not re.fullmatch(r"[A-Za-z0-9_.\-]{1,64}", proyecto):
            raise ValueError("nombre de proyecto invalido (letras, numeros, _ . -)")
        return self.refs / f"{proyecto}.ref"

    def version_actual(self, proyecto: str):
        p = self._ref(proyecto)
        return p.read_text().strip() if p.exists() else None

    def fijar_version(self, proyecto: str, h: str):
        p = self._ref(proyecto)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(h)
        try:
            os.chmod(tmp, 0o664)
        except PermissionError:
            pass
        os.replace(tmp, p)

    def proyectos(self) -> list:
        return sorted(p.stem for p in self.refs.glob("*.ref"))

    def resolver(self, ref: str) -> str:
        """Acepta huella completa, prefijo de huella o nombre de proyecto."""
        if re.fullmatch(r"[A-Za-z0-9_.\-]{1,64}", ref) and self._ref(ref).exists():
            return self.version_actual(ref)
        if re.fullmatch(r"[0-9a-f]{40}", ref):
            return ref
        if re.fullmatch(r"[0-9a-f]{6,39}", ref):
            cand = [f"{d.name}{f.name}" for d in self.objetos.glob(ref[:2])
                    for f in d.iterdir() if f"{d.name}{f.name}".startswith(ref)]
            if len(cand) == 1:
                return cand[0]
            raise ValueError(f"prefijo ambiguo o inexistente: {ref}")
        raise ValueError(f"no encuentro '{ref}' (ni proyecto ni huella)")

    # ─────────────────────────────────────────────────────────────────────────
    # PUBLICAR (compilar a fractal)
    # ─────────────────────────────────────────────────────────────────────────
    def _publicar_archivo(self, ruta: Path, stats: dict) -> str:
        bloques = []
        with open(ruta, "rb") as f:
            while True:
                trozo = f.read(TAM_BLOQUE)
                if not trozo:
                    break
                h, nuevo = self.guardar_bytes(trozo)
                stats["bytes_logicos"] += len(trozo)
                if nuevo:
                    stats["bloques_nuevos"] += 1
                    stats["bytes_nuevos"] += len(trozo)
                else:
                    stats["bloques_repetidos"] += 1
                bloques.append(Nodo("b", props={"h": h, "t": len(trozo)}))
        nodo = Nodo("archivo", props={"tam": ruta.stat().st_size,
                                      "x": 1 if os.access(ruta, os.X_OK) else 0},
                    hijos=bloques)
        h, _ = self.guardar_nodo(nodo)
        stats["archivos"] += 1
        return h

    def _publicar_carpeta(self, carpeta: Path, stats: dict) -> str:
        entradas = []
        for p in sorted(carpeta.iterdir(), key=lambda x: x.name):
            if p.name in IGNORAR or p.is_symlink():
                continue
            if p.is_dir():
                entradas.append(Nodo("e", props={"n": p.name, "k": "carpeta",
                                                  "h": self._publicar_carpeta(p, stats)}))
            elif p.is_file():
                entradas.append(Nodo("e", props={"n": p.name, "k": "archivo",
                                                  "h": self._publicar_archivo(p, stats)}))
        h, _ = self.guardar_nodo(Nodo("carpeta", hijos=entradas))
        return h

    def publicar(self, carpeta: str, proyecto: str, mensaje: str = "", autor: str = None) -> dict:
        carpeta = Path(carpeta).expanduser().resolve()
        if not carpeta.is_dir():
            raise ValueError(f"no es una carpeta: {carpeta}")
        t0 = time.time()
        stats = {"archivos": 0, "bloques_nuevos": 0, "bloques_repetidos": 0,
                 "bytes_logicos": 0, "bytes_nuevos": 0}
        raiz = self._publicar_carpeta(carpeta, stats)
        previa = self.version_actual(proyecto)
        if previa and self.leer_nodo(previa).props.get("raiz") == raiz:
            stats.update(version=previa, sin_cambios=True, segundos=round(time.time() - t0, 1))
            return stats
        props = {"proyecto": proyecto, "raiz": raiz,
                 "autor": autor or getpass.getuser(),
                 "fecha": datetime.datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
                 "mensaje": (mensaje or "")[:300], "origen": str(carpeta)}
        if previa:
            props["previa"] = previa
        version, _ = self.guardar_nodo(Nodo("version", props=props))
        self.fijar_version(proyecto, version)
        stats.update(version=version, sin_cambios=False, segundos=round(time.time() - t0, 1))
        return stats

    # ─────────────────────────────────────────────────────────────────────────
    # RECORRER, RESTAURAR, COMPARAR
    # ─────────────────────────────────────────────────────────────────────────
    def alcanzables(self, h: str, excluir: set = None, historia: bool = True,
                    solo_existentes: bool = True) -> set:
        """Huellas necesarias para reconstruir 'h' (nodos + bloques).
        historia=False: solo el arbol de esa version, sin versiones previas.
        solo_existentes=False: incluye tambien las que faltan en este almacen."""
        excluir = excluir or set()
        vistos, pila = set(), [h]
        while pila:
            x = pila.pop()
            if x in vistos or x in excluir:
                continue
            if not self.tiene(x):
                if not solo_existentes:
                    vistos.add(x)
                continue
            vistos.add(x)
            try:
                nodo = self._nodo_si_es(x)
            except Exception:
                continue                      # objeto dañado: 'verificar' lo reporta
            if nodo is None:
                continue
            if nodo.nombre == "version":
                pila.append(nodo.props["raiz"])
                if historia and nodo.props.get("previa"):
                    pila.append(nodo.props["previa"])
            else:
                pila.extend(hijo.props["h"] for hijo in nodo.hijos)
        return vistos

    def _nodo_si_es(self, h: str):
        tipo, datos = self.leer_objeto(h, verificar=False)
        if tipo != NODO:
            return None
        return validar(datos.decode("utf-8"), **MAX_NODO)

    def _raiz_de(self, h: str) -> str:
        n = self.leer_nodo(h)
        return n.props["raiz"] if n.nombre == "version" else h

    def restaurar(self, ref: str, destino: str) -> dict:
        destino = Path(destino).expanduser()
        destino.mkdir(parents=True, exist_ok=True)
        stats = {"archivos": 0, "bytes": 0}

        def carpeta(h, ruta: Path):
            ruta.mkdir(parents=True, exist_ok=True)
            for e in self.leer_nodo(h).hijos:
                nombre = e.props["n"]
                if "/" in nombre or nombre in ("..", "."):
                    raise ValueError(f"nombre peligroso en el arbol: {nombre!r}")
                if e.props["k"] == "carpeta":
                    carpeta(e.props["h"], ruta / nombre)
                else:
                    archivo(e.props["h"], ruta / nombre)

        def archivo(h, ruta: Path):
            nodo = self.leer_nodo(h)
            with open(ruta, "wb") as f:
                for b in nodo.hijos:
                    datos = self.leer_bytes(b.props["h"])        # verifica huella
                    f.write(datos)
            if nodo.props.get("x"):
                os.chmod(ruta, 0o775)
            stats["archivos"] += 1
            stats["bytes"] += nodo.props.get("tam", 0)

        carpeta(self._raiz_de(self.resolver(ref)), destino)
        return stats

    def diferencias(self, a: str, b: str) -> list:
        """[(cambio, ruta)] entre dos versiones. Salta ramas identicas."""
        salida = []

        def entradas(h):
            return {e.props["n"]: e.props for e in self.leer_nodo(h).hijos} if h else {}

        def comparar(ha, hb, prefijo):
            if ha == hb:
                return                                   # rama identica: ni se abre
            ea, eb = entradas(ha), entradas(hb)
            for n in sorted(set(ea) | set(eb)):
                pa, pb = ea.get(n), eb.get(n)
                ruta = f"{prefijo}{n}"
                if pa and not pb:
                    salida.append(("borrado", ruta))
                elif pb and not pa:
                    salida.append(("nuevo", ruta))
                elif pa["h"] != pb["h"]:
                    if pa["k"] == pb["k"] == "carpeta":
                        comparar(pa["h"], pb["h"], ruta + "/")
                    else:
                        salida.append(("modificado", ruta))

        comparar(self._raiz_de(self.resolver(a)), self._raiz_de(self.resolver(b)), "")
        return salida

    def historial(self, proyecto: str) -> list:
        salida, h = [], self.version_actual(proyecto)
        while h and self.tiene(h) and len(salida) < 500:
            n = self.leer_nodo(h)
            salida.append((h, n.props))
            h = n.props.get("previa")
        return salida

    # ─────────────────────────────────────────────────────────────────────────
    # PAQUETES .nxf3 (transporte sin red) Y SINCRONIZACION M2M
    # ─────────────────────────────────────────────────────────────────────────
    def empacar(self, huellas: list) -> bytes:
        """Paquete: 'NXF3' + [huella(20B) + largo(4B) + cuerpo_guardado]*"""
        out = io.BytesIO()
        out.write(VERSION_FORMATO.encode())
        for h in huellas:
            cuerpo = self._ruta(h).read_bytes()
            out.write(bytes.fromhex(h))
            out.write(len(cuerpo).to_bytes(4, "big"))
            out.write(cuerpo)
        return out.getvalue()

    def desempacar(self, datos: bytes) -> dict:
        if datos[:4] != VERSION_FORMATO.encode():
            raise ValueError("no es un paquete NXF3")
        i, nuevos, repetidos = 4, 0, 0
        while i < len(datos):
            h = datos[i:i + 20].hex()
            largo = int.from_bytes(datos[i + 20:i + 24], "big")
            cuerpo = datos[i + 24:i + 24 + largo]
            i += 24 + largo
            tipo, contenido = self._abrir(cuerpo)
            if tipo not in (NODO, BLOQUE) or huella(contenido, tipo) != h:
                raise IOError(f"objeto alterado en el paquete: {h}")   # nada entra sin verificar
            _, nuevo = self.guardar_bytes(contenido, tipo)
            nuevos += nuevo
            repetidos += (not nuevo)
        return {"nuevos": nuevos, "repetidos": repetidos}

    def exportar(self, ref: str, salida: str, base: str = None) -> dict:
        h = self.resolver(ref)
        excluir = self.alcanzables(self.resolver(base)) if base else set()
        huellas = sorted(self.alcanzables(h, excluir))
        datos = self.empacar(huellas)
        Path(salida).write_bytes(datos)
        return {"version": h, "objetos": len(huellas), "bytes": len(datos)}

    def verificar(self) -> dict:
        ok, malos = 0, []
        for d in self.objetos.iterdir():
            if not d.is_dir():
                continue
            for f in d.iterdir():
                if f.name.startswith(".tmp_"):
                    continue
                h = d.name + f.name
                try:
                    self.leer_bytes(h)
                    ok += 1
                except Exception:
                    malos.append(h)
        return {"ok": ok, "corruptos": malos}

    def estadisticas(self) -> dict:
        n, guardado = 0, 0
        for d in self.objetos.iterdir():
            if d.is_dir():
                for f in d.iterdir():
                    n += 1
                    guardado += f.stat().st_size
        logico = 0
        for p in self.proyectos():
            try:
                for h in self.alcanzables(self.version_actual(p)):
                    nodo = self._nodo_si_es(h)
                    if nodo is not None and nodo.nombre == "archivo":
                        logico += nodo.props.get("tam", 0)
            except Exception:
                pass
        return {"proyectos": len(self.proyectos()), "objetos": n,
                "bytes_en_disco": guardado, "bytes_logicos_todas_las_versiones": logico}


# ─────────────────────────────────────────────────────────────────────────────
# CLIENTE M2M (otra maquina <-> servidor Arkani por Tailscale)
# ─────────────────────────────────────────────────────────────────────────────

def _http(metodo, url, llave, cuerpo=None, json_=None, timeout=600):
    import requests
    cab = {"X-Almacen-Key": llave}
    r = requests.request(metodo, url, headers=cab, data=cuerpo, json=json_, timeout=timeout)
    if r.status_code >= 400:
        raise RuntimeError(f"{metodo} {url} -> {r.status_code}: {r.text[:200]}")
    return r


def enviar(alm: Almacen, proyecto: str, servidor: str, llave: str) -> dict:
    h = alm.version_actual(proyecto)
    if not h:
        raise ValueError(f"no hay versiones locales de {proyecto}")
    todas = sorted(alm.alcanzables(h))
    faltan = []
    for i in range(0, len(todas), 5000):
        r = _http("POST", f"{servidor}/almacen/faltan", llave, json_={"huellas": todas[i:i + 5000]})
        faltan += r.json()["faltan"]
    enviados = 0
    lote, tam = [], 0
    for x in faltan + [None]:
        if x is not None:
            lote.append(x)
            tam += alm.tam_guardado(x)
        if lote and (x is None or tam > 32 * 1024 * 1024):
            _http("POST", f"{servidor}/almacen/objetos", llave, cuerpo=alm.empacar(lote))
            enviados += len(lote)
            lote, tam = [], 0
    _http("POST", f"{servidor}/almacen/ref", llave, json_={"proyecto": proyecto, "version": h})
    return {"version": h, "objetos_totales": len(todas), "enviados": enviados}


def traer(alm: Almacen, proyecto: str, servidor: str, llave: str) -> dict:
    h = _http("GET", f"{servidor}/almacen/ref/{proyecto}", llave).json()["version"]
    pendientes, bajados = [h], 0
    while pendientes:
        faltan = [x for x in dict.fromkeys(pendientes) if not alm.tiene(x)]
        pendientes = []
        for i in range(0, len(faltan), 2000):
            datos = _http("POST", f"{servidor}/almacen/paquete", llave,
                          json_={"huellas": faltan[i:i + 2000]}).content
            bajados += alm.desempacar(datos)["nuevos"]
        for x in faltan:
            nodo = alm._nodo_si_es(x)
            if nodo is None:
                continue
            if nodo.nombre == "version":
                pendientes.append(nodo.props["raiz"])
            else:
                pendientes.extend(e.props["h"] for e in nodo.hijos)
    alm.fijar_version(proyecto, h)
    return {"version": h, "objetos_bajados": bajados}


# ─────────────────────────────────────────────────────────────────────────────
# RUTAS DEL SERVIDOR (se registran en arkani_web.py)
# ─────────────────────────────────────────────────────────────────────────────

def registrar_rutas(app, alm: Almacen = None):
    """Agrega /almacen/* a Flask. Protegidas con la llave del almacen
    (python3 almacen_fractal.py llave), salvo /almacen/proyectos (lectura para la web local)."""
    from flask import request, jsonify, Response
    alm = alm or Almacen()

    def autorizado():
        return request.headers.get("X-Almacen-Key", "") == alm.llave_path.read_text().strip()

    @app.route("/almacen/proyectos")
    def _alm_proyectos():
        salida = []
        for p in alm.proyectos():
            try:
                h = alm.version_actual(p)
                pr = alm.leer_nodo(h).props
                salida.append({"proyecto": p, "version": h, "fecha": pr.get("fecha"),
                               "autor": pr.get("autor"), "mensaje": pr.get("mensaje", ""),
                               "versiones": len(alm.historial(p))})
            except Exception as e:
                salida.append({"proyecto": p, "error": str(e)})
        return jsonify({"proyectos": salida})

    @app.route("/almacen/faltan", methods=["POST"])
    def _alm_faltan():
        if not autorizado():
            return jsonify({"error": "llave invalida"}), 403
        hs = (request.json or {}).get("huellas", [])[:5000]
        return jsonify({"faltan": [h for h in hs
                                   if re.fullmatch(r"[0-9a-f]{40}", h) and not alm.tiene(h)]})

    @app.route("/almacen/objetos", methods=["POST"])
    def _alm_objetos():
        if not autorizado():
            return jsonify({"error": "llave invalida"}), 403
        try:
            return jsonify(alm.desempacar(request.get_data()))
        except Exception as e:
            return jsonify({"error": str(e)}), 400

    @app.route("/almacen/paquete", methods=["POST"])
    def _alm_paquete():
        if not autorizado():
            return jsonify({"error": "llave invalida"}), 403
        hs = [h for h in (request.json or {}).get("huellas", [])[:2000]
              if re.fullmatch(r"[0-9a-f]{40}", h) and alm.tiene(h)]
        return Response(alm.empacar(hs), mimetype="application/octet-stream")

    @app.route("/almacen/ref/<proyecto>")
    def _alm_ref_get(proyecto):
        if not autorizado():
            return jsonify({"error": "llave invalida"}), 403
        h = alm.version_actual(proyecto)
        return (jsonify({"version": h}) if h else (jsonify({"error": "no existe"}), 404))

    @app.route("/almacen/ref", methods=["POST"])
    def _alm_ref_post():
        if not autorizado():
            return jsonify({"error": "llave invalida"}), 403
        d = request.json or {}
        h, proyecto = d.get("version", ""), d.get("proyecto", "")
        if not alm.tiene(h) or alm._nodo_si_es(h) is None or alm.leer_nodo(h).nombre != "version":
            return jsonify({"error": "esa version no esta completa en el servidor"}), 400
        faltan = [x for x in alm.alcanzables(h, historia=False, solo_existentes=False)
                  if not alm.tiene(x)]
        if faltan:
            return jsonify({"error": f"faltan {len(faltan)} objetos; reenvia"}), 400
        actual = alm.version_actual(proyecto)
        if actual and actual != h and actual not in alm.alcanzables(h):
            # la version nueva no desciende de la del servidor: no se pisa trabajo ajeno
            return jsonify({"error": "conflicto: el servidor tiene cambios que tu version no "
                                     "incluye. Primero 'traer', combina y vuelve a publicar."}), 409
        alm.fijar_version(proyecto, h)
        return jsonify({"ok": True, "version": h})


# ─────────────────────────────────────────────────────────────────────────────
# CLI
# ─────────────────────────────────────────────────────────────────────────────

def _mb(n):
    return f"{n / 1048576:.2f} MB"


def main():
    ap = argparse.ArgumentParser(description="Almacen Fractal v3 — ARKANI NEXUS")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("publicar"); p.add_argument("carpeta"); p.add_argument("--proyecto", required=True)
    p.add_argument("-m", "--mensaje", default=""); p.add_argument("--autor")
    sub.add_parser("proyectos")
    p = sub.add_parser("versiones"); p.add_argument("proyecto")
    p = sub.add_parser("ver"); p.add_argument("ref")
    p = sub.add_parser("diferencias"); p.add_argument("a"); p.add_argument("b")
    p = sub.add_parser("restaurar"); p.add_argument("ref"); p.add_argument("destino")
    p = sub.add_parser("exportar"); p.add_argument("ref"); p.add_argument("salida"); p.add_argument("--base")
    p = sub.add_parser("importar"); p.add_argument("paquete")
    for nombre, flag in (("enviar", "--a"), ("traer", "--de")):
        p = sub.add_parser(nombre); p.add_argument("proyecto"); p.add_argument(flag, dest="servidor", required=True)
        p.add_argument("--llave", required=True)
    sub.add_parser("verificar"); sub.add_parser("estadisticas"); sub.add_parser("llave")
    a = ap.parse_args()
    alm = Almacen()

    if a.cmd == "publicar":
        s = alm.publicar(a.carpeta, a.proyecto, a.mensaje, a.autor)
        if s["sin_cambios"]:
            print(f"= Sin cambios desde la ultima version ({s['version'][:12]})")
        else:
            ahorro = 100 * (1 - s["bytes_nuevos"] / s["bytes_logicos"]) if s["bytes_logicos"] else 0
            print(f"✅ {a.proyecto} → version {s['version'][:12]}  ({s['segundos']}s)\n"
                  f"   {s['archivos']} archivos · {_mb(s['bytes_logicos'])} en total\n"
                  f"   bloques nuevos: {s['bloques_nuevos']} ({_mb(s['bytes_nuevos'])}) · "
                  f"ya existian: {s['bloques_repetidos']}  → {ahorro:.0f}% no se volvio a guardar")
    elif a.cmd == "proyectos":
        for pr in alm.proyectos():
            h = alm.version_actual(pr)
            n = alm.leer_nodo(h).props
            print(f"{pr:28} {h[:12]}  {n.get('fecha')}  {n.get('autor')}  {n.get('mensaje', '')[:50]}")
    elif a.cmd == "versiones":
        for h, pr in alm.historial(a.proyecto):
            print(f"{h[:12]}  {pr.get('fecha')}  {pr.get('autor'):10}  {pr.get('mensaje', '')}")
    elif a.cmd == "ver":
        h = alm.resolver(a.ref)
        tipo, datos = alm.leer_objeto(h)
        if tipo == NODO:
            print(f"[{h}]\n{datos.decode('utf-8')[:4000]}")
        else:
            print(f"[{h}] bloque de datos ({len(datos)} bytes)")
    elif a.cmd == "diferencias":
        cambios = alm.diferencias(a.a, a.b)
        for tipo, ruta in cambios:
            print(f"  {'+' if tipo == 'nuevo' else '-' if tipo == 'borrado' else '~'} {ruta}")
        print(f"{len(cambios)} cambio(s)")
    elif a.cmd == "restaurar":
        s = alm.restaurar(a.ref, a.destino)
        print(f"✅ {s['archivos']} archivos ({_mb(s['bytes'])}) restaurados y verificados en {a.destino}")
    elif a.cmd == "exportar":
        s = alm.exportar(a.ref, a.salida, a.base)
        print(f"✅ {a.salida}: {s['objetos']} objetos, {_mb(s['bytes'])} (version {s['version'][:12]})")
    elif a.cmd == "importar":
        s = alm.desempacar(Path(a.paquete).read_bytes())
        print(f"✅ importados {s['nuevos']} objetos nuevos ({s['repetidos']} ya estaban). "
              f"Para fijar el proyecto usa 'traer' o 'restaurar <huella>'.")
    elif a.cmd == "enviar":
        s = enviar(alm, a.proyecto, a.servidor.rstrip("/"), a.llave)
        print(f"✅ enviados {s['enviados']} de {s['objetos_totales']} objetos (el resto ya estaba alla)")
    elif a.cmd == "traer":
        s = traer(alm, a.proyecto, a.servidor.rstrip("/"), a.llave)
        print(f"✅ {a.proyecto} → {s['version'][:12]} ({s['objetos_bajados']} objetos bajados)")
    elif a.cmd == "verificar":
        s = alm.verificar()
        print(f"{s['ok']} objetos correctos, {len(s['corruptos'])} corruptos")
        for h in s["corruptos"][:20]:
            print("  ✖", h)
    elif a.cmd == "estadisticas":
        s = alm.estadisticas()
        print(f"proyectos: {s['proyectos']} · objetos: {s['objetos']}\n"
              f"en disco: {_mb(s['bytes_en_disco'])} · lo que ocupan todas las versiones "
              f"sin deduplicar: {_mb(s['bytes_logicos_todas_las_versiones'])}")
    elif a.cmd == "llave":
        print(alm.llave_path.read_text().strip())


if __name__ == "__main__":
    main()
