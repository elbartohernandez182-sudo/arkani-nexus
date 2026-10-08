#!/usr/bin/env python3
"""
arte.py — NEXUS-ARTE v1 · Arkani crea imágenes (SDXL vía ComfyUI)
==================================================================
Flujo:  descripción en español
          → Arkani la traduce a un prompt en inglés (los modelos de imagen lo entienden mejor)
          → se libera la GPU (Ollama suelta sus modelos)
          → ComfyUI genera la imagen con SDXL
          → ComfyUI suelta la VRAM para que Arkani vuelva a pensar rápido

Uso:
  python3 arte.py "un faro al atardecer estilo acuarela"
  python3 arte.py "logo minimalista de un cerebro fractal" --ancho 1024 --alto 1024 --pasos 30
  python3 arte.py --estado               # ¿ComfyUI y Ollama responden?
  python3 arte.py --probar-flujo "gato"  # imprime el flujo sin generar (prueba en seco)
  python3 arte.py --servidor             # página web en el puerto 8096

Desde otro módulo (habilidad de Arkani):
  from arte import generar
  ruta = generar("radiografía de tórax estilizada para una portada")
"""
import os
import re
import sys
import json
import time
import uuid
import argparse
import datetime
from pathlib import Path

import requests

COMFY   = os.environ.get("COMFY_URL", "http://127.0.0.1:8188").rstrip("/")
OLLAMA  = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
TRADUCTOR = os.environ.get("ARTE_TRADUCTOR", "arkani:latest")
CHECKPOINT = os.environ.get("ARTE_CHECKPOINT", "sd_xl_base_1.0.safetensors")
BASE    = Path(os.environ.get("ARTE_BASE", "/opt/arkani/NEXUS/NEXUS-ARTE"))
SALIDA  = BASE / "salida"
PUERTO  = int(os.environ.get("ARTE_PUERTO", "8096"))

NEGATIVO = ("blurry, low quality, lowres, deformed, bad anatomy, extra fingers, "
            "watermark, signature, text artifacts, jpeg artifacts")

# Filtro mínimo: NEXUS-ARTE no genera contenido sexual de menores ni con personas reales.
_PROHIBIDO = re.compile(
    r"(ni[ñn]a|ni[ñn]o|menor|beb[eé]|child|kid|minor|underage|teen).{0,40}"
    r"(desnud|sexual|er[oó]tic|nude|naked|sexy|lencer)|"
    r"(desnud|sexual|er[oó]tic|nude|naked|sexy|lencer).{0,40}"
    r"(ni[ñn]a|ni[ñn]o|menor|beb[eé]|child|kid|minor|underage|teen)", re.I)


def _log(msg):
    print(f"[{datetime.datetime.now():%H:%M:%S}] {msg}", flush=True)


# ── GPU compartida ───────────────────────────────────────────────
def liberar_ollama():
    """Pide a Ollama que suelte de la VRAM todos los modelos cargados."""
    try:
        modelos = requests.get(f"{OLLAMA}/api/ps", timeout=5).json().get("models", [])
    except Exception:
        return
    for m in modelos:
        nombre = m.get("name") or m.get("model")
        try:
            requests.post(f"{OLLAMA}/api/generate",
                          json={"model": nombre, "keep_alive": 0}, timeout=30)
            _log(f"💤 Ollama soltó {nombre}")
        except Exception:
            pass


def liberar_comfy():
    """Pide a ComfyUI que descargue SDXL de la VRAM al terminar."""
    try:
        requests.post(f"{COMFY}/free",
                      json={"unload_models": True, "free_memory": True}, timeout=15)
    except Exception:
        pass


# ── Traducción con Arkani ────────────────────────────────────────
def traducir(descripcion: str) -> str:
    instr = ("Convierte esta descripción en un prompt en inglés para un generador de "
             "imágenes (SDXL). Agrega detalles visuales útiles (estilo, luz, composición). "
             "Responde SOLO con el prompt, una línea, sin comillas ni explicación.\n\n"
             f"Descripción: {descripcion}")
    try:
        r = requests.post(f"{OLLAMA}/api/generate", timeout=180, json={
            "model": TRADUCTOR, "prompt": instr, "stream": False, "keep_alive": 0,
            "options": {"temperature": 0.4, "num_predict": 120}})
        r.raise_for_status()
        texto = re.sub(r"<think>.*?</think>", "", r.json().get("response", ""), flags=re.S)
        texto = texto.strip().strip('"').splitlines()[0].strip() if texto.strip() else ""
        if len(texto) >= 8:
            return texto
    except Exception as e:
        _log(f"⚠ No pude traducir con {TRADUCTOR} ({e}); uso el texto original")
    return descripcion


# ── Flujo SDXL en formato API de ComfyUI ─────────────────────────
def flujo_sdxl(positivo, negativo=NEGATIVO, ancho=1024, alto=1024,
               pasos=30, cfg=6.5, semilla=None, prefijo="arkani"):
    semilla = semilla if semilla is not None else int.from_bytes(os.urandom(4), "big")
    return {
        "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": CHECKPOINT}},
        "6": {"class_type": "CLIPTextEncode", "inputs": {"text": positivo, "clip": ["4", 1]}},
        "7": {"class_type": "CLIPTextEncode", "inputs": {"text": negativo, "clip": ["4", 1]}},
        "5": {"class_type": "EmptyLatentImage",
              "inputs": {"width": ancho, "height": alto, "batch_size": 1}},
        "3": {"class_type": "KSampler", "inputs": {
            "seed": semilla, "steps": pasos, "cfg": cfg,
            "sampler_name": "dpmpp_2m", "scheduler": "karras", "denoise": 1.0,
            "model": ["4", 0], "positive": ["6", 0], "negative": ["7", 0],
            "latent_image": ["5", 0]}},
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
        "9": {"class_type": "SaveImage", "inputs": {"images": ["8", 0], "filename_prefix": prefijo}},
    }


def estado() -> dict:
    est = {}
    try:
        s = requests.get(f"{COMFY}/system_stats", timeout=5).json()
        dev = (s.get("devices") or [{}])[0]
        est["comfyui"] = f"OK · {dev.get('name','?')} · VRAM libre {dev.get('vram_free',0)/1e9:.1f} GB"
    except Exception as e:
        est["comfyui"] = f"NO RESPONDE ({e.__class__.__name__}) — ¿corriste arrancar_arte.sh?"
    try:
        ms = requests.get(f"{OLLAMA}/api/ps", timeout=5).json().get("models", [])
        est["ollama"] = "OK · cargados: " + (", ".join(m.get("name", "?") for m in ms) or "ninguno")
    except Exception:
        est["ollama"] = "NO RESPONDE"
    est["checkpoint"] = CHECKPOINT
    return est


def generar(descripcion: str, ancho=1024, alto=1024, pasos=30, cfg=6.5,
            semilla=None, traducir_prompt=True, limite_s=900) -> Path:
    """Genera una imagen y devuelve la ruta del PNG en NEXUS-ARTE/salida."""
    if _PROHIBIDO.search(descripcion):
        raise ValueError("NEXUS-ARTE no genera ese tipo de contenido.")
    if not (256 <= ancho <= 1536 and 256 <= alto <= 1536):
        raise ValueError("ancho y alto deben estar entre 256 y 1536 (16 GB de VRAM)")
    ancho, alto = ancho // 8 * 8, alto // 8 * 8

    prompt = traducir(descripcion) if traducir_prompt else descripcion
    _log(f"🎨 Prompt: {prompt}")
    liberar_ollama()

    flujo = flujo_sdxl(prompt, ancho=ancho, alto=alto, pasos=pasos, cfg=cfg, semilla=semilla)
    cliente = str(uuid.uuid4())
    r = requests.post(f"{COMFY}/prompt", json={"prompt": flujo, "client_id": cliente}, timeout=30)
    if r.status_code != 200:
        raise RuntimeError(f"ComfyUI rechazó el flujo: {r.text[:500]}")
    pid = r.json()["prompt_id"]
    _log(f"⏳ En cola ({pid[:8]})…")

    t0 = time.time()
    try:
        while time.time() - t0 < limite_s:
            h = requests.get(f"{COMFY}/history/{pid}", timeout=10).json()
            if pid in h:
                info = h[pid]
                st = info.get("status", {})
                if st.get("status_str") == "error":
                    raise RuntimeError(f"ComfyUI falló: {json.dumps(st.get('messages',''))[:800]}")
                for salida in info.get("outputs", {}).values():
                    for img in salida.get("images", []):
                        datos = requests.get(f"{COMFY}/view", timeout=60, params={
                            "filename": img["filename"], "subfolder": img.get("subfolder", ""),
                            "type": img.get("type", "output")}).content
                        SALIDA.mkdir(parents=True, exist_ok=True)
                        ruta = SALIDA / f"{datetime.datetime.now():%Y%m%d_%H%M%S}_{pid[:6]}.png"
                        ruta.write_bytes(datos)
                        (ruta.with_suffix(".json")).write_text(json.dumps({
                            "descripcion": descripcion, "prompt": prompt, "ancho": ancho,
                            "alto": alto, "pasos": pasos, "cfg": cfg,
                            "semilla": flujo["3"]["inputs"]["seed"], "checkpoint": CHECKPOINT,
                            "segundos": round(time.time() - t0, 1)}, ensure_ascii=False, indent=2))
                        _log(f"✅ Lista en {time.time()-t0:.0f}s: {ruta}")
                        return ruta
            time.sleep(2)
        raise TimeoutError(f"La imagen tardó más de {limite_s}s")
    finally:
        liberar_comfy()


# ── Servidor web mínimo (puerto 8096) ────────────────────────────
PAGINA = """<!doctype html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>NEXUS-ARTE</title>
<style>body{font-family:system-ui;background:#0b0f14;color:#e6edf3;max-width:820px;margin:auto;padding:16px}
textarea{width:100%;height:90px;background:#11161d;color:#e6edf3;border:1px solid #2d3a48;border-radius:8px;padding:8px}
button{background:#1f6feb;color:#fff;border:0;border-radius:8px;padding:10px 18px;margin-top:8px;cursor:pointer}
img{max-width:100%;border-radius:10px;margin-top:14px}#e{color:#8b98a5;margin-top:8px}</style></head>
<body><h2>🎨 NEXUS-ARTE</h2><textarea id="d" placeholder="Describe la imagen en español…"></textarea>
<div><label>Formato <select id="f"><option value="1024x1024">Cuadrado</option>
<option value="1216x832">Horizontal</option><option value="832x1216">Vertical</option></select></label></div>
<button onclick="g()">Crear imagen</button><div id="e"></div><div id="r"></div>
<script>async function g(){const e=document.getElementById('e');e.textContent='Generando… (30-90 s)';
const [w,h]=document.getElementById('f').value.split('x');
const r=await fetch('/api/generar',{method:'POST',headers:{'Content-Type':'application/json'},
body:JSON.stringify({descripcion:document.getElementById('d').value,ancho:+w,alto:+h})});
const j=await r.json(); if(!j.ok){e.textContent='Error: '+j.error;return}
e.textContent='Prompt: '+j.prompt; document.getElementById('r').innerHTML='<img src="/img/'+j.archivo+'">'}</script>
</body></html>"""


def servidor():
    from flask import Flask, request, jsonify, send_from_directory
    app = Flask(__name__)

    @app.get("/")
    def inicio():
        return PAGINA

    @app.post("/api/generar")
    def api_generar():
        d = request.get_json(force=True) or {}
        try:
            ruta = generar(str(d.get("descripcion", "")).strip(),
                           ancho=int(d.get("ancho", 1024)), alto=int(d.get("alto", 1024)))
            meta = json.loads(ruta.with_suffix(".json").read_text())
            return jsonify(ok=True, archivo=ruta.name, prompt=meta["prompt"])
        except Exception as e:
            return jsonify(ok=False, error=str(e)), 400

    @app.get("/api/estado")
    def api_estado():
        return jsonify(estado())

    @app.get("/img/<path:nombre>")
    def img(nombre):
        return send_from_directory(SALIDA, nombre)

    _log(f"🌐 NEXUS-ARTE en http://0.0.0.0:{PUERTO}")
    app.run(host="0.0.0.0", port=PUERTO, threaded=False)  # una imagen a la vez: la GPU es una


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="NEXUS-ARTE — imágenes con SDXL vía ComfyUI")
    ap.add_argument("descripcion", nargs="?")
    ap.add_argument("--ancho", type=int, default=1024)
    ap.add_argument("--alto", type=int, default=1024)
    ap.add_argument("--pasos", type=int, default=30)
    ap.add_argument("--cfg", type=float, default=6.5)
    ap.add_argument("--semilla", type=int)
    ap.add_argument("--sin-traducir", action="store_true")
    ap.add_argument("--estado", action="store_true")
    ap.add_argument("--probar-flujo", action="store_true")
    ap.add_argument("--servidor", action="store_true")
    a = ap.parse_args()

    if a.estado:
        for k, v in estado().items():
            print(f"{k:11} {v}")
    elif a.servidor:
        servidor()
    elif a.probar_flujo:
        print(json.dumps(flujo_sdxl(a.descripcion or "test", semilla=1979), indent=2))
    elif a.descripcion:
        try:
            print(generar(a.descripcion, a.ancho, a.alto, a.pasos, a.cfg, a.semilla,
                          traducir_prompt=not a.sin_traducir))
        except Exception as e:
            print(f"❌ {e}")
            sys.exit(1)
    else:
        ap.print_help()
