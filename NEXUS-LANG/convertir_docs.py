#!/usr/bin/env python3
"""
Convierte documentación (HTML, PDF, Markdown, código C# .cs) a texto para la digestión fractal.
Uso:  python3 convertir_docs.py <carpeta_origen> <tema>      → /opt/arkani/NEXUS/biblioteca/<tema>/
Ej.:  python3 convertir_docs.py ~/Descargas/unity_docs unity
"""
import re
import sys
import html
import subprocess
from pathlib import Path

origen, tema = Path(sys.argv[1]).expanduser(), sys.argv[2]
destino = Path("/opt/arkani/NEXUS/biblioteca") / tema
destino.mkdir(parents=True, exist_ok=True)
n = 0
for f in origen.rglob("*"):
    if not f.is_file():
        continue
    ext = f.suffix.lower()
    salida = destino / (re.sub(r"[^\w\-]+", "_", str(f.relative_to(origen).with_suffix(""))) + ".txt")
    try:
        if ext in (".html", ".htm"):
            t = f.read_text(encoding="utf-8", errors="ignore")
            t = re.sub(r"(?is)<(script|style|nav|header|footer)[^>]*>.*?</\1>", " ", t)
            t = html.unescape(re.sub(r"<[^>]+>", " ", t))
        elif ext == ".pdf":
            t = subprocess.run(["pdftotext", str(f), "-"], capture_output=True, text=True).stdout
        elif ext in (".md", ".txt", ".rst"):
            t = f.read_text(encoding="utf-8", errors="ignore")
        elif ext in (".cs", ".shader", ".py", ".js"):
            t = f"Código {ext} de ejemplo ({f.name}):\n\n" + f.read_text(encoding="utf-8", errors="ignore")
        else:
            continue
        t = re.sub(r"[ \t]+", " ", re.sub(r"\n\s*\n+", "\n\n", t)).strip()
        if len(t) > 200:
            salida.write_text(t, encoding="utf-8"); n += 1
    except Exception as e:
        print("⚠", f, e)
print(f"✅ {n} documentos listos en {destino}")
