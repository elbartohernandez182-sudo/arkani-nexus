#!/usr/bin/env python3
"""
llaves_arkani.py — GENERADOR DE API KEYS de Arkani (solo el Constructor; edita NEXUS-LANG/modulos.json)
Cada módulo (sam, agent, business, world…) o Beta (beta_dail…) tiene SU llave para usar a Arkani como motor
por la API  POST /api/modulo/chat  (y la puerta M2M). La llave se copia también a la carpeta del módulo (.llave).

  python3 llaves_arkani.py listar                 → módulos y llaves (enmascaradas)
  python3 llaves_arkani.py crear sam              → crea la llave si no tiene
  python3 llaves_arkani.py rotar sam              → llave NUEVA (la vieja deja de servir) — si se filtró
  python3 llaves_arkani.py revocar sam            → sin llave: ese módulo ya no puede usar el motor
  python3 llaves_arkani.py ver sam                → muestra la llave completa (para pasársela por canal seguro)
Después de crear/rotar/revocar:  arkani reiniciar
"""
import json, secrets, shutil, sys, time
from pathlib import Path
N = Path("/opt/arkani/NEXUS")
P = N / "NEXUS-LANG" / "modulos.json"


def cargar():
    return json.loads(P.read_text(encoding="utf-8"))


def guardar(d):
    shutil.copy(P, P.with_name(f"modulos.json.antes_llaves_{time.strftime('%Y%m%d_%H%M%S')}"))
    P.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")


def a_carpeta(mod, llave):
    c = N / f"NEXUS-{mod.upper()}"
    if mod.startswith("beta_") or not c.is_dir():
        return ""
    f = c / ".llave"
    f.write_text((llave or "") + "\n", encoding="utf-8")
    f.chmod(0o660)
    return f" · {'copiada a' if llave else 'borrada de'} {f}"


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in ("listar", "crear", "rotar", "revocar", "ver"):
        sys.exit(__doc__)
    acc, d = sys.argv[1], cargar()
    if acc == "listar":
        for k, v in sorted(d.items()):
            if isinstance(v, dict):
                ll = v.get("api_key") or ""
                print(f"  {k:14} {(ll[:4] + '…' + ll[-3:]) if ll else '(sin llave)'}")
        return
    if len(sys.argv) < 3:
        sys.exit("Falta el módulo, ej.: python3 llaves_arkani.py crear sam")
    mod = sys.argv[2].lower()
    if acc == "ver":
        print(d.get(mod, {}).get("api_key") or "(sin llave)"); return
    d.setdefault(mod, {"nombre": mod if mod.startswith("beta_") else "NEXUS-" + mod.upper(), "puerto": None})
    otras = {v.get("api_key") for k, v in d.items() if k != mod and isinstance(v, dict)}
    if acc == "crear" and d[mod].get("api_key") and d[mod]["api_key"] not in otras:
        print(f"{mod} ya tiene llave propia (usa 'rotar' para cambiarla)."); return
    if acc == "revocar":
        d[mod].pop("api_key", None); guardar(d)
        print(f"⛔ {mod} sin llave{a_carpeta(mod, '')}. Ahora: arkani reiniciar"); return
    d[mod]["api_key"] = secrets.token_urlsafe(24); guardar(d)
    print(f"🔑 {mod}: llave {'nueva' if acc == 'rotar' else 'creada'}{a_carpeta(mod, d[mod]['api_key'])}. Ahora: arkani reiniciar")


if __name__ == "__main__":
    main()
