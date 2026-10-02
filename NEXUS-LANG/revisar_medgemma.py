#!/usr/bin/env python3
"""
revisar_medgemma.py — Aduana médica: el radiólogo decide qué aprende arkani-mini
================================================================================
Muestra cada descripción que hizo MedGemma y abre la imagen. Tú eliges:
   a = aprobar tal cual     c = corregir (escribes la descripción correcta)
   r = rechazar             s = saltar (decidir después)     q = salir
Solo lo APROBADO o CORREGIDO entra al entrenamiento.
"""
import json
import subprocess
from pathlib import Path

NEXUS = Path("/opt/arkani/NEXUS") if Path("/opt/arkani/NEXUS").exists() else Path.home() / "NEXUS"
F = NEXUS / "memoria_fractal" / "destilacion" / "revision_medgemma.jsonl"


def main():
    if not F.exists():
        print("No hay descripciones de MedGemma todavía.")
        return
    regs = [json.loads(l) for l in F.open(encoding="utf-8")]
    pendientes = [r for r in regs if r.get("estado") == "pendiente"]
    print(f"{len(pendientes)} descripciones pendientes de {len(regs)}\n")
    visor = None
    for i, r in enumerate(pendientes, 1):
        print("═" * 70)
        print(f"[{i}/{len(pendientes)}] {r['modalidad']} · {r['serie']} · {r['plano']}")
        print(f"Imagen: {r['imagen']}")
        print("─ MedGemma dijo ─")
        print(r["descripcion_medgemma"][:2500])
        print("─" * 70)
        try:
            if visor:
                visor.terminate()
            visor = subprocess.Popen(["xdg-open", r["imagen"]], stdout=subprocess.DEVNULL,
                                     stderr=subprocess.DEVNULL)
        except Exception:
            pass
        op = input("a=aprobar  c=corregir  r=rechazar  s=saltar  q=salir > ").strip().lower()
        if op == "q":
            break
        if op == "a":
            r["estado"] = "aprobado"
        elif op == "r":
            r["estado"] = "rechazado"
        elif op == "c":
            print("Escribe la descripción correcta (una sola línea) y Enter:")
            txt = input("> ").strip()
            if txt:
                r["estado"], r["descripcion_final"] = "aprobado", txt
                r["corregido_por_radiologo"] = True
        F.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in regs), encoding="utf-8")
    est = {}
    for x in regs:
        est[x["estado"]] = est.get(x["estado"], 0) + 1
    print(f"\nResumen: {est}")


if __name__ == "__main__":
    main()
