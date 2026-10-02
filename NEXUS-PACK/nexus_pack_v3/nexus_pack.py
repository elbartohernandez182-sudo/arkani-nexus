#!/usr/bin/env python3
"""
NEXUS-PACK v3 — Fractalizador de archivos (tipo WinRAR) · Protocolo Wardenclyffe
==============================================================================
Formato .nxf3:
  - Corte por CONTENIDO (bloques de tamaño variable, ~64 KB): si dos archivos o dos
    partes de un archivo se repiten, el bloque se guarda UNA sola vez (deduplicación).
  - Cada bloque se comprime con LZMA (más fuerte que zip) solo si así ocupa menos.
  - Huella BLAKE2b de cada bloque y de cada archivo: al extraer se verifica bit a bit.
  - Contraseña opcional: cifrado AES-256-GCM real (clave derivada con scrypt). Sin la
    contraseña correcta no se puede leer ni el contenido ni la lista de archivos.

Uso en terminal:
  python3 nexus_pack.py comprimir  <carpeta_o_archivo> [...] -o salida.nxf3 [-p CONTRASEÑA]
  python3 nexus_pack.py extraer    archivo.nxf3 [-d destino] [-p CONTRASEÑA]
  python3 nexus_pack.py listar     archivo.nxf3 [-p CONTRASEÑA]
  python3 nexus_pack.py verificar  archivo.nxf3 [-p CONTRASEÑA]
Ventanas: python3 nexus_pack_gui.py
"""
import os
import io
import sys
import json
import lzma
import time
import struct
import hashlib
import argparse
from pathlib import Path

MAGIA = b"NXF3"
VERSION = 1
BANDERA_CIFRADO = 1

# ── Corte por contenido (Gear rolling hash, estilo FastCDC) ─────────────────
MIN_BLOQUE, MEDIO_BLOQUE, MAX_BLOQUE = 16 * 1024, 64 * 1024, 256 * 1024
_MASCARA = (1 << 16) - 1                     # ~64 KB de promedio
_GEAR = [int.from_bytes(hashlib.blake2b(bytes([i]), digest_size=8).digest(), "little")
         for i in range(256)]
_M64 = (1 << 64) - 1


def cortar(datos: bytes):
    """Divide en bloques según el contenido: insertar un byte solo cambia 1-2 bloques."""
    n, i, inicio = len(datos), 0, 0
    while inicio < n:
        fin = min(inicio + MAX_BLOQUE, n)
        i = min(inicio + MIN_BLOQUE, n)
        h = 0
        corte = fin
        while i < fin:
            h = ((h << 1) + _GEAR[datos[i]]) & _M64
            if (h & _MASCARA) == 0:
                corte = i + 1
                break
            i += 1
        yield datos[inicio:corte]
        inicio = corte


def huella(b: bytes) -> str:
    return hashlib.blake2b(b, digest_size=20).hexdigest()


# ── Cifrado ─────────────────────────────────────────────────────────────────
def _clave(password: str, sal: bytes) -> bytes:
    return hashlib.scrypt(password.encode("utf-8"), salt=sal, n=2 ** 15, r=8, p=1,
                          maxmem=64 * 1024 * 1024, dklen=32)


def _cifrar(clave: bytes, datos: bytes) -> bytes:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    nonce = os.urandom(12)
    return nonce + AESGCM(clave).encrypt(nonce, datos, MAGIA)


def _descifrar(clave: bytes, datos: bytes) -> bytes:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.exceptions import InvalidTag
    try:
        return AESGCM(clave).decrypt(datos[:12], datos[12:], MAGIA)
    except InvalidTag:
        raise ValueError("Contraseña incorrecta o archivo dañado.")


# ── Comprimir ───────────────────────────────────────────────────────────────
def _recolectar(entradas):
    archivos = []
    for e in entradas:
        p = Path(e)
        if p.is_file():
            archivos.append((p, p.name))
        elif p.is_dir():
            base = p.parent
            for f in sorted(p.rglob("*")):
                if f.is_file() and not f.is_symlink():
                    archivos.append((f, str(f.relative_to(base))))
        else:
            raise FileNotFoundError(f"No existe: {e}")
    return archivos


def comprimir(entradas, salida, password=None, progreso=None):
    """Crea un .nxf3. progreso(texto, fraccion) opcional para la ventana."""
    avisar = progreso or (lambda t, f: None)
    archivos = _recolectar(entradas)
    total = sum(f.stat().st_size for f, _ in archivos) or 1
    bloques, orden, manifiesto, leido = {}, [], [], 0
    for ruta, nombre in archivos:
        datos = ruta.read_bytes()
        lista = []
        for b in cortar(datos):
            h = huella(b)
            if h not in bloques:
                comp = lzma.compress(b, preset=6)
                bloques[h] = (1, comp) if len(comp) < len(b) else (0, b)
                orden.append(h)
            lista.append(h)
        st = ruta.stat()
        manifiesto.append({"ruta": nombre, "tam": len(datos), "huella": huella(datos),
                           "modo": st.st_mode & 0o777, "mtime": int(st.st_mtime), "bloques": lista})
        leido += len(datos)
        avisar(f"Fractalizando {nombre}", leido / total)

    cuerpo = io.BytesIO()
    indice = {}
    for h in orden:
        tipo, b = bloques[h]
        indice[h] = [cuerpo.tell(), len(b), tipo]
        cuerpo.write(b)
    meta = json.dumps({"archivos": manifiesto, "indice": indice, "creado": int(time.time()),
                       "herramienta": "NEXUS-PACK v3"}, ensure_ascii=False).encode("utf-8")
    meta = lzma.compress(meta)
    cuerpo = cuerpo.getvalue()

    banderas, sal = 0, b""
    if password:
        banderas |= BANDERA_CIFRADO
        sal = os.urandom(16)
        k = _clave(password, sal)
        meta, cuerpo = _cifrar(k, meta), _cifrar(k, cuerpo)

    with open(salida, "wb") as f:
        f.write(MAGIA + struct.pack("<BBH", VERSION, banderas, len(sal)) + sal)
        f.write(struct.pack("<Q", len(meta)) + meta + cuerpo)
    original = sum(m["tam"] for m in manifiesto)
    final = os.path.getsize(salida)
    avisar("Listo", 1.0)
    return {"archivos": len(manifiesto), "original": original, "final": final,
            "bloques_unicos": len(orden),
            "bloques_totales": sum(len(m["bloques"]) for m in manifiesto),
            "ahorro_pct": round(100 * (1 - final / original), 1) if original else 0.0,
            "cifrado": bool(password)}


# ── Leer / extraer ──────────────────────────────────────────────────────────
def _abrir(ruta, password=None):
    with open(ruta, "rb") as f:
        datos = f.read()
    if datos[:4] != MAGIA:
        raise ValueError("No es un archivo NEXUS-PACK v3 (.nxf3).")
    version, banderas, lsal = struct.unpack("<BBH", datos[4:8])
    pos = 8
    sal = datos[pos:pos + lsal]; pos += lsal
    (lmeta,) = struct.unpack("<Q", datos[pos:pos + 8]); pos += 8
    meta, cuerpo = datos[pos:pos + lmeta], datos[pos + lmeta:]
    if banderas & BANDERA_CIFRADO:
        if not password:
            raise ValueError("Este archivo está protegido con contraseña.")
        k = _clave(password, sal)
        meta, cuerpo = _descifrar(k, meta), _descifrar(k, cuerpo)
    meta = json.loads(lzma.decompress(meta).decode("utf-8"))
    return meta, cuerpo, bool(banderas & BANDERA_CIFRADO)


def _bloque(cuerpo, indice, h):
    ini, tam, tipo = indice[h]
    b = cuerpo[ini:ini + tam]
    b = lzma.decompress(b) if tipo == 1 else b
    if huella(b) != h:
        raise ValueError(f"Bloque dañado ({h[:10]}…): el archivo .nxf3 está corrupto.")
    return b


def listar(ruta, password=None):
    meta, _, cifrado = _abrir(ruta, password)
    return {"cifrado": cifrado, "archivos": [(a["ruta"], a["tam"]) for a in meta["archivos"]]}


def extraer(ruta, destino=".", password=None, progreso=None, solo_verificar=False):
    avisar = progreso or (lambda t, f: None)
    meta, cuerpo, _ = _abrir(ruta, password)
    destino = Path(destino).resolve()
    arch = meta["archivos"]
    for n, a in enumerate(arch, 1):
        datos = b"".join(_bloque(cuerpo, meta["indice"], h) for h in a["bloques"])
        if huella(datos) != a["huella"] or len(datos) != a["tam"]:
            raise ValueError(f"Verificación fallida en {a['ruta']}.")
        if not solo_verificar:
            sal = (destino / a["ruta"]).resolve()
            if not str(sal).startswith(str(destino)):          # evita rutas tipo ../../
                raise ValueError(f"Ruta peligrosa en el paquete: {a['ruta']}")
            sal.parent.mkdir(parents=True, exist_ok=True)
            sal.write_bytes(datos)
            try:
                os.chmod(sal, a.get("modo", 0o644))
                os.utime(sal, (a["mtime"], a["mtime"]))
            except Exception:
                pass
        avisar(("Verificando " if solo_verificar else "Extrayendo ") + a["ruta"], n / len(arch))
    return len(arch)


def _mb(n):
    return f"{n / 1e6:.2f} MB"


def main():
    ap = argparse.ArgumentParser(description="NEXUS-PACK v3 — fractalizador de archivos")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("comprimir"); c.add_argument("entradas", nargs="+"); c.add_argument("-o", "--salida", required=True)
    c.add_argument("-p", "--password")
    for nombre in ("extraer", "listar", "verificar"):
        s = sub.add_parser(nombre); s.add_argument("archivo"); s.add_argument("-p", "--password")
        if nombre == "extraer":
            s.add_argument("-d", "--destino", default=".")
    a = ap.parse_args()
    try:
        if a.cmd == "comprimir":
            r = comprimir(a.entradas, a.salida, a.password)
            print(f"✅ {r['archivos']} archivos · {_mb(r['original'])} → {_mb(r['final'])} "
                  f"(ahorro {r['ahorro_pct']}%) · bloques únicos {r['bloques_unicos']}/{r['bloques_totales']}"
                  f"{' · 🔒 cifrado' if r['cifrado'] else ''}")
        elif a.cmd == "extraer":
            print(f"✅ {extraer(a.archivo, a.destino, a.password)} archivos extraídos y verificados en {a.destino}")
        elif a.cmd == "verificar":
            print(f"✅ Íntegro: {extraer(a.archivo, password=a.password, solo_verificar=True)} archivos verificados")
        else:
            r = listar(a.archivo, a.password)
            for ruta, tam in r["archivos"]:
                print(f"{tam:>12,}  {ruta}")
            print(f"{len(r['archivos'])} archivos{' · 🔒 cifrado' if r['cifrado'] else ''}")
    except Exception as e:
        print(f"❌ {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
