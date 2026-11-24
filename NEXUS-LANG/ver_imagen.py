#!/usr/bin/env python3
"""
ver_imagen.py — MedGemma ve imágenes (los ojos de Arkani)
=========================================================
Acepta PNG/JPG o un DICOM (.dcm). Usa medgemma-vision:4b (ya creado en Ollama).

⚠ Lo que dice MedGemma es un BORRADOR para el médico, nunca un diagnóstico.
  En la revisión del 30 sep repitió hallazgos en bucle y confundió planos;
  por eso: respuesta corta, penalización de repetición y aviso obligatorio.

Uso:
  python3 ver_imagen.py /tmp/corte.png
  python3 ver_imagen.py estudio.dcm "¿Qué secuencia y plano es? Describe vértebras y discos."
"""
import os
import re
import sys
import base64
import tempfile
from pathlib import Path

import requests

OLLAMA = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
MODELO = os.environ.get("ARKANI_VISION", "medgemma-vision:4b")
AVISO = "\n\n⚠ Borrador generado por MedGemma: requiere validación del médico radiólogo."
PREGUNTA = ("Describe en español, en máximo 8 viñetas sin repetir: modalidad, plano, región "
            "anatómica y hallazgos visibles. Si algo no se puede afirmar con una sola imagen, dilo.")


def _dicom_a_png(ruta: Path) -> Path:
    import numpy as np
    import pydicom
    from pydicom.pixels import apply_voi_lut
    from PIL import Image
    ds = pydicom.dcmread(str(ruta))
    img = apply_voi_lut(ds.pixel_array, ds).astype(float)
    if img.ndim == 3 and img.shape[-1] not in (3, 4):
        img = img[img.shape[0] // 2]
    img = (255 * (img - img.min()) / (img.max() - img.min() + 1e-6)).astype(np.uint8)
    if str(ds.get("PhotometricInterpretation", "")).upper() == "MONOCHROME1":
        img = 255 - img
    salida = Path(tempfile.gettempdir()) / f"medgemma_{ruta.stem}.png"
    Image.fromarray(img).save(salida)
    return salida


def _limpiar(texto: str) -> str:
    texto = re.sub(r"<think>.*?</think>|^thought\n.*?(?=\n\S)", "", texto, flags=re.S)
    vistas, lineas = set(), []
    for l in texto.splitlines():           # corta los bucles de MedGemma
        clave = re.sub(r"\W+", "", l.lower())
        if clave and clave in vistas:
            continue
        vistas.add(clave)
        lineas.append(l)
    return "\n".join(lineas).strip()


def ver_imagen_medica(ruta: str, pregunta: str = "") -> str:
    """Describe una imagen médica (PNG, JPG o DICOM) con MedGemma. Devuelve un borrador
    que el médico debe validar. Úsala cuando el usuario pida analizar una imagen o estudio.

    Args:
        ruta (str): ruta del archivo de imagen o DICOM en el servidor
        pregunta (str): qué se quiere saber de la imagen (opcional)
    """
    p = Path(ruta).expanduser()
    if not p.is_file():
        return f"No encontré la imagen: {ruta}"
    try:
        if p.suffix.lower() in (".dcm", ".dicom") or p.suffix == "":
            p = _dicom_a_png(p)
    except Exception as e:
        return f"No pude leer el DICOM ({e}). ¿Está pydicom instalado en este entorno?"
    img = base64.b64encode(p.read_bytes()).decode()
    try:
        r = requests.post(f"{OLLAMA}/api/generate", timeout=300, json={
            "model": MODELO, "prompt": pregunta or PREGUNTA, "images": [img], "stream": False,
            "options": {"temperature": 0.2, "num_predict": 450, "repeat_penalty": 1.25}})
        r.raise_for_status()
    except Exception as e:
        return f"MedGemma no respondió ({e}). Revisa: ollama list | grep medgemma"
    return _limpiar(r.json().get("response", "")) + AVISO


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__); sys.exit(1)
    print(ver_imagen_medica(sys.argv[1], " ".join(sys.argv[2:])))
