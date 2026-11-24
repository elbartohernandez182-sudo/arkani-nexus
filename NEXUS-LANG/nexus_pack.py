#!/usr/bin/env python3
"""
NEXUS-PACK v4 — Fractalizador de archivos (tipo WinRAR) con el DICCIONARIO M2M de Arkani · Protocolo Wardenclyffe
================================================================================================================
Formato .nxf4 (lee también .nxf3):
  - Corte por CONTENIDO (bloques variables ~64 KB, hash rodante Gear/FastCDC): lo repetido se guarda UNA vez
    (dentro de un archivo, entre archivos y entre versiones de un mismo archivo).
  - Cada bloque se comprime con el MEJOR de: zstd con el diccionario Arkani v2 · zstd nivel 19 · LZMA · sin comprimir.
    El diccionario (arkani_v2.dict, 256 KB) conoce el "ADN" de Arkani: código Python, lecciones, mensajes M2M.
    Ayuda MUCHO en archivos chicos de texto/código/JSON; en archivos grandes o ya comprimidos (fotos, video, GGUF,
    zip) casi no cambia nada — ahí lo que ahorra es la deduplicación.
  - Huella del diccionario en la cabecera (4 bytes BLAKE2b): si quien abre el paquete tiene otro diccionario, lo dice.
  - Huella BLAKE2b de cada bloque y de cada archivo: al extraer se verifica bit a bit.
  - Contraseña opcional: AES-256-GCM real (clave con scrypt). Sin ella no se ve ni el contenido ni la lista.

Terminal:
  python nexus_pack.py comprimir  <carpeta_o_archivo> [...] -o salida.nxf4 [-p CONTRASEÑA] [-D arkani_v2.dict] [--sin-diccionario]
  python nexus_pack.py extraer    archivo.nxf4 [-d destino] [-p CONTRASEÑA] [-D arkani_v2.dict]
  python nexus_pack.py listar     archivo.nxf4 [-p CONTRASEÑA]
  python nexus_pack.py verificar  archivo.nxf4 [-p CONTRASEÑA]
Ventanas:  python nexus_pack_gui.py
Requisitos: pip install zstandard cryptography   (cryptography solo si usas contraseña)
"""
import argparse
import hashlib
import io
import json
import lzma
import os
import struct
import sys
import time
from pathlib import Path

MAGIA, MAGIA_V3 = b"NXF4", b"NXF3"
VERSION = 1
BANDERA_CIFRADO, BANDERA_DICC = 1, 2
CRUDO, LZMA, ZSTD, ZSTD_DICC = 0, 1, 2, 3
NOMBRES = {CRUDO: "sin comprimir", LZMA: "LZMA", ZSTD: "zstd-19", ZSTD_DICC: "zstd+diccionario"}
DICC_NOMBRE = "arkani_v2.dict"

# ── Corte por contenido (Gear rolling hash, estilo FastCDC) ─────────────────
MIN_BLOQUE, MAX_BLOQUE = 16 * 1024, 256 * 1024
_MASCARA = (1 << 16) - 1                     # ~64 KB de promedio
_GEAR = [int.from_bytes(hashlib.blake2b(bytes([i]), digest_size=8).digest(), "little") for i in range(256)]
_M64 = (1 << 64) - 1


def cortar(datos: bytes):
    """Divide en bloques según el contenido: insertar un byte solo cambia 1-2 bloques."""
    n, inicio = len(datos), 0
    while inicio < n:
        fin = min(inicio + MAX_BLOQUE, n)
        i = min(inicio + MIN_BLOQUE, n)
        h, corte = 0, fin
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


# ── Diccionario Arkani ──────────────────────────────────────────────────────
def buscar_diccionario(ruta=None):
    """Busca arkani_v2.dict: la ruta dada, junto al programa (también dentro del .exe), ~/.nexus, o el servidor."""
    candidatos = [ruta] if ruta else []
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    candidatos += [os.environ.get("NEXUS_DICT"), base / DICC_NOMBRE, Path(__file__).resolve().parent / DICC_NOMBRE,
                   Path.home() / ".nexus" / DICC_NOMBRE, Path("/opt/arkani/NEXUS/memoria_fractal/m2m") / DICC_NOMBRE]
    for c in candidatos:
        if c and Path(c).is_file():
            return Path(c)
    return None


class Diccionario:
    def __init__(self, ruta):
        import zstandard as zstd
        self.ruta = Path(ruta)
        self.bytes = self.ruta.read_bytes()
        self.huella = hashlib.blake2b(self.bytes, digest_size=4).digest()   # misma huella que fractal4.py
        d = zstd.ZstdCompressionDict(self.bytes)
        self.comp = zstd.ZstdCompressor(level=19, dict_data=d)
        self.desc = zstd.ZstdDecompressor(dict_data=d)


# ── Cifrado ─────────────────────────────────────────────────────────────────
def _clave(password: str, sal: bytes) -> bytes:
    return hashlib.scrypt(password.encode("utf-8"), salt=sal, n=2 ** 15, r=8, p=1, maxmem=64 * 1024 * 1024, dklen=32)


def _cifrar(clave, datos, aad):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    nonce = os.urandom(12)
    return nonce + AESGCM(clave).encrypt(nonce, datos, aad)


def _descifrar(clave, datos, aad):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.exceptions import InvalidTag
    try:
        return AESGCM(clave).decrypt(datos[:12], datos[12:], aad)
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
            for f in sorted(p.rglob("*")):
                if f.is_file() and not f.is_symlink():
                    archivos.append((f, str(f.relative_to(p.parent)).replace("\\", "/")))
        else:
            raise FileNotFoundError(f"No existe: {e}")
    return archivos


def _mejor(b, dic, zc, rapido):
    """Prueba los métodos y se queda con el que ocupa menos."""
    opciones = [(CRUDO, b), (ZSTD, zc.compress(b))]
    if dic is not None:
        opciones.append((ZSTD_DICC, dic.comp.compress(b)))
    if not rapido:
        opciones.append((LZMA, lzma.compress(b, preset=6)))
    return min(opciones, key=lambda o: len(o[1]))


def comprimir(entradas, salida, password=None, progreso=None, diccionario=None, usar_diccionario=True, rapido=False):
    """Crea un .nxf4. progreso(texto, fraccion) opcional para la ventana."""
    import zstandard as zstd
    avisar = progreso or (lambda t, f: None)
    ruta_dic = buscar_diccionario(diccionario) if usar_diccionario else None
    dic = Diccionario(ruta_dic) if ruta_dic else None
    zc = zstd.ZstdCompressor(level=19)
    archivos = _recolectar(entradas)
    total = sum(f.stat().st_size for f, _ in archivos) or 1
    bloques, orden, manifiesto, leido, usos = {}, [], [], 0, {}
    for ruta, nombre in archivos:
        datos = ruta.read_bytes()
        lista = []
        for b in cortar(datos):
            h = huella(b)
            if h not in bloques:
                metodo, comp = _mejor(b, dic, zc, rapido)
                bloques[h] = (metodo, comp)
                usos[metodo] = usos.get(metodo, 0) + 1
                orden.append(h)
            lista.append(h)
        st = ruta.stat()
        manifiesto.append({"ruta": nombre, "tam": len(datos), "huella": huella(datos),
                           "modo": st.st_mode & 0o777, "mtime": int(st.st_mtime), "bloques": lista})
        leido += len(datos)
        avisar(f"Fractalizando {nombre}", leido / total)
    usa_dic = usos.get(ZSTD_DICC, 0) > 0
    cuerpo, indice = io.BytesIO(), {}
    for h in orden:
        metodo, b = bloques[h]
        indice[h] = [cuerpo.tell(), len(b), metodo]
        cuerpo.write(b)
    meta = json.dumps({"archivos": manifiesto, "indice": indice, "creado": int(time.time()),
                       "herramienta": "NEXUS-PACK v4", "metodos": {NOMBRES[k]: v for k, v in usos.items()},
                       "diccionario": dic.ruta.name if usa_dic else None}, ensure_ascii=False).encode("utf-8")
    meta = zc.compress(meta)
    cuerpo = cuerpo.getvalue()
    banderas, sal = (BANDERA_DICC if usa_dic else 0), b""
    hdic = dic.huella if usa_dic else b"\0\0\0\0"
    if password:
        banderas |= BANDERA_CIFRADO
        sal = os.urandom(16)
        k = _clave(password, sal)
        meta, cuerpo = _cifrar(k, meta, MAGIA + hdic), _cifrar(k, cuerpo, MAGIA + hdic)
    with open(salida, "wb") as f:
        f.write(MAGIA + struct.pack("<BBH", VERSION, banderas, len(sal)) + sal + hdic)
        f.write(struct.pack("<Q", len(meta)) + meta + cuerpo)
    original = sum(m["tam"] for m in manifiesto)
    final = os.path.getsize(salida)
    avisar("Listo", 1.0)
    return {"archivos": len(manifiesto), "original": original, "final": final, "bloques_unicos": len(orden),
            "bloques_totales": sum(len(m["bloques"]) for m in manifiesto),
            "ahorro_pct": round(100 * (1 - final / original), 1) if original else 0.0, "cifrado": bool(password),
            "diccionario": (f"{dic.ruta.name} ({hdic.hex()})" if usa_dic else
                            ("encontrado pero no ayudó" if dic else "no encontrado")),
            "metodos": {NOMBRES[k]: v for k, v in usos.items()}}


# ── Leer / extraer ──────────────────────────────────────────────────────────
def _abrir(ruta, password=None, diccionario=None):
    datos = Path(ruta).read_bytes()
    magia = datos[:4]
    if magia not in (MAGIA, MAGIA_V3):
        raise ValueError("No es un archivo NEXUS-PACK (.nxf4 / .nxf3).")
    version, banderas, lsal = struct.unpack("<BBH", datos[4:8])
    pos = 8
    sal = datos[pos:pos + lsal]; pos += lsal
    hdic = b""
    if magia == MAGIA:
        hdic = datos[pos:pos + 4]; pos += 4
    (lmeta,) = struct.unpack("<Q", datos[pos:pos + 8]); pos += 8
    meta, cuerpo = datos[pos:pos + lmeta], datos[pos + lmeta:]
    if banderas & BANDERA_CIFRADO:
        if not password:
            raise ValueError("Este archivo está protegido con contraseña.")
        k = _clave(password, sal)
        aad = magia + hdic if magia == MAGIA else MAGIA_V3
        meta, cuerpo = _descifrar(k, meta, aad), _descifrar(k, cuerpo, aad)
    dic = None
    if magia == MAGIA:
        import zstandard as zstd
        meta = json.loads(zstd.ZstdDecompressor().decompress(meta).decode("utf-8"))
        if banderas & BANDERA_DICC:
            r = buscar_diccionario(diccionario)
            dic = Diccionario(r) if r else None
            if dic is None or dic.huella != hdic:
                raise ValueError(f"Este paquete usa el diccionario Arkani con huella {hdic.hex()} y "
                                 f"{'no encontré ninguno' if dic is None else 'el tuyo es ' + dic.huella.hex()}. "
                                 f"Pon el {DICC_NOMBRE} correcto junto al programa o en ~/.nexus/")
    else:
        meta = json.loads(lzma.decompress(meta).decode("utf-8"))
    return meta, cuerpo, bool(banderas & BANDERA_CIFRADO), dic, magia


def _bloque(cuerpo, indice, h, dic, magia):
    ini, tam, tipo = indice[h]
    b = cuerpo[ini:ini + tam]
    if magia == MAGIA_V3:
        b = lzma.decompress(b) if tipo == 1 else b
    elif tipo == LZMA:
        b = lzma.decompress(b)
    elif tipo == ZSTD:
        import zstandard as zstd
        b = zstd.ZstdDecompressor().decompress(b)
    elif tipo == ZSTD_DICC:
        b = dic.desc.decompress(b)
    if huella(b) != h:
        raise ValueError(f"Bloque dañado ({h[:10]}…): el paquete está corrupto.")
    return b


def listar(ruta, password=None):
    meta, _, cifrado, _, _ = _abrir(ruta, password, None) if not _necesita_dic(ruta) else _abrir_lista(ruta, password)
    return {"cifrado": cifrado, "archivos": [(a["ruta"], a["tam"]) for a in meta["archivos"]],
            "metodos": meta.get("metodos", {}), "diccionario": meta.get("diccionario")}


def _necesita_dic(ruta):
    with open(ruta, "rb") as f:
        cab = f.read(8)
    return cab[:4] == MAGIA and bool(cab[5] & BANDERA_DICC)


def _abrir_lista(ruta, password):
    """Para LISTAR no hace falta el diccionario (la lista no lo usa)."""
    datos = Path(ruta).read_bytes()
    _, banderas, lsal = struct.unpack("<BBH", datos[4:8])
    pos = 8 + lsal
    sal, hdic = datos[8:8 + lsal], datos[pos:pos + 4]
    pos += 4
    (lmeta,) = struct.unpack("<Q", datos[pos:pos + 8]); pos += 8
    meta = datos[pos:pos + lmeta]
    if banderas & BANDERA_CIFRADO:
        if not password:
            raise ValueError("Este archivo está protegido con contraseña.")
        meta = _descifrar(_clave(password, sal), meta, MAGIA + hdic)
    import zstandard as zstd
    return json.loads(zstd.ZstdDecompressor().decompress(meta).decode("utf-8")), None, bool(banderas & 1), None, MAGIA


def extraer(ruta, destino=".", password=None, progreso=None, solo_verificar=False, diccionario=None):
    avisar = progreso or (lambda t, f: None)
    meta, cuerpo, _, dic, magia = _abrir(ruta, password, diccionario)
    destino = Path(destino).resolve()
    arch = meta["archivos"]
    for n, a in enumerate(arch, 1):
        datos = b"".join(_bloque(cuerpo, meta["indice"], h, dic, magia) for h in a["bloques"])
        if huella(datos) != a["huella"] or len(datos) != a["tam"]:
            raise ValueError(f"Verificación fallida en {a['ruta']}.")
        if not solo_verificar:
            sal = (destino / a["ruta"]).resolve()
            if destino != sal and destino not in sal.parents:          # evita rutas tipo ../../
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
    ap = argparse.ArgumentParser(description="NEXUS-PACK v4 — fractalizador de archivos con diccionario Arkani")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("comprimir"); c.add_argument("entradas", nargs="+"); c.add_argument("-o", "--salida", required=True)
    c.add_argument("-p", "--password"); c.add_argument("-D", "--diccionario")
    c.add_argument("--sin-diccionario", action="store_true"); c.add_argument("--rapido", action="store_true",
                                                                            help="sin LZMA (más rápido)")
    for nombre in ("extraer", "listar", "verificar"):
        s = sub.add_parser(nombre); s.add_argument("archivo"); s.add_argument("-p", "--password")
        s.add_argument("-D", "--diccionario")
        if nombre == "extraer":
            s.add_argument("-d", "--destino", default=".")
    a = ap.parse_args()
    try:
        if a.cmd == "comprimir":
            r = comprimir(a.entradas, a.salida, a.password, diccionario=a.diccionario,
                          usar_diccionario=not a.sin_diccionario, rapido=a.rapido)
            print(f"✅ {r['archivos']} archivos · {_mb(r['original'])} → {_mb(r['final'])} (ahorro {r['ahorro_pct']}%) · "
                  f"bloques únicos {r['bloques_unicos']}/{r['bloques_totales']}{' · 🔒 cifrado' if r['cifrado'] else ''}")
            print(f"   diccionario: {r['diccionario']} · métodos: " + ", ".join(f"{k} {v}" for k, v in r["metodos"].items()))
        elif a.cmd == "extraer":
            print(f"✅ {extraer(a.archivo, a.destino, a.password, diccionario=a.diccionario)} archivos extraídos y verificados en {a.destino}")
        elif a.cmd == "verificar":
            print(f"✅ Íntegro: {extraer(a.archivo, password=a.password, solo_verificar=True, diccionario=a.diccionario)} archivos verificados")
        else:
            r = listar(a.archivo, a.password)
            for ruta, tam in r["archivos"]:
                print(f"{tam:>12,}  {ruta}")
            print(f"{len(r['archivos'])} archivos{' · 🔒 cifrado' if r['cifrado'] else ''}"
                  + (f" · diccionario {r['diccionario']}" if r.get("diccionario") else ""))
    except Exception as e:
        print(f"❌ {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
