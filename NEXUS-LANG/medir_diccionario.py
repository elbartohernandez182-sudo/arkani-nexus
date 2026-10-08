#!/usr/bin/env python3
"""
Fractal-4 · Fase B (medición) — ¿cuánto ahorra un DICCIONARIO zstd entrenado con mensajes de Arkani?
Compara, mensaje por mensaje (como viajarían entre nodos M2M):
   sin comprimir  ·  zstd normal  ·  zstd + diccionario "Arkani"
El diccionario se entrena con el 90% de los mensajes y se prueba con el 10% que NUNCA vio (medición honesta).
Uso:  python3 medir_diccionario.py            (usa memoria_fractal/destilacion/*.jsonl)
      python3 medir_diccionario.py --guardar  (además guarda el diccionario en memoria_fractal/m2m/arkani_v1.dict)
"""
import sys
import json
import glob
import random
from pathlib import Path
import zstandard as zstd

D = Path("/opt/arkani/NEXUS/memoria_fractal")
msgs = []
for f in glob.glob(str(D / "destilacion" / "*.jsonl")):
    for l in open(f, encoding="utf-8", errors="ignore"):
        try:
            x = json.loads(l)
        except Exception:
            continue
        m = json.dumps({"tipo": "leccion", "p": x.get("instruction", ""), "r": x.get("output", "")}, ensure_ascii=False)
        if 40 < len(m) < 20000:
            msgs.append(m.encode("utf-8"))
if len(msgs) < 200:
    sys.exit("Muy pocos mensajes para medir.")
random.seed(0); random.shuffle(msgs)
corte = int(len(msgs) * 0.9)
entreno, prueba = msgs[:corte], msgs[corte:]
dic = zstd.train_dictionary(112_640, entreno)
normal = zstd.ZstdCompressor(level=6)
condic = zstd.ZstdCompressor(level=6, dict_data=dic)


def medir(lista):
    plano = sum(len(m) for m in lista)
    a = sum(len(normal.compress(m)) for m in lista)
    b = sum(len(condic.compress(m)) for m in lista)
    return plano, a, b


print(f"Mensajes: {len(msgs):,} (entrena {len(entreno):,} · prueba {len(prueba):,}) · diccionario {len(dic.as_bytes()) // 1024} KB\n")
for nombre, filtro in (("todos", lambda m: True), ("cortos (<500 B)", lambda m: len(m) < 500),
                       ("medianos (500-3000 B)", lambda m: 500 <= len(m) < 3000), ("largos (>3000 B)", lambda m: len(m) >= 3000)):
    sub = [m for m in prueba if filtro(m)]
    if not sub:
        continue
    p, a, b = medir(sub)
    print(f"{nombre:24} n={len(sub):5}  plano {p / 1024:8.1f} KB → zstd {100 * (1 - a / p):5.1f}% menos → "
          f"zstd+dicc {100 * (1 - b / p):5.1f}% menos")
# verificación: lo comprimido se recupera idéntico
dz = zstd.ZstdDecompressor(dict_data=dic)
assert all(dz.decompress(condic.compress(m)) == m for m in prueba[:200])
print("\n✅ Verificado: los mensajes se recuperan bit a bit.")
if "--guardar" in sys.argv:
    (D / "m2m").mkdir(exist_ok=True)
    (D / "m2m" / "arkani_v1.dict").write_bytes(dic.as_bytes())
    print("💾 Diccionario guardado: memoria_fractal/m2m/arkani_v1.dict (versión 1)")
