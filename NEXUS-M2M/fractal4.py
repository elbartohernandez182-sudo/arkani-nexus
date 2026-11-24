#!/usr/bin/env python3
"""
FRACTAL-4 v2 · formato de mensajes M2M de Arkani (Alpha ↔ Beta, disco, registros)
================================================================================
Paquete:  b"AK" | versión (1 byte) | huella del diccionario (4 bytes, BLAKE2b) | trama zstd
  - La huella dice EXACTAMENTE con qué diccionario se comprimió: un nodo con otro diccionario
    no adivina, avisa ("pide arkani_v2.dict al Alpha").
  - Un nodo puede tener cargados varios diccionarios (v1 y v2) durante la transición.
  - zstd guarda su propia suma de verificación: si un byte se daña en el camino, se detecta.
  - Versión 0 = sin diccionario (sirve para cualquier nodo).
Dónde SÍ sirve: red Alpha↔Beta (Tailscale), disco, bitácoras, memoria fractal guardada.
Dónde NO: "dentro" del modelo. El modelo piensa en tokens de su tokenizador; ver LEEME_FRACTAL4_v2.txt.

  from fractal4 import Fractal4
  f4 = Fractal4(["/opt/arkani/NEXUS/memoria_fractal/m2m/arkani_v2.dict"])
  paquete = f4.comprimir({"tipo": "leccion", "p": "...", "r": "..."})   # dict, str o bytes
  original = f4.descomprimir(paquete)                                       # mismo tipo de vuelta

  python3 fractal4.py --prueba [ruta.dict]      (autoprueba)
"""
import hashlib
import json
import struct
import sys

import zstandard as zstd

MAGIA = b"AK"
CAB = struct.Struct(">2sB4s")          # 7 bytes
_TIPO_BYTES, _TIPO_TEXTO, _TIPO_JSON = 0, 1, 2


class Fractal4Error(ValueError):
    pass


def huella(dic_bytes):
    return hashlib.blake2b(dic_bytes, digest_size=4).digest()


class Fractal4:
    def __init__(self, diccionarios=(), nivel=6, version=2):
        self.nivel, self.version = nivel, version
        self._dic = {}                 # huella → zstd.ZstdCompressionDict
        self._principal = None
        for ruta in diccionarios:
            self.cargar(ruta)

    def cargar(self, ruta_o_bytes, principal=True):
        datos = ruta_o_bytes if isinstance(ruta_o_bytes, (bytes, bytearray)) else open(ruta_o_bytes, "rb").read()
        h = huella(datos)
        self._dic[h] = zstd.ZstdCompressionDict(bytes(datos))
        if principal or self._principal is None:
            self._principal = h
        return h.hex()

    def comprimir(self, obj, sin_diccionario=False):
        if isinstance(obj, (bytes, bytearray)):
            tipo, datos = _TIPO_BYTES, bytes(obj)
        elif isinstance(obj, str):
            tipo, datos = _TIPO_TEXTO, obj.encode("utf-8")
        else:
            tipo, datos = _TIPO_JSON, json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        datos = bytes([tipo]) + datos
        if sin_diccionario or self._principal is None:
            h, ver, c = b"\0\0\0\0", 0, zstd.ZstdCompressor(level=self.nivel, write_checksum=True)
        else:
            h, ver = self._principal, self.version
            c = zstd.ZstdCompressor(level=self.nivel, dict_data=self._dic[h], write_checksum=True, write_dict_id=False)
        return CAB.pack(MAGIA, ver, h) + c.compress(datos)

    def descomprimir(self, paquete):
        if len(paquete) < CAB.size:
            raise Fractal4Error("Paquete demasiado corto")
        magia, ver, h = CAB.unpack(paquete[:CAB.size])
        if magia != MAGIA:
            raise Fractal4Error("No es un paquete Fractal-4 (cabecera AK ausente)")
        if ver == 0:
            d = zstd.ZstdDecompressor()
        else:
            if h not in self._dic:
                raise Fractal4Error(f"Falta el diccionario {h.hex()} (versión {ver}). Pídelo al Alpha.")
            d = zstd.ZstdDecompressor(dict_data=self._dic[h])
        try:
            datos = d.decompress(paquete[CAB.size:])
        except zstd.ZstdError as e:
            raise Fractal4Error(f"Paquete dañado: {e}") from None
        tipo, cuerpo = datos[0], datos[1:]
        if tipo == _TIPO_BYTES:
            return cuerpo
        texto = cuerpo.decode("utf-8")
        return texto if tipo == _TIPO_TEXTO else json.loads(texto)

    @staticmethod
    def info(paquete):
        magia, ver, h = CAB.unpack(paquete[:CAB.size])
        return {"valido": magia == MAGIA, "version": ver, "diccionario": h.hex(), "bytes": len(paquete)}


def _autoprueba(ruta_dic=None):
    import random
    random.seed(1)
    muestras = [{"tipo": "leccion", "p": f"¿Qué es la clasificación {x}?", "r": f"La clasificación {x} ordena hallazgos por riesgo."}
                for x in ("TI-RADS", "BI-RADS", "LI-RADS", "PI-RADS", "Bosniak")] * 60
    if ruta_dic:
        dic = open(ruta_dic, "rb").read()
    else:
        dic = zstd.train_dictionary(8192, [json.dumps(m, ensure_ascii=False).encode() for m in muestras[:200]]).as_bytes()
    a, b = Fractal4(), Fractal4()
    hid = a.cargar(dic)
    for obj in (muestras[0], "texto con ñ y acentos áéíóú", b"\x00\x01binario\xff", {"vacío": []}):
        p = a.comprimir(obj)
        try:
            b.descomprimir(p)
            raise AssertionError("debió pedir el diccionario")
        except Fractal4Error as e:
            assert "Falta el diccionario" in str(e)
        assert a.descomprimir(p) == obj, obj
        assert b.descomprimir(a.comprimir(obj, sin_diccionario=True)) == obj
    p = bytearray(a.comprimir(muestras[1]))
    p[-6] ^= 0xFF
    try:
        a.descomprimir(bytes(p))
        raise AssertionError("debió detectar daño")
    except Fractal4Error:
        pass
    m = json.dumps(muestras[2], ensure_ascii=False).encode()
    print(f"diccionario {hid} · mensaje {len(m)} B → sin dicc {len(a.comprimir(muestras[2], True))} B → con dicc {len(a.comprimir(muestras[2]))} B")
    print("✅ Fractal-4 v2: ida y vuelta exacta, diccionario equivocado detectado, daño detectado")
    print("FRACTAL4_OK")


if __name__ == "__main__":
    if "--prueba" in sys.argv:
        resto = [x for x in sys.argv[1:] if not x.startswith("--")]
        _autoprueba(resto[0] if resto else None)
    else:
        print(__doc__)
