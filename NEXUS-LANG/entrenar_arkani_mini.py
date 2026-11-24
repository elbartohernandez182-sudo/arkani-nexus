#!/usr/bin/env python3
"""
entrenar_arkani_mini.py — Fase B: el alumno estudia (destilación en la GPU)
===========================================================================
Protocolo Wardenclyffe — ARKANI NEXUS
Correr con el entorno de entrenamiento:
    /opt/arkani/NEXUS/venv-entrenamiento/bin/python entrenar_arkani_mini.py --prueba
    /opt/arkani/NEXUS/venv-entrenamiento/bin/python entrenar_arkani_mini.py

Qué hace:
  1. Duerme los modelos de Ollama (libera la VRAM).
  2. Descarga el alumno base (Qwen3-1.7B, licencia Apache 2.0) si no existe.
  3. EXAMEN ANTES: el alumno base responde el examen fijo.
  4. Estudia entrenamiento_mini.jsonl con LoRA en bf16 (solo aprende las respuestas).
  5. EXAMEN DESPUÉS: mismo examen → se compara con las respuestas de los maestros.
  6. Fusiona y guarda arkani-mini, y lo intenta registrar en Ollama (arkani-mini:latest).
"""
import os
import sys
import json
import math
import time
import random
import argparse
import subprocess
from pathlib import Path

import requests

NEXUS = Path("/opt/arkani/NEXUS")
D = NEXUS / "memoria_fractal" / "destilacion"
SALIDA = NEXUS / "modelos" / "arkani-mini"
OLLAMA = "http://127.0.0.1:11434"
SISTEMA = ("Eres ARKANI mini, asistente del Protocolo Wardenclyffe (ARKANI NEXUS). "
           "Respondes en español, claro y preciso. Si no sabes algo, lo dices; nunca inventas datos.")


def log(m):
    print(f"[{time.strftime('%H:%M:%S')}] {m}", flush=True)


def cargar(nombre, limite=None):
    datos = [json.loads(l) for l in (D / nombre).open(encoding="utf-8")]
    return datos[:limite] if limite else datos


def dormir_ollama():
    try:
        for m in requests.get(f"{OLLAMA}/api/ps", timeout=5).json().get("models", []):
            requests.post(f"{OLLAMA}/api/generate", json={"model": m["name"], "keep_alive": 0}, timeout=30)
            log(f"💤 dormido: {m['name']}")
    except Exception as e:
        log(f"(no pude hablar con Ollama: {e})")
    time.sleep(3)


def embed(textos):
    r = requests.post(f"{OLLAMA}/api/embed", json={"model": "bge-m3", "input": textos,
                                                   "keep_alive": 0}, timeout=300)
    return r.json()["embeddings"]


def coseno(a, b):
    n = sum(x * y for x, y in zip(a, b))
    return n / (math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b)) + 1e-9)


def formatear(tok, instr, resp=None):
    msgs = [{"role": "system", "content": SISTEMA}, {"role": "user", "content": instr}]
    kw = {"tokenize": False}
    try:
        prompt = tok.apply_chat_template(msgs, add_generation_prompt=True, enable_thinking=False, **kw)
    except TypeError:
        prompt = tok.apply_chat_template(msgs, add_generation_prompt=True, **kw)
    return prompt if resp is None else (prompt, resp + tok.eos_token)


def examen(modelo, tok, preguntas, titulo):
    import torch
    modelo.eval()
    respuestas = []
    t0 = time.time()
    for e in preguntas:
        ids = tok(formatear(tok, e["instruction"]), return_tensors="pt").to(modelo.device)
        with torch.no_grad():
            out = modelo.generate(**ids, max_new_tokens=220, do_sample=False,
                                  pad_token_id=tok.pad_token_id)
        txt = tok.decode(out[0][ids["input_ids"].shape[1]:], skip_special_tokens=True).strip()
        respuestas.append(txt)
    try:
        ea = embed(respuestas)
        eb = embed([e["output"] for e in preguntas])
        sims = [coseno(a, b) for a, b in zip(ea, eb)]
        prom = sum(sims) / len(sims)
    except Exception as ex:
        log(f"(no pude calificar con bge-m3: {ex})")
        sims, prom = [], float("nan")
    log(f"📝 {titulo}: parecido promedio con los maestros = {prom:.3f} "
        f"({len(preguntas)} preguntas, {time.time() - t0:.0f}s)")
    return prom, respuestas


def main():
    global SALIDA
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="Qwen/Qwen3-1.7B")
    ap.add_argument("--epocas", type=int, default=2)
    ap.add_argument("--lr", type=float, default=2e-4)
    ap.add_argument("--lote", type=int, default=4)
    ap.add_argument("--acumular", type=int, default=4)
    ap.add_argument("--seq", type=int, default=1024)
    ap.add_argument("--lora-r", type=int, default=16)
    ap.add_argument("--preguntas-examen", type=int, default=40)
    ap.add_argument("--salida", default=str(NEXUS / "modelos" / "arkani-mini"), help="carpeta de salida del modelo")
    ap.add_argument("--prueba", action="store_true", help="30 pasos y 5 preguntas: verificar que todo funciona")
    ap.add_argument("--material", default=None, help="un .jsonl propio en vez de entrenamiento_mini.jsonl")
    ap.add_argument("--esquemas", default=None, help="JSON {nombre: esquema} de herramientas visibles")
    ap.add_argument("--nombre", default="arkani-mini", help="nombre del modelo en Ollama")
    a = ap.parse_args()
    SALIDA = Path(a.salida)

    import torch
    from transformers import AutoTokenizer, AutoModelForCausalLM
    from peft import LoraConfig, get_peft_model

    if not torch.cuda.is_available():
        log("❌ PyTorch no ve la GPU. Aborto."); sys.exit(1)
    estudio = ([json.loads(l) for l in open(a.material, encoding="utf-8") if l.strip()] if a.material
               else cargar("entrenamiento_mini.jsonl"))
    ESQ = json.loads(Path(a.esquemas).read_text(encoding="utf-8")) if a.esquemas else {}
    prueba_ex = cargar("examen_mini.jsonl", 5 if a.prueba else a.preguntas_examen)
    log(f"Libro de texto: {len(estudio)} ejemplos · examen: {len(prueba_ex)} preguntas · base: {a.base}")

    dormir_ollama()
    tok = AutoTokenizer.from_pretrained(a.base)
    if tok.pad_token is None:
        tok.pad_token = tok.eos_token
    log("⬇ cargando alumno base en GPU (la primera vez descarga ~3.4 GB)...")
    modelo = AutoModelForCausalLM.from_pretrained(a.base, dtype=torch.bfloat16).to("cuda")

    nota_antes, _ = examen(modelo, tok, prueba_ex, "EXAMEN ANTES (alumno sin estudiar)")
    dormir_ollama()   # bge-m3 se cargo para calificar: liberar

    # ── preparar ejemplos: solo se aprende la RESPUESTA ──
    ejemplos = []
    for e in estudio:
        prompt, resp = formatear(tok, e["instruction"], e["output"])
        if ESQ and e.get("herramientas"):
            tools = [ESQ[n] for n in e["herramientas"] if n in ESQ]
            msgs = [{"role": "system", "content": SISTEMA}, {"role": "user", "content": e["instruction"]}]
            try:
                prompt = tok.apply_chat_template(msgs, tools=tools, add_generation_prompt=True, tokenize=False,
                                                 enable_thinking=False)
            except TypeError:
                prompt = tok.apply_chat_template(msgs, tools=tools, add_generation_prompt=True, tokenize=False)
        p_ids = tok(prompt, add_special_tokens=False)["input_ids"]
        r_ids = tok(resp, add_special_tokens=False)["input_ids"]
        ids = (p_ids + r_ids)[:a.seq]
        etiquetas = ([-100] * len(p_ids) + r_ids)[:a.seq]
        if any(x != -100 for x in etiquetas):
            ejemplos.append((ids, etiquetas))
    log(f"Ejemplos tokenizados: {len(ejemplos)}")

    modelo.config.use_cache = False
    modelo.gradient_checkpointing_enable()
    modelo.enable_input_require_grads()
    modelo = get_peft_model(modelo, LoraConfig(
        r=a.lora_r, lora_alpha=a.lora_r * 2, lora_dropout=0.05, task_type="CAUSAL_LM",
        target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]))
    entrenables = sum(p.numel() for p in modelo.parameters() if p.requires_grad)
    log(f"LoRA listo: {entrenables / 1e6:.1f} M parámetros entrenables")

    opt = torch.optim.AdamW([p for p in modelo.parameters() if p.requires_grad], lr=a.lr, weight_decay=0.01)
    pasos_epoca = math.ceil(len(ejemplos) / a.lote / a.acumular)
    total = 30 if a.prueba else pasos_epoca * a.epocas
    sched = torch.optim.lr_scheduler.LambdaLR(
        opt, lambda s: min(1.0, (s + 1) / max(1, total // 20)) * max(0.05, 1 - s / total))
    modelo.train()
    paso, t0, perdidas = 0, time.time(), []
    random.seed(1979)
    for epoca in range(999 if a.prueba else a.epocas):
        random.shuffle(ejemplos)
        for i in range(0, len(ejemplos), a.lote):
            lote = ejemplos[i:i + a.lote]
            largo = max(len(x[0]) for x in lote)
            ids = torch.tensor([x[0] + [tok.pad_token_id] * (largo - len(x[0])) for x in lote], device="cuda")
            lab = torch.tensor([x[1] + [-100] * (largo - len(x[1])) for x in lote], device="cuda")
            att = (torch.arange(largo, device="cuda")[None, :] <
                   torch.tensor([len(x[0]) for x in lote], device="cuda")[:, None]).long()
            perdida = modelo(input_ids=ids, attention_mask=att, labels=lab).loss / a.acumular
            perdida.backward()
            perdidas.append(perdida.item() * a.acumular)
            if (i // a.lote + 1) % a.acumular == 0:
                torch.nn.utils.clip_grad_norm_(modelo.parameters(), 1.0)
                opt.step(); sched.step(); opt.zero_grad()
                paso += 1
                if paso % 10 == 0 or paso == total:
                    seg = (time.time() - t0) / paso
                    log(f"  paso {paso}/{total} · pérdida {sum(perdidas[-40:]) / len(perdidas[-40:]):.3f} · "
                        f"quedan ~{(total - paso) * seg / 60:.0f} min")
                if paso >= total:
                    break
        if paso >= total:
            break

    SALIDA.mkdir(parents=True, exist_ok=True)
    modelo.save_pretrained(SALIDA / "lora")
    log(f"💾 adaptadores LoRA guardados en {SALIDA / 'lora'}")
    modelo = modelo.merge_and_unload()
    modelo.config.use_cache = True
    nota_despues, resp = examen(modelo, tok, prueba_ex, "EXAMEN DESPUÉS (arkani-mini)")
    dormir_ollama()

    reporte = {"base": a.base, "ejemplos": len(ejemplos), "pasos": paso, "prueba": a.prueba,
               "nota_antes": nota_antes, "nota_despues": nota_despues,
               "fecha": time.strftime("%Y-%m-%d %H:%M"),
               "muestras": [{"pregunta": e["instruction"], "maestro": e["output"], "arkani_mini": r}
                            for e, r in list(zip(prueba_ex, resp))[:8]]}
    (SALIDA / "reporte_examen.json").write_text(json.dumps(reporte, indent=2, ensure_ascii=False))
    log(f"📊 Nota antes {nota_antes:.3f} → después {nota_despues:.3f}  (reporte: {SALIDA / 'reporte_examen.json'})")
    if a.prueba:
        log("✅ PRUEBA COMPLETA: todo funciona. Corre sin --prueba para el entrenamiento real.")
        return

    fusion = SALIDA / "fusionado"
    modelo.save_pretrained(fusion, safe_serialization=True)
    tok.save_pretrained(fusion)
    (SALIDA / "Modelfile").write_text(f'FROM ./fusionado\nSYSTEM """{SISTEMA}"""\n'
                                      'PARAMETER temperature 0.6\nPARAMETER num_ctx 4096\n')
    log("📦 registrando en Ollama como arkani-mini:latest (cuantizado Q4_K_M)...")
    r = subprocess.run(["ollama", "create", f"{a.nombre}:latest", "-f", "Modelfile", "--quantize", "q4_K_M"],
                       cwd=SALIDA, capture_output=True, text=True)
    if r.returncode == 0:
        log("✅ arkani-mini:latest listo →  ollama run arkani-mini:latest \"hola, quien eres?\"")
    else:
        log(f"⚠ Ollama no pudo importarlo directamente:\n{(r.stderr or r.stdout)[-800:]}\n"
            f"   El modelo fusionado está en {fusion}; lo convertimos con llama.cpp en el siguiente paso.")


if __name__ == "__main__":
    main()
