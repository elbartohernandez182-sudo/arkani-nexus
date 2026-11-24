#!/usr/bin/env python3
"""
arkani_estudio.py — las "manos" visuales de Arkani (las registra arkani_habilidades.py)
=====================================================================================
  generar_imagen     → NEXUS-ARTE (SDXL, puerto 8096). Espera el resultado (~1-2 min).
  editar_imagen      → NEXUS-VISUAL (Qwen-Image-Edit, 8102). Deja el trabajo EN COLA y avisa.
  crear_video        → NEXUS-VISUAL (Wan 2.2, 8102). Deja el trabajo EN COLA y avisa.
  ver_imagen_medica  → MedGemma (ver_imagen.py). Siempre BORRADOR para el médico.

Reglas: no usa la GPU si hay un entrenamiento de alpha corriendo; no edita imágenes clínicas
(DICOM) porque sería alterar un registro médico; si un módulo no está instalado lo dice.
Prueba:  python3 arkani_estudio.py
"""
import importlib.util
import json
import os
import sys
from pathlib import Path

import requests

NEXUS = Path(os.environ.get("ARKANI_DIR", "/opt/arkani/NEXUS"))
ARTE_URL = os.environ.get("ARTE_URL", "http://127.0.0.1:8096")
VISUAL_DIR = NEXUS / "NEXUS-VISUAL"
LANG_DIR = Path(__file__).resolve().parent
CLINICAS = (".dcm", ".dicom", ".nxf")


def _entrenando() -> str:
    """Nombre del proceso de entrenamiento activo, o ''."""
    for p in Path("/proc").glob("[0-9]*/cmdline"):
        try:
            c = p.read_bytes().replace(b"\0", b" ").decode(errors="ignore")
        except OSError:
            continue
        for marca in ("entrenar_alpha", "evolucionar.sh"):
            if marca in c and "grep" not in c:
                return marca
    return ""


def _ocupado() -> str:
    e = _entrenando()
    return (f"No puedo usar la GPU ahora: hay un entrenamiento en curso ({e}). "
            "Lo hago cuando termine; tú decides.") if e else ""


def _visual():
    f = VISUAL_DIR / "herramienta_visual.py"
    if not f.exists():
        return None
    spec = importlib.util.spec_from_file_location("herramienta_visual", f)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _ruta(texto: str) -> Path:
    return Path(os.path.expanduser(str(texto).strip().strip('"\'')))


def generar_imagen(descripcion: str, vertical: bool = False) -> str:
    """Crea una imagen NUEVA a partir de una descripcion con NEXUS-ARTE (SDXL, local en la GPU).
    Usala cuando pidan dibujar, crear, generar o hacer una imagen, ilustracion, logo o portada.

    Args:
        descripcion: que dibujar, en espanol, con estilo y detalles
        vertical: true si la quieren vertical (formato para redes sociales)
    """
    if (msg := _ocupado()):
        return msg
    ancho, alto = (832, 1216) if vertical else (1024, 1024)
    try:
        r = requests.post(f"{ARTE_URL}/api/generar", timeout=600,
                          json={"descripcion": descripcion, "ancho": ancho, "alto": alto})
        d = r.json()
    except requests.ConnectionError:
        return "NEXUS-ARTE no responde (puerto 8096). Revisa con: arkani estado"
    except Exception as e:
        return f"NEXUS-ARTE fallo: {e}"
    if not d.get("ok"):
        return f"NEXUS-ARTE no genero la imagen: {d.get('error', 'sin detalle')}"
    return (f"Imagen lista: NEXUS-ARTE/salida/{d['archivo']} (se ve en la pestaña ARTE). "
            f"Prompt usado: {d.get('prompt', '')[:200]}. Generado por IA local.")


def editar_imagen(imagen: str, instruccion: str) -> str:
    """Edita una imagen que YA existe en el servidor (cambiar fondo, quitar o agregar objetos,
    cambiar estilo, poner texto) con NEXUS-VISUAL. No sirve para imagenes clinicas.

    Args:
        imagen: ruta de la imagen en el servidor
        instruccion: que cambiar, en espanol
    """
    ruta = _ruta(imagen)
    if ruta.suffix.lower() in CLINICAS:
        return ("No edito imagenes clinicas (DICOM): seria alterar un registro medico. "
                "Para describirla uso ver_imagen_medica.")
    if not ruta.is_file():
        return f"No encuentro la imagen {ruta} en el servidor. Subela primero y dime la ruta."
    if (msg := _ocupado()):
        return msg
    hv = _visual()
    if hv is None:
        return "NEXUS-VISUAL aun no esta instalado en este servidor (falta instalar_visual.sh)."
    try:
        r = hv._post("/api/editar", {"instruccion": instruccion, "traducir": "1"}, {"imagen": str(ruta)})
    except Exception as e:
        return f"NEXUS-VISUAL no responde (puerto 8102): {e}"
    if "id" not in r:
        return f"NEXUS-VISUAL rechazo el trabajo: {r.get('error', r)}"
    return (f"Trabajo de edicion #{r['id']} en cola en NEXUS-VISUAL (tarda ~1-3 min). "
            "El resultado aparece en la galeria de la pestaña VISUAL.")


def crear_video(descripcion: str, imagen: str = "", segundos: int = 2, vertical: bool = False) -> str:
    """Crea un video corto (1 a 5 segundos) desde una descripcion, o anima una imagen existente,
    con NEXUS-VISUAL (Wan 2.2, local). Para unir fotos o videos ya hechos NO es esta herramienta.

    Args:
        descripcion: que pasa en el video, en espanol
        imagen: ruta opcional de una imagen del servidor para animarla
        segundos: duracion de 1 a 5 (empieza con 2)
        vertical: true para formato vertical
    """
    if imagen:
        ruta = _ruta(imagen)
        if ruta.suffix.lower() in CLINICAS:
            return "No animo imagenes clinicas (DICOM)."
        if not ruta.is_file():
            return f"No encuentro la imagen {ruta} en el servidor."
    if (msg := _ocupado()):
        return msg
    hv = _visual()
    if hv is None:
        return "NEXUS-VISUAL aun no esta instalado en este servidor (falta instalar_visual.sh)."
    seg = max(1, min(5, int(segundos or 2)))
    campos = {"descripcion": descripcion, "segundos": str(seg), "calidad": "rapida",
              "vertical": "1" if vertical else "0", "traducir": "1"}
    try:
        r = hv._post("/api/video", campos, {"imagen": str(_ruta(imagen))} if imagen else {})
    except Exception as e:
        return f"NEXUS-VISUAL no responde (puerto 8102): {e}"
    if "id" not in r:
        return f"NEXUS-VISUAL rechazo el trabajo: {r.get('error', r)}"
    return (f"Video #{r['id']} de {seg} s en cola en NEXUS-VISUAL (calidad rapida; tarda ~5-15 min). "
            "Aparece en la galeria de la pestaña VISUAL.")


def ver_imagen_medica(ruta: str, pregunta: str = "") -> str:
    """Describe una imagen medica (PNG, JPG o DICOM) con MedGemma como BORRADOR para el medico
    radiologo; nunca es un diagnostico.

    Args:
        ruta: ruta de la imagen o del archivo DICOM en el servidor
        pregunta: que se quiere saber de la imagen (opcional)
    """
    r = _ruta(ruta)
    if not r.is_file():
        return f"No encuentro {r} en el servidor."
    if (msg := _ocupado()):
        return msg
    try:
        sys.path.insert(0, str(LANG_DIR))
        from ver_imagen import ver_imagen_medica as _ver
    except Exception as e:
        return f"MedGemma no esta conectado (falta ver_imagen.py): {e}"
    return str(_ver(str(r), pregunta))


# tiempo maximo de cada una (lo lee ejecutar() en arkani_habilidades)
generar_imagen._arkani_timeout = 660
ver_imagen_medica._arkani_timeout = 330
editar_imagen._arkani_timeout = 90
crear_video._arkani_timeout = 90

HERRAMIENTAS_ESTUDIO = {f.__name__: f for f in (generar_imagen, editar_imagen, crear_video, ver_imagen_medica)}

if __name__ == "__main__":
    print("Entrenamiento activo:", _entrenando() or "no")
    print("NEXUS-VISUAL instalado:", (VISUAL_DIR / "herramienta_visual.py").exists())
    print("MedGemma (ver_imagen.py):", (LANG_DIR / "ver_imagen.py").exists())
    try:
        print("NEXUS-ARTE:", requests.get(f"{ARTE_URL}/api/estado", timeout=5).status_code)
    except Exception as e:
        print("NEXUS-ARTE: no responde", e)
    print("ESTUDIO_OK")
