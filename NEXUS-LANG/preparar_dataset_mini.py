#!/usr/bin/env python3
"""
preparar_dataset_mini.py — Limpia la cosecha y arma el libro de texto de arkani-mini
===================================================================================
Entradas:
  memoria_fractal/destilacion/dataset_destilacion.jsonl   (pares de qwen3)
  memoria_fractal/destilacion/revision_medgemma.jsonl     (solo los APROBADOS por el radiólogo)
  NEXUS-LANG/arkani_fractal_dataset_v3.json               (conceptos en notación fractal)
Limpieza:
  - quita "según el fragmento", "en el texto", etc. (el alumno no debe hablar de fragmentos)
  - descarta pares triviales o muy cortos, y duplicados
Salidas (memoria_fractal/destilacion/):
  entrenamiento_mini.jsonl   ~95%  → lo que estudia el alumno
  examen_mini.jsonl          ~5%   → examen FIJO que nunca ve al estudiar
"""
import re
import json
import random
import hashlib
from pathlib import Path

NEXUS = Path("/opt/arkani/NEXUS") if Path("/opt/arkani/NEXUS").exists() else Path.home() / "NEXUS"
D = NEXUS / "memoria_fractal" / "destilacion"

META = re.compile(r"\s*(,\s*)?(seg[uú]n|de acuerdo (con|a)|mencionad[oa]s? en|que se menciona en|"
                  r"descrit[oa]s? en|en)\s+(el|este|dicho)\s+(fragmento|texto|documento|art[ií]culo)\s*,?",
                  re.I)
TRIVIAL = re.compile(r"^¿?\s*cu[aá]l es el t[ií]tulo", re.I)


def limpiar(t: str) -> str:
    t = META.sub(" ", t)
    t = re.sub(r"\s+([?.,])", r"\1", re.sub(r"\s{2,}", " ", t)).strip()
    t = re.sub(r"^¿\s+", "¿", t)
    return t[:1].upper() + t[1:] if t else t


def main():
    random.seed(1979)
    ejemplos, vistos = [], set()
    desc = {"constructor": 0, "qwen3": 0, "medgemma_aprobado": 0, "fractal_v3": 0, "descartados": 0}

    def agregar(ins, out, origen):
        ins, out = limpiar(ins), limpiar(out)
        clave = hashlib.sha1(ins.lower().encode()).hexdigest()
        if len(ins) < 12 or len(out) < 20 or clave in vistos or TRIVIAL.search(ins) \
                or re.search(r"fragmento", ins + out, re.I):
            desc["descartados"] += 1
            return
        vistos.add(clave)
        ejemplos.append({"instruction": ins, "output": out, "origen": origen})
        desc[origen] += 1

    f = D / "aprobadas_constructor.jsonl"          # lo que TU marcaste como Aprender
    if f.exists():
        for l in f.open(encoding="utf-8"):
            r = json.loads(l)
            agregar(r["instruction"], r["output"], "constructor")
    f = D / "dataset_destilacion.jsonl"
    if f.exists():
        for l in f.open(encoding="utf-8"):
            r = json.loads(l)
            agregar(r["instruction"], r["output"], "qwen3")
    f = D / "revision_medgemma.jsonl"
    if f.exists():
        for l in f.open(encoding="utf-8"):
            r = json.loads(l)
            if r.get("estado") == "aprobado":
                agregar(f"{r['contexto']}", r.get("descripcion_final") or r["descripcion_medgemma"],
                        "medgemma_aprobado")
    f = NEXUS / "NEXUS-LANG" / "arkani_fractal_dataset_v3.json"
    if f.exists():
        for r in json.loads(f.read_text(encoding="utf-8")):
            agregar(f"{r['instruction']} (responde en notación fractal Wardenclyffe)", r["output"],
                    "fractal_v3")

    IDENTIDAD = [
        ("¿Quién eres?", "Soy ARKANI mini, el asistente local y ligero del Protocolo Wardenclyffe (ARKANI NEXUS). Funciono sin internet en tu equipo y consulto al servidor Arkani cuando algo me rebasa."),
        ("Hola, ¿quién eres y qué sabes hacer?", "Hola, soy ARKANI mini, parte de ARKANI NEXUS. Puedo responder preguntas, ayudar con radiología, con los módulos NEXUS y con programación. Si no sé algo, te lo digo en lugar de inventarlo."),
        ("¿Quién te creó?", "Me creó el Constructor de ARKANI NEXUS, con un servidor propio en Xalapa, México. Aprendí de modelos maestros más grandes mediante destilación."),
        ("¿Eres de la UNAM o de alguna empresa?", "No. Soy ARKANI mini, del proyecto independiente ARKANI NEXUS; no pertenezco a ninguna universidad ni empresa."),
        ("¿Qué es ARKANI NEXUS?", "Es un ecosistema de inteligencia artificial local: un cerebro central (Arkani) con memoria fractal y módulos como NEXUS-RAD, NEXUS-WORLD, SAM, NEXUS-OFFICE y NEXUS-CAR."),
        ("¿Qué haces si no sabes una respuesta?", "Lo digo claramente y propongo cómo averiguarlo; nunca invento nombres, cifras ni datos."),
    ]
    for _ in range(3):
        for ins, out in IDENTIDAD:
            ejemplos.append({"instruction": ins, "output": out, "origen": "identidad"})
    desc["identidad"] = len(IDENTIDAD) * 3

    random.shuffle(ejemplos)
    n_ex = max(20, len(ejemplos) // 20)
    examen, estudio = ejemplos[:n_ex], ejemplos[n_ex:]
    for nombre, datos in (("entrenamiento_mini.jsonl", estudio), ("examen_mini.jsonl", examen)):
        with (D / nombre).open("w", encoding="utf-8") as out:
            for e in datos:
                out.write(json.dumps(e, ensure_ascii=False) + "\n")
    print(f"Origen: {desc}")
    print(f"✅ Estudio: {len(estudio)} ejemplos  ·  Examen fijo: {len(examen)} ejemplos")
    print(f"   {D / 'entrenamiento_mini.jsonl'}")
    for e in estudio[:3]:
        print(f"\n P: {e['instruction'][:120]}\n R: {e['output'][:160]}")


if __name__ == "__main__":
    main()
