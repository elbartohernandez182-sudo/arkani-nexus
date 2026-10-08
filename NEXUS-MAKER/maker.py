#!/usr/bin/env python3
"""
maker.py — NEXUS-MAKER v1 · editor de video ligero (estilo Movie Maker) con ffmpeg
==================================================================================
Hace lo que más se usa, sin GPU y en segundos:
  presentacion  fotos → video con transiciones, música y título
  unir          varios videos en uno (iguala tamaño y audio)
  cortar        recorta un tramo (inicio → fin)
  titulo        pone texto encima del video
  musica        agrega o reemplaza la música

Ejemplos:
  python3 maker.py presentacion salida.mp4 foto1.png foto2.jpg foto3.png --seg 4 --musica cancion.mp3 --titulo "Dickman Corporation"
  python3 maker.py unir final.mp4 clip1.mp4 clip2.mp4
  python3 maker.py cortar corto.mp4 largo.mp4 --inicio 00:00:05 --fin 00:00:20
  python3 maker.py titulo con_titulo.mp4 video.mp4 --texto "NEXUS-RAD" --desde 0 --dur 4
  python3 maker.py musica con_musica.mp4 video.mp4 --audio fondo.mp3 --volumen 0.6
  python3 maker.py --servidor          # página web en el puerto 8098
"""
import os
import sys
import json
import shutil
import argparse
import tempfile
import datetime
import subprocess
from pathlib import Path

BASE    = Path(os.environ.get("MAKER_BASE", "/opt/arkani/NEXUS/NEXUS-MAKER"))
MEDIOS  = BASE / "medios"
SALIDA  = BASE / "salida"
ARTE    = Path(os.environ.get("ARTE_SALIDA", "/opt/arkani/NEXUS/NEXUS-ARTE/salida"))
PUERTO  = int(os.environ.get("MAKER_PUERTO", "8098"))
FUENTE  = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FPS     = 30
EXT_IMG = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
EXT_VID = {".mp4", ".mov", ".mkv", ".webm", ".avi"}
EXT_AUD = {".mp3", ".wav", ".ogg", ".m4a", ".flac"}


def _ffmpeg(args, quiet=True):
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error" if quiet else "info"] + [str(a) for a in args]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("ffmpeg falló:\n" + r.stderr[-1500:])


def duracion(ruta) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                        "-of", "default=nw=1:nk=1", str(ruta)], capture_output=True, text=True)
    return float(r.stdout.strip() or 0)


def tiene_audio(ruta) -> bool:
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries",
                        "stream=index", "-of", "csv=p=0", str(ruta)], capture_output=True, text=True)
    return bool(r.stdout.strip())


def _encuadre(w, h):
    return (f"scale={w}:{h}:force_original_aspect_ratio=decrease,"
            f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1,fps={FPS},format=yuv420p")


def _texto_filtro(archivo_texto, desde=0.0, dur=None, tam=64):
    enable = f":enable='between(t,{desde},{desde + dur})'" if dur else ""
    return (f"drawtext=fontfile={FUENTE}:textfile='{archivo_texto}':fontcolor=white:fontsize={tam}:"
            f"box=1:boxcolor=black@0.45:boxborderw=24:x=(w-text_w)/2:y=h-text_h-80{enable}")


def presentacion(salida, imagenes, seg=4.0, transicion=1.0, ancho=1920, alto=1080,
                 musica=None, titulo=None):
    imagenes = [Path(i) for i in imagenes]
    if not imagenes:
        raise ValueError("necesito al menos una imagen")
    n = len(imagenes)
    transicion = min(transicion, seg / 2) if n > 1 else 0
    args, filtros = [], []
    for img in imagenes:
        args += ["-loop", "1", "-t", seg, "-i", img]
    for k in range(n):
        filtros.append(f"[{k}:v]{_encuadre(ancho, alto)}[v{k}]")
    ultimo = "v0"
    for k in range(1, n):
        offset = round(k * (seg - transicion), 3)
        filtros.append(f"[{ultimo}][v{k}]xfade=transition=fade:duration={transicion}:offset={offset}[x{k}]")
        ultimo = f"x{k}"
    total = n * seg - (n - 1) * transicion
    tmp = None
    if titulo:
        tmp = tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8")
        tmp.write(titulo); tmp.close()
        filtros.append(f"[{ultimo}]{_texto_filtro(tmp.name, 0.3, min(4, total - 0.3))}[vt]")
        ultimo = "vt"
    mapa = ["-map", f"[{ultimo}]"]
    if musica:
        args += ["-i", musica]
        filtros.append(f"[{n}:a]atrim=0:{total},afade=t=out:st={max(0, total - 2)}:d=2[a]")
        mapa += ["-map", "[a]", "-c:a", "aac", "-b:a", "192k"]
    try:
        _ffmpeg(args + ["-filter_complex", ";".join(filtros)] + mapa +
                ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-t", total,
                 "-movflags", "+faststart", salida])
    finally:
        if tmp:
            os.unlink(tmp.name)
    return Path(salida)


def _normalizar(entrada, salida, ancho, alto):
    args = ["-i", entrada]
    if not tiene_audio(entrada):
        args += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
        mapa = ["-map", "0:v", "-map", "1:a", "-shortest"]
    else:
        mapa = ["-map", "0:v", "-map", "0:a"]
    _ffmpeg(args + ["-vf", _encuadre(ancho, alto)] + mapa +
            ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
             "-c:a", "aac", "-ar", "48000", "-ac", "2", salida])


def unir(salida, videos, ancho=1920, alto=1080):
    with tempfile.TemporaryDirectory() as d:
        lista = Path(d) / "lista.txt"
        partes = []
        for i, v in enumerate(videos):
            p = Path(d) / f"p{i:03d}.mp4"
            _normalizar(v, p, ancho, alto)
            partes.append(p)
        lista.write_text("".join(f"file '{p}'\n" for p in partes))
        _ffmpeg(["-f", "concat", "-safe", "0", "-i", lista, "-c", "copy", "-movflags", "+faststart", salida])
    return Path(salida)


def cortar(salida, video, inicio="0", fin=None):
    args = ["-ss", inicio, "-i", video]
    if fin:
        args += ["-to", _segundos(fin) - _segundos(inicio)]
    _ffmpeg(args + ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", salida])
    return Path(salida)


def titulo(salida, video, texto, desde=0.0, dur=4.0, tam=64):
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as t:
        t.write(texto)
    try:
        _ffmpeg(["-i", video, "-vf", _texto_filtro(t.name, desde, dur, tam),
                 "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "copy", salida])
    finally:
        os.unlink(t.name)
    return Path(salida)


def musica(salida, video, audio, volumen=0.7, mezclar=False):
    total = duracion(video)
    if mezclar and tiene_audio(video):
        filtro = (f"[1:a]volume={volumen},atrim=0:{total}[m];"
                  f"[0:a][m]amix=inputs=2:duration=first[a]")
    else:
        filtro = f"[1:a]volume={volumen},atrim=0:{total},afade=t=out:st={max(0, total - 2)}:d=2[a]"
    _ffmpeg(["-i", video, "-i", audio, "-filter_complex", filtro, "-map", "0:v", "-map", "[a]",
             "-c:v", "copy", "-c:a", "aac", "-shortest", salida])
    return Path(salida)


def _segundos(t) -> float:
    t = str(t)
    if ":" not in t:
        return float(t)
    s = 0.0
    for parte in t.split(":"):
        s = s * 60 + float(parte)
    return s


# ── Página web (puerto 8098) ─────────────────────────────────────
PAGINA = """<!doctype html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>NEXUS-MAKER</title>
<style>body{font-family:system-ui;background:#0b0f14;color:#e6edf3;max-width:900px;margin:auto;padding:16px}
.g{display:grid;grid-template-columns:repeat(auto-fill,minmax(140px,1fr));gap:10px}
.c{background:#11161d;border:1px solid #2d3a48;border-radius:8px;padding:6px;font-size:12px;word-break:break-all}
.c img{width:100%;border-radius:6px}input,select{background:#11161d;color:#e6edf3;border:1px solid #2d3a48;border-radius:6px;padding:6px}
button{background:#1f6feb;color:#fff;border:0;border-radius:8px;padding:10px 18px;cursor:pointer;margin:6px 0}
video{width:100%;margin-top:12px;border-radius:10px}#e{color:#8b98a5}</style></head><body>
<h2>🎬 NEXUS-MAKER</h2>
<p>Sube fotos, videos o música, o usa las imágenes de NEXUS-ARTE.</p>
<input type="file" id="up" multiple> <button onclick="subir()">Subir</button>
<h3>1 · Elige (en orden)</h3><div class="g" id="lista"></div>
<h3>2 · Ajustes</h3>
Segundos por foto <input id="seg" type="number" value="4" style="width:60px">
Título <input id="tit" placeholder="opcional">
Música <select id="mus"><option value="">sin música</option></select>
<br><button onclick="crear()">Crear video</button><div id="e"></div><div id="r"></div>
<script>
let orden=[];
async function cargar(){const j=await (await fetch('/api/medios')).json();
 const L=document.getElementById('lista');L.innerHTML='';const M=document.getElementById('mus');
 M.innerHTML='<option value="">sin música</option>';
 for(const m of j){ if(m.tipo==='audio'){M.innerHTML+=`<option>${m.ruta}</option>`;continue}
  const d=document.createElement('div');d.className='c';
  d.innerHTML=(m.tipo==='imagen'?`<img src="/archivo?r=${encodeURIComponent(m.ruta)}">`:'🎞 ')+m.nombre;
  d.onclick=()=>{const i=orden.indexOf(m.ruta);if(i<0){orden.push(m.ruta);d.style.borderColor='#1f6feb'}
   else{orden.splice(i,1);d.style.borderColor='#2d3a48'} d.title='posición '+(orden.indexOf(m.ruta)+1)};
  L.appendChild(d)}}
async function subir(){const f=document.getElementById('up').files;const fd=new FormData();
 for(const x of f)fd.append('f',x);await fetch('/api/subir',{method:'POST',body:fd});cargar()}
async function crear(){const e=document.getElementById('e');e.textContent='Creando…';
 const r=await (await fetch('/api/crear',{method:'POST',headers:{'Content-Type':'application/json'},
 body:JSON.stringify({medios:orden,seg:+document.getElementById('seg').value,
 titulo:document.getElementById('tit').value,musica:document.getElementById('mus').value})})).json();
 if(!r.ok){e.textContent='Error: '+r.error;return} e.textContent='Listo: '+r.archivo;
 document.getElementById('r').innerHTML=`<video controls src="/archivo?r=${encodeURIComponent(r.ruta)}"></video>`}
cargar();
</script></body></html>"""


def _tipo(p: Path):
    e = p.suffix.lower()
    return "imagen" if e in EXT_IMG else "video" if e in EXT_VID else "audio" if e in EXT_AUD else None


def _permitido(ruta: Path) -> bool:
    ruta = ruta.resolve()
    return any(str(ruta).startswith(str(b.resolve()) + os.sep) for b in (MEDIOS, SALIDA, ARTE))


def servidor():
    from flask import Flask, request, jsonify, send_file, abort
    from werkzeug.utils import secure_filename
    for d in (MEDIOS, SALIDA):
        d.mkdir(parents=True, exist_ok=True)
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 ** 3

    @app.get("/")
    def inicio():
        return PAGINA

    @app.get("/api/medios")
    def medios():
        out = []
        for carpeta in (MEDIOS, ARTE):
            if carpeta.exists():
                for p in sorted(carpeta.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
                    if p.is_file() and _tipo(p):
                        out.append({"ruta": str(p), "nombre": p.name, "tipo": _tipo(p)})
        return jsonify(out)

    @app.post("/api/subir")
    def subir():
        for f in request.files.getlist("f"):
            nombre = secure_filename(f.filename or "")
            if nombre and _tipo(Path(nombre)):
                f.save(MEDIOS / nombre)
        return jsonify(ok=True)

    @app.get("/archivo")
    def archivo():
        p = Path(request.args.get("r", ""))
        if not p.is_file() or not _permitido(p):
            abort(404)
        return send_file(p)

    @app.post("/api/crear")
    def crear():
        d = request.get_json(force=True) or {}
        rutas = [Path(r) for r in d.get("medios", [])]
        if not rutas or not all(r.is_file() and _permitido(r) for r in rutas):
            return jsonify(ok=False, error="elige al menos un archivo válido"), 400
        mus = Path(d["musica"]) if d.get("musica") else None
        if mus and not (mus.is_file() and _permitido(mus)):
            return jsonify(ok=False, error="música no válida"), 400
        salida = SALIDA / f"video_{datetime.datetime.now():%Y%m%d_%H%M%S}.mp4"
        try:
            if all(_tipo(r) == "imagen" for r in rutas):
                presentacion(salida, rutas, seg=float(d.get("seg", 4)), musica=mus,
                             titulo=d.get("titulo") or None)
            else:
                with tempfile.TemporaryDirectory() as tmp:
                    clips = []
                    for i, r in enumerate(rutas):
                        if _tipo(r) == "imagen":
                            c = Path(tmp) / f"img{i}.mp4"
                            presentacion(c, [r], seg=float(d.get("seg", 4)))
                            clips.append(c)
                        else:
                            clips.append(r)
                    base = Path(tmp) / "unido.mp4"
                    unir(base, clips)
                    if d.get("titulo"):
                        t2 = Path(tmp) / "titulo.mp4"; titulo(t2, base, d["titulo"]); base = t2
                    if mus:
                        musica(salida, base, mus, mezclar=True)
                    else:
                        shutil.copy(base, salida)
            return jsonify(ok=True, archivo=salida.name, ruta=str(salida))
        except Exception as e:
            return jsonify(ok=False, error=str(e)[-600:]), 400

    print(f"🎬 NEXUS-MAKER en http://0.0.0.0:{PUERTO}")
    app.run(host="0.0.0.0", port=PUERTO, threaded=False)


if __name__ == "__main__":
    if "--servidor" in sys.argv:
        servidor(); sys.exit()
    ap = argparse.ArgumentParser(description="NEXUS-MAKER — editor de video ligero")
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("presentacion"); p.add_argument("salida"); p.add_argument("imagenes", nargs="+")
    p.add_argument("--seg", type=float, default=4); p.add_argument("--musica"); p.add_argument("--titulo")
    p.add_argument("--vertical", action="store_true", help="1080x1920 para redes")
    p = sp.add_parser("unir"); p.add_argument("salida"); p.add_argument("videos", nargs="+")
    p = sp.add_parser("cortar"); p.add_argument("salida"); p.add_argument("video")
    p.add_argument("--inicio", default="0"); p.add_argument("--fin")
    p = sp.add_parser("titulo"); p.add_argument("salida"); p.add_argument("video"); p.add_argument("--texto", required=True)
    p.add_argument("--desde", type=float, default=0); p.add_argument("--dur", type=float, default=4)
    p = sp.add_parser("musica"); p.add_argument("salida"); p.add_argument("video"); p.add_argument("--audio", required=True)
    p.add_argument("--volumen", type=float, default=0.7); p.add_argument("--mezclar", action="store_true")
    a = ap.parse_args()
    try:
        if a.cmd == "presentacion":
            w, h = (1080, 1920) if a.vertical else (1920, 1080)
            r = presentacion(a.salida, a.imagenes, a.seg, ancho=w, alto=h, musica=a.musica, titulo=a.titulo)
        elif a.cmd == "unir":
            r = unir(a.salida, a.videos)
        elif a.cmd == "cortar":
            r = cortar(a.salida, a.video, a.inicio, a.fin)
        elif a.cmd == "titulo":
            r = titulo(a.salida, a.video, a.texto, a.desde, a.dur)
        else:
            r = musica(a.salida, a.video, a.audio, a.volumen, a.mezclar)
        print(f"✅ {r}  ({duracion(r):.1f} s)")
    except Exception as e:
        print(f"❌ {e}"); sys.exit(1)
