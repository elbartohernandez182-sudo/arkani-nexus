#!/usr/bin/env python3
"""
vigia_modelos.py — VIGÍA DE MODELOS de ARKANI (evolución con permiso del Constructor)
====================================================================================
Arkani vigila los modelos abiertos nuevos (Qwen, DeepSeek, Gemma, Mistral, Phi, Llama, GPT-OSS, GLM…),
te INFORMA y te PREGUNTA. Nada se descarga ni cambia sin tu decisión.

  --revisar          (semanal, solo internet, sin GPU) busca en Hugging Face lo nuevo desde la última
                     revisión, filtra licencia y tamaño, y escribe ~/VIGIA_REPORTE.md
  --probar ETIQUETA  (tú lo pides; usa GPU) baja el modelo de Ollama y lo examina como MAESTRO contra el
                     maestro actual (examen de programación real en el sandbox). Te da el veredicto.
  --aprobar ETIQUETA lo vuelve maestro de las cosechas nocturnas (modelos/maestro.env)
  --ignorar ID       no lo vuelve a reportar
  --estado           maestro actual, última revisión, pendientes

Ningún modelo llega a ser MOTOR por aquí: el vigía elige MAESTROS. El motor solo cambia cuando una
generación alpha aprende de ellos y gana la graduación.
"""
import argparse
import datetime
import json
import os
import re
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path

NEXUS = Path(os.environ.get("ARKANI_NEXUS", "/opt/arkani/NEXUS"))
LANG = NEXUS / "NEXUS-LANG"
MODELOS = NEXUS / "modelos"
ESTADO = MODELOS / "vigia_estado.json"
HISTORIAL = MODELOS / "vigia.jsonl"
MAESTRO_ENV = MODELOS / "maestro.env"
REPORTE = Path(os.environ.get("VIGIA_REPORTE", str(Path.home() / "VIGIA_REPORTE.md")))
HF = "https://huggingface.co/api/models"

# Quién se vigila (autor en Hugging Face → familia)
AUTORES = {"Qwen": "Qwen", "deepseek-ai": "DeepSeek", "google": "Gemma", "mistralai": "Mistral",
           "microsoft": "Phi", "meta-llama": "Llama", "openai": "GPT-OSS", "zai-org": "GLM",
           "ibm-granite": "Granite", "nvidia": "Nemotron"}
LIBRES = {"apache-2.0", "mit", "bsd-3-clause", "bsd-2-clause"}                  # uso comercial sin trabas
REVISAR = {"gemma", "llama3", "llama3.1", "llama3.2", "llama3.3", "llama4", "qwen", "other", "openrail"}
NO_COMERCIAL = re.compile(r"(^|-)nc($|-)|non-?commercial|research", re.I)
RUIDO = re.compile(r"(gguf|awq|gptq|fp8|int4|int8|mlx|onnx|bnb|-base$|reward|guard|embedding|reranker|tts|asr)", re.I)
TIPOS = {"text-generation", "image-text-to-text", "any-to-any", None}
RAM_GB = float(os.environ.get("VIGIA_RAM_GB", "32"))           # súbelo cuando llegue la RAM nueva
VRAM_GB = 16.0


def ahora():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M")


def leer_estado():
    try:
        return json.loads(ESTADO.read_text(encoding="utf-8"))
    except Exception:
        return {"ultima": "2026-10-01T00:00:00", "vistos": [], "ignorados": []}


def guardar_estado(e):
    MODELOS.mkdir(parents=True, exist_ok=True)
    ESTADO.write_text(json.dumps(e, ensure_ascii=False, indent=1), encoding="utf-8")


def historial(reg):
    MODELOS.mkdir(parents=True, exist_ok=True)
    with open(HISTORIAL, "a", encoding="utf-8") as f:
        f.write(json.dumps({"fecha": ahora(), **reg}, ensure_ascii=False) + "\n")


def maestro_actual():
    try:
        m = re.search(r"ARKANI_MAESTRO_TEXTO=(\S+)", MAESTRO_ENV.read_text())
        return m.group(1) if m else "qwen3:14b"
    except OSError:
        return "qwen3:14b"


# ── tamaño y licencia ────────────────────────────────────────────────────────
def tamano(nombre):
    """(total_B, activos_B) a partir del nombre: 'Qwen3-30B-A3B' → (30, 3); 'gemma-3-27b-it' → (27, 27)."""
    n = nombre.split("/")[-1]
    tot = re.search(r"(?<![A-Za-z])(\d+(?:\.\d+)?)\s*[Bb](?![a-z])", n)
    act = re.search(r"[Aa](\d+(?:\.\d+)?)[Bb]", n)
    if not tot:
        return None, None
    t = float(tot.group(1))
    return t, (float(act.group(1)) if act else t)


def cabe(total, activos):
    """Clasifica qué papel puede tener en ESTE servidor (Q4 ≈ 0.6 GB por B de parámetros)."""
    if total is None:
        return "tamaño desconocido"
    gb = total * 0.6
    if gb <= VRAM_GB - 3:
        return f"cabe en la GPU (~{gb:.0f} GB): posible MAESTRO rápido o futura BASE de alpha"
    if gb <= VRAM_GB + RAM_GB - 12:
        lento = "MoE: rápido aun en RAM" if activos and activos < total / 3 else "lento (parte en RAM): ideal de MAESTRO NOCTURNO"
        return f"cabe con GPU+RAM (~{gb:.0f} GB): {lento}"
    return f"NO cabe hoy (~{gb:.0f} GB; con más RAM quizá)"


def licencia(tags):
    lic = [t.split(":", 1)[1] for t in tags or [] if t.startswith("license:")]
    l = (lic[0] if lic else "desconocida").lower()
    if l in LIBRES:
        return l, "✅ comercial OK"
    if NO_COMERCIAL.search(l):
        return l, "⛔ NO comercial"
    if l in REVISAR or l.startswith(("llama", "gemma", "qwen")):
        return l, "⚠ revisar términos"
    return l, "⚠ revisar"


# ── revisar Hugging Face ─────────────────────────────────────────────────────
def pedir(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Arkani-Vigia/1.0"})
    return json.loads(urllib.request.urlopen(req, timeout=40).read())


def nuevos_de(autor, desde):
    q = urllib.parse.urlencode({"author": autor, "sort": "createdAt", "direction": -1, "limit": 40})
    q += "&expand[]=createdAt&expand[]=tags&expand[]=pipeline_tag&expand[]=downloads&expand[]=likes"
    out = []
    for m in pedir(f"{HF}?{q}"):
        c = m.get("createdAt") or ""
        if c and c < desde:
            break
        out.append(m)
    return out


def revisar(simulado=None):
    est = leer_estado()
    desde = est.get("ultima", "2026-10-01T00:00:00")
    hallados, errores = [], []
    for autor, familia in AUTORES.items():
        try:
            lista = simulado.get(autor, []) if simulado is not None else nuevos_de(autor, desde)
        except Exception as e:
            errores.append(f"{autor}: {e}")
            continue
        for m in lista:
            mid = m.get("id") or m.get("modelId", "")
            if (not mid or mid in est["vistos"] or mid in est["ignorados"] or RUIDO.search(mid)
                    or m.get("pipeline_tag") not in TIPOS or (m.get("createdAt") or "9") < desde):
                continue
            tot, act = tamano(mid)
            lic, veredicto_lic = licencia(m.get("tags"))
            hallados.append({"id": mid, "familia": familia, "fecha": (m.get("createdAt") or "")[:10],
                             "tamano": tot, "activos": act, "papel": cabe(tot, act), "licencia": lic,
                             "lic_ok": veredicto_lic, "descargas": m.get("downloads", 0), "likes": m.get("likes", 0),
                             "tipo": m.get("pipeline_tag")})
    utiles = [h for h in hallados if not h["lic_ok"].startswith("⛔") and not h["papel"].startswith("NO cabe")]
    utiles.sort(key=lambda h: (-(h["likes"] or 0), h["id"]))
    escribir_reporte(utiles, [h for h in hallados if h not in utiles], errores, desde)
    est["vistos"] = sorted(set(est["vistos"]) | {h["id"] for h in hallados})[-3000:]
    est["ultima"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
    guardar_estado(est)
    historial({"accion": "revisar", "nuevos": len(hallados), "utiles": len(utiles), "errores": errores})
    print(f"🔭 Vigía: {len(hallados)} modelos nuevos · {len(utiles)} útiles para Arkani · reporte en {REPORTE}")
    if utiles:
        try:
            subprocess.run(["notify-send", "Vigía de Arkani", f"{len(utiles)} modelos nuevos para revisar"],
                           timeout=5, capture_output=True)
        except Exception:
            pass
    print("VIGIA_REVISAR_OK")


def escribir_reporte(utiles, descartados, errores, desde):
    L = [f"# 🔭 Vigía de modelos · {ahora()}", "",
         f"Revisado desde {desde[:10]} · maestro actual de las cosechas: **{maestro_actual()}** · "
         f"memoria considerada: {VRAM_GB:.0f} GB GPU + {RAM_GB:.0f} GB RAM", ""]
    if not utiles:
        L += ["No hay modelos nuevos útiles esta semana. Nada que decidir. ✅", ""]
    else:
        L += ["## Candidatos (tú decides)", "",
              "| Modelo | Familia | Fecha | Tamaño | Papel posible en tu servidor | Licencia |",
              "|---|---|---|---|---|---|"]
        for h in utiles[:15]:
            t = f"{h['tamano']:g}B" + (f" (activos {h['activos']:g}B)" if h["activos"] and h["activos"] != h["tamano"] else "") \
                if h["tamano"] else "?"
            L.append(f"| [{h['id']}](https://huggingface.co/{h['id']}) | {h['familia']} | {h['fecha']} | {t} | "
                     f"{h['papel']} | {h['licencia']} {h['lic_ok']} |")
        L += ["", "## Cómo decidir", "",
              "1. Busca su etiqueta en https://ollama.com/library (ej. `qwen3.8:27b`).",
              "2. Pruébalo como maestro (usa la GPU; no durante un entrenamiento):",
              "   `/opt/arkani/NEXUS/NEXUS-LANG/venv/bin/python3 /opt/arkani/NEXUS/NEXUS-LANG/vigia_modelos.py --probar ETIQUETA`",
              "3. Si gana: `… vigia_modelos.py --aprobar ETIQUETA` → las cosechas nocturnas aprenden de él.",
              "4. Si no te interesa: `… vigia_modelos.py --ignorar ID-DE-HUGGINGFACE`", ""]
    if descartados:
        L += [f"<details><summary>Descartados ({len(descartados)}: licencia no comercial o no caben)</summary>", ""]
        L += [f"- {h['id']} · {h['licencia']} {h['lic_ok']} · {h['papel']}" for h in descartados[:40]]
        L += ["", "</details>", ""]
    if errores:
        L += ["⚠ No pude revisar: " + "; ".join(errores), ""]
    L += ["_Nada se descargó ni cambió. El Vigía solo informa y pregunta._"]
    REPORTE.write_text("\n".join(L), encoding="utf-8")


# ── probar como maestro ──────────────────────────────────────────────────────
def gpu_ocupada():
    return subprocess.run("pgrep -f '[e]ntrenar_alpha1|[l]anzar_alpha|[g]raduacion.py|[c]osecha_|[d]igestion_fractal'",
                          shell=True, capture_output=True).returncode == 0


def examen_programacion(modelos):
    p = subprocess.run([sys.executable, "examen_programacion.py", "--modelos", *modelos], cwd=LANG,
                       capture_output=True, text=True, timeout=10800)
    res = {}
    for l in (p.stdout + p.stderr).splitlines():
        m = re.match(r"^\s*(\S+)\s+(\d+)/(\d+)\s+(\d+)/(\d+)\s", l)
        if m and m.group(1) in modelos:
            res[m.group(1)] = {"tareas": int(m.group(2)), "de": int(m.group(3)),
                               "pruebas": int(m.group(4)), "de_pruebas": int(m.group(5))}
    return res, (p.stdout + p.stderr)[-1500:]


def probar(tag):
    if gpu_ocupada():
        sys.exit("⛔ Hay un entrenamiento, graduación, cosecha o digestión usando la GPU. Pruébalo cuando termine.")
    actual = maestro_actual()
    print(f"⬇ ollama pull {tag}  (puede pesar varios GB)")
    if subprocess.run(["ollama", "pull", tag]).returncode != 0:
        sys.exit(f"❌ No pude bajar {tag}. Revisa la etiqueta en https://ollama.com/library")
    print(f"🧪 Examen de programación real (sandbox): {actual} (maestro actual) vs {tag} — puede tardar 1-2 h")
    res, cola = examen_programacion([actual, tag])
    for m in (actual, tag):
        subprocess.run(["ollama", "stop", m], capture_output=True)
    if len(res) < 2:
        print(cola)
        sys.exit("❌ No pude leer el examen (arriba la salida).")
    a, c = res[actual], res[tag]
    gana = (c["tareas"], c["pruebas"]) > (a["tareas"], a["pruebas"])
    print("\n══════ VIGÍA · PRUEBA DE MAESTRO ══════")
    for m in (actual, tag):
        print(f"  {m:30} {res[m]['tareas']}/{res[m]['de']} tareas · {res[m]['pruebas']}/{res[m]['de_pruebas']} pruebas")
    print(f"\n{'🏆 ' + tag + ' ENSEÑARÍA MEJOR que ' + actual if gana else '📚 ' + actual + ' sigue siendo mejor maestro'}")
    print(f"Decide tú:  … vigia_modelos.py --aprobar {tag}   (o déjalo así)")
    historial({"accion": "probar", "candidato": tag, "maestro": actual, "resultado": res, "gana": gana})


def aprobar(tag):
    MODELOS.mkdir(parents=True, exist_ok=True)
    anterior = maestro_actual()
    MAESTRO_ENV.write_text(f"# Maestro de las cosechas nocturnas (lo aprobó el Constructor el {ahora()})\n"
                           f"export ARKANI_MAESTRO_TEXTO={tag}\n", encoding="utf-8")
    ciclo = LANG / "ciclo_maestros.sh"
    linea = f"[ -f {MAESTRO_ENV} ] && . {MAESTRO_ENV}   # maestro elegido con el Vigía"
    if ciclo.exists() and str(MAESTRO_ENV) not in ciclo.read_text():
        t = ciclo.read_text().splitlines()
        pos = 1 if t and t[0].startswith("#!") else 0
        t.insert(pos, linea)
        ciclo.with_name(ciclo.name + ".antes_vigia").write_text("\n".join(ciclo.read_text().splitlines()) + "\n")
        ciclo.write_text("\n".join(t) + "\n")
        print(f"🔗 ciclo_maestros.sh ahora lee {MAESTRO_ENV} (respaldo .antes_vigia)")
    historial({"accion": "aprobar", "maestro": tag, "anterior": anterior})
    print(f"✅ Maestro de las cosechas: {anterior} → {tag}. Desde esta noche Arkani aprende de él.")
    print(f"   Regresar:  … vigia_modelos.py --aprobar {anterior}")


def main():
    ap = argparse.ArgumentParser(description="Vigía de modelos de Arkani")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--revisar", action="store_true")
    g.add_argument("--probar", metavar="ETIQUETA_OLLAMA")
    g.add_argument("--aprobar", metavar="ETIQUETA_OLLAMA")
    g.add_argument("--ignorar", metavar="ID_HUGGINGFACE")
    g.add_argument("--estado", action="store_true")
    ap.add_argument("--simular", help="(pruebas) JSON {autor: [modelos]} en vez de internet")
    a = ap.parse_args()
    if a.revisar:
        revisar(json.loads(Path(a.simular).read_text()) if a.simular else None)
    elif a.probar:
        probar(a.probar)
    elif a.aprobar:
        aprobar(a.aprobar)
    elif a.ignorar:
        e = leer_estado(); e["ignorados"] = sorted(set(e["ignorados"]) | {a.ignorar}); guardar_estado(e)
        print(f"🙈 {a.ignorar} ya no se reporta.")
    else:
        e = leer_estado()
        print(f"Maestro actual: {maestro_actual()} · última revisión: {e.get('ultima')} · "
              f"vistos: {len(e['vistos'])} · ignorados: {len(e['ignorados'])} · reporte: {REPORTE}")


if __name__ == "__main__":
    main()
