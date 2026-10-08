#!/usr/bin/env python3
"""
registrar_modulos.py — agrega NEXUS-ARTE, MAKER y FUNCIONES a NEXUS-LANG/modulos.json
Imita la forma exacta de las entradas que ya existen (no inventa el formato).

  python3 registrar_modulos.py            # PRUEBA: muestra cómo quedaría, no cambia nada
  python3 registrar_modulos.py --aplicar  # respalda y escribe
"""
import copy
import re
import json
import shutil
import sys
from pathlib import Path

RUTA = Path("/opt/arkani/NEXUS/NEXUS-LANG/modulos.json")
NUEVOS = [
    {"nombre": "NEXUS-BUSINESS", "clave": "business", "puerto": None, "icono": "💼",
     "descripcion": "Fase 11 · negocio"},
    {"nombre": "NEXUS-HOME", "clave": "home", "puerto": None, "icono": "🏠",
     "descripcion": "Fase 10 · hogar"},
    {"nombre": "NEXUS-AGENT", "clave": "agent", "puerto": None, "icono": "🛰️",
     "descripcion": "Fase 9 · Telegram, voz, Centinela"},
    {"nombre": "NEXUS-ARTE", "clave": "arte", "puerto": 8096, "icono": "🎨",
     "descripcion": "Arkani crea imágenes (SDXL)"},
    {"nombre": "NEXUS-FUNCIONES", "clave": "funciones", "puerto": 8097, "icono": "➕",
     "descripcion": "Agregar función: código propio probado en sandbox"},
    {"nombre": "NEXUS-MAKER", "clave": "maker", "puerto": 8098, "icono": "🎬",
     "descripcion": "Editor de video ligero: fotos, clips, música y títulos"},
]
SINONIMOS = {"clave": ["clave", "key", "slug"],
             "nombre": ["nombre", "name", "titulo", "title", "id"],
             "puerto": ["puerto", "port"],
             "descripcion": ["descripcion", "desc", "description"],
             "icono": ["icono", "icon", "emoji"]}


def adaptar(plantilla, nuevo):
    e = copy.deepcopy(plantilla) if isinstance(plantilla, dict) else {}
    for campo, alias in SINONIMOS.items():
        clave = next((a for a in alias if a in e), None)
        if clave:
            e[clave] = nuevo[campo]
    for k, v in list(e.items()):
        if isinstance(v, str) and k.lower() in ("url", "enlace", "link"):
            e[k] = (re.sub(r":\d+", f":{nuevo['puerto']}", v, count=1)
                    if nuevo["puerto"] and re.search(r":\d+", v) else ("" if not nuevo["puerto"] else v))
    return e


if not RUTA.exists():
    sys.exit(f"No existe {RUTA}. Manda a Claude: ls /opt/arkani/NEXUS/NEXUS-LANG/*.json")
datos = json.loads(RUTA.read_text(encoding="utf-8"))
print("Forma actual:", type(datos).__name__)
print(json.dumps(datos, ensure_ascii=False, indent=2)[:1500], "\n…")

if isinstance(datos, list):
    nombres = {json.dumps(x, ensure_ascii=False) for x in datos}
    plantilla = datos[0] if datos else {}
    for n in NUEVOS:
        if not any(n["nombre"] in s for s in nombres):
            datos.append(adaptar(plantilla, n))
elif isinstance(datos, dict):
    # puede ser {"NEXUS-OFFICE": {...}} o {"modulos": [...]}
    lista = next((v for v in datos.values() if isinstance(v, list)), None)
    if lista is not None:
        plantilla = lista[0] if lista else {}
        for n in NUEVOS:
            if not any(n["nombre"] in json.dumps(x, ensure_ascii=False) for x in lista):
                lista.append(adaptar(plantilla, n))
    else:
        plantilla = next(iter(datos.values()), {})
        por_clave = all(k == k.lower() and not k.startswith("nexus") for k in datos)
        for n in NUEVOS:
            llave = n["clave"] if por_clave else n["nombre"]
            if llave not in datos:
                if isinstance(plantilla, (int, str)):
                    if not n["puerto"]:
                        continue
                    datos[llave] = n["puerto"] if isinstance(plantilla, int) else str(n["puerto"])
                else:
                    datos[llave] = adaptar(plantilla, n)

print("\n══ Quedaría así ══")
print(json.dumps(datos, ensure_ascii=False, indent=2))
if "--aplicar" in sys.argv:
    shutil.copy(RUTA, RUTA.with_suffix(".json.antes_arte"))
    RUTA.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n✅ Escrito (respaldo: {RUTA.with_suffix('.json.antes_arte')})")
else:
    print("\n(prueba: nada cambió. Si se ve bien, repite con --aplicar)")
