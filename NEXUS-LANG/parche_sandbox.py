"""Permite que el sandbox del taller use otra imagen, más memoria y más tiempo (solo si se pide por variable)."""
from pathlib import Path
p = Path("/opt/arkani/NEXUS/NEXUS-LANG/arkani_taller.py"); s = p.read_text(encoding="utf-8")
if "ARKANI_SANDBOX_MEMORIA" in s:
    print("YA ESTABA"); raise SystemExit
import shutil; shutil.copy2(p, p.with_suffix(".py.antes_sandbox"))
assert s.count('"--memory", "512m"') == 1 and s.count("TIMEOUT_SANDBOX = 30") == 1
s = s.replace("TIMEOUT_SANDBOX = 30", 'TIMEOUT_SANDBOX = int(os.environ.get("ARKANI_SANDBOX_TIEMPO", "30"))\n'
              'SANDBOX_MEMORIA = os.environ.get("ARKANI_SANDBOX_MEMORIA", "512m")')
s = s.replace('"--memory", "512m"', '"--memory", SANDBOX_MEMORIA')
s = s.replace("def imagen_sandbox() -> str:\n    return", 'def imagen_sandbox() -> str:\n    if os.environ.get("ARKANI_SANDBOX_IMAGEN"):\n        return os.environ["ARKANI_SANDBOX_IMAGEN"]\n    return', 1)
if "\nimport os" not in s and "import os\n" not in s:
    s = "import os\n" + s
p.write_text(s, encoding="utf-8"); print("OK (respaldo: arkani_taller.py.antes_sandbox)")
