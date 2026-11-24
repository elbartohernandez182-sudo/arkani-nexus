#!/usr/bin/env python3
"""
motor_dickman.py — que Arkani diga qué cerebro usa (alphaN · Dickman Corporation)
=================================================================================
  python3 motor_dickman.py              # DIAGNÓSTICO: qué modelo es arkani:latest de verdad
  python3 motor_dickman.py --aplicar    # parcha estado_sistema (con respaldo) para mostrar la generación

Por qué: estado_sistema lee lo que Ollama dice del archivo ("familia qwen2, 14.8B").
Eso es cierto para alpha3 y alpha4 (los dos son qwen2.5-coder 14B + LoRA nuestro),
así que NO sirve para saber cuál está puesto. Este script compara las huellas de Ollama.
Para deshacer: cp arkani_habilidades.py.antes_dickman arkani_habilidades.py
"""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

LANG = Path("/opt/arkani/NEXUS/NEXUS-LANG")
H = LANG / "arkani_habilidades.py"
CAMPEON = Path("/opt/arkani/NEXUS/modelos/campeon.json")
MARCA = "# ── Identidad del motor (Dickman) ──"


def _blob(nombre):
    """Huella de los PESOS (línea FROM del Modelfile): igual aunque cambie el SYSTEM."""
    mf = subprocess.run(["ollama", "show", nombre, "--modelfile"], capture_output=True, text=True).stdout
    m = re.search(r"^FROM\s+(\S+)", mf, re.M)
    return m.group(1).rsplit("sha256-", 1)[-1][:12] if m else None


def huellas() -> dict:
    out = subprocess.run(["ollama", "list"], capture_output=True, text=True).stdout
    nombres = [l.split()[0] for l in out.splitlines()[1:] if l.strip()]
    return {n: _blob(n) for n in nombres if n.startswith("arkani")}


def diagnostico():
    h = huellas()
    actual = h.get("arkani:latest")
    print(f"arkani:latest  → pesos {actual}")
    gemelos = [n for n, i in h.items() if i == actual and n != "arkani:latest"]
    print("Es idéntico a:", ", ".join(gemelos) or "NINGÚN otro modelo (no se sabe qué generación es)")
    try:
        print("campeon.json  →", CAMPEON.read_text().strip()[:200])
    except Exception as e:
        print("campeon.json  → no se pudo leer:", e)
    for n in sorted(h):
        if re.match(r"arkani-alpha\d", n):
            print(f"  {n:28} {h[n]}{'   ← ESTE ES EL QUE USA ARKANI WEB' if h[n] == actual else ''}")
    if not any(re.match(r"arkani-alpha4", g) for g in gemelos):
        print("\n⚠ arkani:latest NO es alpha4. Para ponerlo:\n"
              "  ollama cp arkani:latest arkani-antes-alpha4:respaldo\n"
              "  cd /opt/arkani/NEXUS/NEXUS-LANG && bash desplegar_alpha1.sh arkani-alpha4\n"
              "  arkani reiniciar")
    else:
        print("\n✅ arkani:latest YA es alpha4.")


PARCHE = f'''

{MARCA}
def _generacion_arkani():
    import re as _re, subprocess as _sp
    try:
        def _b(n):
            mf = _sp.run(["ollama", "show", n, "--modelfile"], capture_output=True, text=True, timeout=10).stdout
            m = _re.search(r"^FROM\\s+(\\S+)", mf, _re.M)
            return m.group(1) if m else None
        out = _sp.run(["ollama", "list"], capture_output=True, text=True, timeout=10).stdout
        h = {{l.split()[0]: _b(l.split()[0]) for l in out.splitlines()[1:]
              if l.strip() and l.split()[0].startswith("arkani")}}
        act = h.get("arkani:latest")
        gen = sorted(n.split(":")[0] for n, i in h.items()
                     if i == act and _re.match(r"arkani-alpha\\d+(:latest)?$", n))
        return gen[-1] if gen else None
    except Exception:
        return None


try:
    _estado_sistema_base = estado_sistema

    def estado_sistema() -> str:
        """Estado del sistema: qué cerebro usa Arkani, GPU, VRAM, CPU, RAM y disco.
        Úsala cuando pregunten por el modelo, el motor, el hardware o el estado del servidor."""
        gen = _generacion_arkani()
        cab = (f"Cerebro: Arkani {{gen.replace('arkani-', '')}} — modelo propio de Dickman Corporation, "
               f"entrenado por su equipo (base de código abierto qwen2.5-coder 14B, Apache 2.0, "
               f"afinada con LoRA y destilación)." if gen else
               "Cerebro: Arkani — modelo de Dickman Corporation (generación no identificada).")
        return cab + "\\n" + _estado_sistema_base()

    HERRAMIENTAS["estado_sistema"] = estado_sistema
except NameError as _e:
    print(f"[habilidades] identidad del motor no aplicada: {{_e}}")
'''


def aplicar():
    s = H.read_text(encoding="utf-8")
    if MARCA in s:
        sys.exit("Ya estaba aplicado.")
    if "def estado_sistema" not in s or "HERRAMIENTAS" not in s:
        sys.exit("No encuentro estado_sistema/HERRAMIENTAS: manda arkani_habilidades.py a Claude.")
    shutil.copy(H, H.with_name(H.name + ".antes_dickman"))
    H.write_text(s.rstrip() + PARCHE, encoding="utf-8")
    r = subprocess.run([sys.executable, "-c",
                        "import arkani_habilidades as H; print(H.estado_sistema())"],
                       capture_output=True, text=True, cwd=LANG)
    if r.returncode or "Cerebro:" not in r.stdout:
        shutil.copy(H.with_name(H.name + ".antes_dickman"), H)
        sys.exit("Falló; restauré el original:\n" + r.stdout + r.stderr)
    print(r.stdout)
    print("✅ Listo. Ahora:  arkani reiniciar")


if __name__ == "__main__":
    aplicar() if "--aplicar" in sys.argv else diagnostico()
