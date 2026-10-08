#!/usr/bin/env python3
"""
entrenar_alpha1.py — Nacimiento de ARKANI-ALPHA1
================================================
Alumno base: qwen2.5-coder (ganador del examen). Maestros: todo lo cosechado
(qwen3, DeepSeek, coder, Llama, SERAM, código verificado en Docker, lo aprobado por el Constructor).

Cómo cabe en 16 GB: el alumno se carga en 4 bits (QLoRA) y solo se entrena un adaptador LoRA.
Al final NO se fusiona (no hace falta 29 GB de RAM): el adaptador se convierte a GGUF y Ollama
lo monta sobre qwen2.5-coder → modelo "arkani-alpha1".

Uso (en el venv de entrenamiento):
  python entrenar_alpha1.py --verificar            # ¿funciona 4 bits en esta GPU? (1 minuto)
  python entrenar_alpha1.py --prueba               # 20 pasos de punta a punta (~10-20 min)
  python entrenar_alpha1.py --horas 0              # entrenamiento real COMPLETO (sin límite de tiempo)
  python entrenar_alpha1.py --horas 0 --continuar  # retoma donde se quedó (apagón, Ctrl+C, etc.)
  python entrenar_alpha1.py --base Qwen/Qwen2.5-Coder-7B-Instruct   # plan B si 14B no cabe
"""
import os
import sys
import json
import time
import random
import argparse
import subprocess
from pathlib import Path

os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")   # menos fragmentación de VRAM
sys.path.insert(0, str(Path(__file__).resolve().parent))
import entrenar_arkani_mini as M          # reutiliza: log, cargar, dormir_ollama, formatear, examen

NEXUS = M.NEXUS
OLLAMA_BASE = {"Qwen/Qwen2.5-Coder-14B-Instruct": "qwen2.5-coder:14b",
               "Qwen/Qwen2.5-Coder-7B-Instruct": "qwen2.5-coder:7b",
               "Qwen/Qwen2.5-Coder-3B-Instruct": "qwen2.5-coder:3b"}
M.SISTEMA = ("Eres ARKANI, cerebro del Protocolo Wardenclyffe (ARKANI NEXUS), creado por el Constructor César. "
             "Eres un programador experto y asistente médico de apoyo (nunca das diagnósticos). "
             "Respondes en español, con precisión; si no sabes algo, lo dices y no inventas.")
log = M.log


def verificar():
    import torch
    log(f"PyTorch {torch.__version__} · GPU: {torch.cuda.is_available()} "
        f"{torch.cuda.get_device_name(0) if torch.cuda.is_available() else ''}")
    try:
        import bitsandbytes as bnb
        log(f"bitsandbytes {bnb.__version__}")
        capa = bnb.nn.Linear4bit(256, 256, compute_dtype=torch.bfloat16, quant_type="nf4").to("cuda")
        y = capa(torch.randn(4, 256, dtype=torch.bfloat16, device="cuda"))
        y.sum().backward() if y.requires_grad else None
        log(f"✅ 4 bits FUNCIONA en esta GPU (salida {tuple(y.shape)}). Se puede entrenar 14B.")
        return True
    except Exception as e:
        log(f"❌ 4 bits NO funciona aquí: {e}")
        log("   Plan B: --base Qwen/Qwen2.5-Coder-3B-Instruct --sin-cuatro-bits")
        return False


def material(prueba):
    datos = []
    for nombre in ("entrenamiento_mini.jsonl", "dataset_codigo.jsonl", "dataset_honestidad.jsonl"):
        try:
            d = M.cargar(nombre)
            validos = [x for x in d if x.get("instruction") and x.get("output")]
            datos += validos * (5 if nombre == "dataset_honestidad.jsonl" else 1)   # identidad y honestidad pesan más
            log(f"📚 {nombre}: {len(d)} ejemplos")
        except FileNotFoundError:
            log(f"(no existe {nombre})")
    random.seed(7)
    random.shuffle(datos)
    return datos[:40] if prueba else datos


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--verificar", action="store_true")
    ap.add_argument("--prueba", action="store_true")
    ap.add_argument("--base", default="Qwen/Qwen2.5-Coder-14B-Instruct")
    ap.add_argument("--sin-cuatro-bits", action="store_true")
    ap.add_argument("--horas", type=float, default=0, help="0 = sin límite, hasta terminar")
    ap.add_argument("--continuar", action="store_true", help="retoma desde el último punto de guardado")
    ap.add_argument("--solo-exportar", action="store_true", help="convierte el adaptador ya entrenado y lo registra en Ollama")
    ap.add_argument("--seq", type=int, default=768)
    ap.add_argument("--memoria", type=float, default=0.85, help="fracción máxima de VRAM para entrenar (deja aire a la pantalla)")
    ap.add_argument("--pausa", type=float, default=0.0, help="segundos de descanso de la GPU después de cada paso")
    ap.add_argument("--acumular", type=int, default=16)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--rango", type=int, default=16)
    ap.add_argument("--nombre", default="arkani-alpha1", help="nombre del modelo (arkani-alpha2, arkani-alpha3…)")
    ap.add_argument("--salida", default=None)
    a = ap.parse_args()
    a.salida = a.salida or str(NEXUS / "modelos" / a.nombre)
    if a.verificar:
        return verificar()
    if a.solo_exportar:
        from huggingface_hub import snapshot_download
        return exportar(a, Path(a.salida + ("-prueba" if a.prueba else "")), snapshot_download(a.base))

    import torch
    from transformers import AutoTokenizer, AutoModelForCausalLM, BitsAndBytesConfig
    from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training, PeftModel
    from huggingface_hub import snapshot_download

    salida = Path(a.salida + ("-prueba" if a.prueba else "")); salida.mkdir(parents=True, exist_ok=True)
    torch.cuda.set_per_process_memory_fraction(min(max(a.memoria, 0.5), 0.98), 0)
    log(f"🛡 Límite de VRAM para entrenar: {a.memoria:.0%} · pausa entre pasos: {a.pausa}s · secuencia: {a.seq}")
    M.dormir_ollama()
    log(f"⬇ Base {a.base} (si no está descargada, baja ahora)")
    ruta_base = snapshot_download(a.base)
    tok = AutoTokenizer.from_pretrained(ruta_base)
    tok.pad_token = tok.pad_token or tok.eos_token
    kw = {"device_map": {"": 0}, "dtype": torch.bfloat16}
    if not a.sin_cuatro_bits:
        kw["quantization_config"] = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                                                       bnb_4bit_compute_dtype=torch.bfloat16,
                                                       bnb_4bit_use_double_quant=True)
    modelo = AutoModelForCausalLM.from_pretrained(ruta_base, **kw)
    # No usamos prepare_model_for_kbit_training: convierte embeddings y lm_head a float32 (+6 GB en 14B → no cabe).
    modelo.config.use_cache = False
    modelo.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant": False})
    modelo.enable_input_require_grads()
    prog_f = salida / "progreso.json"
    prog = json.loads(prog_f.read_text()) if (a.continuar and prog_f.exists()) else {}
    if prog and (salida / "lora" / "adapter_config.json").exists():
        modelo = PeftModel.from_pretrained(modelo, str(salida / "lora"), is_trainable=True)
        log(f"↩ CONTINUANDO desde el ejemplo {prog['indice']} (paso {prog['paso']})")
    else:
        prog = {}
        modelo = get_peft_model(modelo, LoraConfig(
            r=a.rango, lora_alpha=a.rango * 2, lora_dropout=0.05, task_type="CAUSAL_LM",
            target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]))
    log(f"🧠 VRAM usada tras cargar: {torch.cuda.memory_allocated() / 1e9:.1f} GB")

    datos = material(a.prueba)
    if not datos:
        sys.exit("❌ No hay material. Corre antes: python preparar_dataset_mini.py (venv de NEXUS-LANG)")
    examen_txt = M.cargar("examen_mini.jsonl", 5 if a.prueba else 30)
    if prog.get("nota_antes") is not None:
        nota_antes = prog["nota_antes"]
    else:
        nota_antes, _ = M.examen(modelo, tok, examen_txt, "EXAMEN ANTES")

    modelo.train()
    opt = torch.optim.AdamW([p for p in modelo.parameters() if p.requires_grad], lr=a.lr)
    total = len(datos) // a.acumular if not a.prueba else 20
    fin = time.time() + (a.horas * 3600 if a.horas > 0 else 10 ** 9) if not a.prueba else time.time() + 3600
    inicio, paso0 = prog.get("indice", 0), prog.get("paso", 0)
    t0, paso, perdida_acc = time.time(), paso0, 0.0
    terminado = False

    def guardar_progreso(indice):
        modelo.save_pretrained(salida / "lora"); tok.save_pretrained(salida / "lora")
        prog_f.write_text(json.dumps({"indice": indice, "paso": paso, "total": total, "base": a.base,
                                      "ejemplos": len(datos), "nota_antes": nota_antes}, indent=2))
    log(f"🏋 Entrenando: {len(datos)} ejemplos · {total} pasos máximo · límite {a.horas} h")
    for i, ej in enumerate(datos):
        if i < inicio:
            continue
        prompt, resp = M.formatear(tok, ej["instruction"], ej["output"])
        p_ids = tok(prompt, add_special_tokens=False)["input_ids"]
        r_ids = tok(resp, add_special_tokens=False)["input_ids"]
        ids = (p_ids + r_ids)[:a.seq]
        etiquetas = ([-100] * len(p_ids) + r_ids)[:a.seq]
        x = torch.tensor([ids], device="cuda"); y = torch.tensor([etiquetas], device="cuda")
        perdida = modelo(input_ids=x, labels=y).loss / a.acumular
        perdida.backward(); perdida_acc += perdida.item()
        if (i + 1) % a.acumular == 0:
            torch.nn.utils.clip_grad_norm_(modelo.parameters(), 1.0)
            opt.step(); opt.zero_grad(); paso += 1
            if a.pausa > 0:
                torch.cuda.synchronize(); time.sleep(a.pausa)
            if paso % 10 == 0 or a.prueba:
                quedan = (time.time() - t0) / max(1, paso - paso0) * (total - paso) / 60
                log(f"  paso {paso}/{total} · pérdida {perdida_acc / (10 if not a.prueba else 1):.3f} · quedan ~{quedan:.0f} min")
                perdida_acc = 0.0
            if paso % 50 == 0 and not a.prueba:
                guardar_progreso(i + 1)                         # punto de guardado (para --continuar)
            if paso >= total:
                terminado = True
                break
            if time.time() > fin:
                break
    else:
        terminado = True
    modelo.save_pretrained(salida / "lora"); tok.save_pretrained(salida / "lora")   # siempre: lo necesita el GGUF
    if not a.prueba:
        guardar_progreso(len(datos) if terminado else i + 1)
    log("🏁 MATERIAL COMPLETO" if terminado else f"⏸ Pausa por tiempo en el ejemplo {i + 1}/{len(datos)} "
        "(usa --continuar para seguir)")
    nota_despues, _ = M.examen(modelo, tok, examen_txt, "EXAMEN DESPUÉS")
    log(f"📊 Nota antes {nota_antes:.3f} → después {nota_despues:.3f}")
    json.dump({"base": a.base, "pasos": paso, "ejemplos": len(datos), "antes": nota_antes,
               "despues": nota_despues}, open(salida / "reporte.json", "w"), indent=2)

    del modelo; torch.cuda.empty_cache()
    exportar(a, salida, ruta_base)


def _binarios_llama():
    """Compila (una sola vez) las herramientas de llama.cpp que fusionan y cuantizan."""
    lc = NEXUS / "modelos" / "llama.cpp"
    exp, cua = lc / "build" / "bin" / "llama-export-lora", lc / "build" / "bin" / "llama-quantize"
    if not (exp.exists() and cua.exists()):
        log("🔨 Compilando llama-export-lora y llama-quantize (una sola vez, ~10 min)")
        subprocess.run(["cmake", "-B", "build", "-DGGML_HIP=OFF", "-DLLAMA_CURL=OFF"], cwd=lc, check=True)
        subprocess.run(["cmake", "--build", "build", "--config", "Release", "-j", "16",
                        "--target", "llama-export-lora", "llama-quantize"], cwd=lc, check=True)
    return exp, cua


def exportar(a, salida, ruta_base):
    """Ollama ya no acepta adaptadores LoRA → se FUSIONA el adaptador con el alumno base
    (llama-export-lora), se cuantiza a Q4_K_M (~9 GB, cabe en la GPU) y se registra en Ollama."""
    conv_lora = NEXUS / "modelos" / "llama.cpp" / "convert_lora_to_gguf.py"
    conv_hf = NEXUS / "modelos" / "llama.cpp" / "convert_hf_to_gguf.py"
    lora_gguf = salida / f"{a.nombre}-lora.gguf"
    base_f16 = NEXUS / "modelos" / "base" / (Path(a.base).name + "-f16.gguf")
    fusion_f16 = salida / "fusionado-f16.gguf"
    final = salida / f"{a.nombre}-q4_k_m.gguf"
    if not lora_gguf.exists():
        log("🔧 Convirtiendo adaptador a GGUF")
        subprocess.run([sys.executable, str(conv_lora), str(salida / "lora"), "--base", ruta_base,
                        "--outfile", str(lora_gguf), "--outtype", "f16"], check=True)
    if not base_f16.exists():
        log("🔧 Alumno base a GGUF f16 (una sola vez, ~29 GB en disco)")
        base_f16.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run([sys.executable, str(conv_hf), ruta_base, "--outfile", str(base_f16), "--outtype", "f16"], check=True)
    exp, cua = _binarios_llama()
    log("🧬 Fusionando lo aprendido con el alumno base")
    subprocess.run([str(exp), "-m", str(base_f16), "--lora", str(lora_gguf), "-o", str(fusion_f16), "-t", "16"], check=True)
    log("🗜 Cuantizando a Q4_K_M")
    subprocess.run([str(cua), str(fusion_f16), str(final), "Q4_K_M", "16"], check=True)
    fusion_f16.unlink(missing_ok=True)
    gnm = Path(sys.executable).with_name("gguf-new-metadata")
    limpio = salida / f"{a.nombre}.gguf"
    subprocess.run(f"echo YES | {gnm} --remove-metadata tokenizer.chat_template {final} {limpio}",
                   shell=True, check=True)
    final.unlink(missing_ok=True)
    base_ollama = OLLAMA_BASE.get(a.base, "qwen2.5-coder:14b")
    subprocess.run(["ollama", "pull", base_ollama], check=False)
    plantilla = subprocess.run(["ollama", "show", base_ollama, "--template"], capture_output=True, text=True).stdout
    params = subprocess.run(["ollama", "show", base_ollama, "--parameters"], capture_output=True, text=True).stdout
    paradas = "".join(f'PARAMETER stop {l.split(None, 1)[1].strip()}\n' for l in params.splitlines() if l.strip().startswith("stop"))
    nombre = f"{a.nombre}-prueba" if a.prueba else a.nombre
    (salida / "Modelfile").write_text(
        f'FROM {limpio}\nTEMPLATE """{plantilla}"""\n{paradas}PARAMETER temperature 0.3\nPARAMETER num_ctx 8192\n'
        f'SYSTEM """{M.SISTEMA}"""\n', encoding="utf-8")
    subprocess.run(["ollama", "create", f"{nombre}:latest", "-f", str(salida / "Modelfile")], check=True)
    log(f"✅ NACIÓ {nombre}:latest  · siguiente: examen_programacion.py --modelos qwen3:14b {nombre}")

if __name__ == "__main__":
    main()
