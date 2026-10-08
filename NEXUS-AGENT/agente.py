#!/usr/bin/env python3
"""
NEXUS-AGENT v1 (Fase 9) · Arkani en tu celular, estilo Jarvis
==============================================================
Le hablas o escribes a tu bot de Telegram (texto o NOTA DE VOZ):
  "hazme una presentación sobre resonancia de rodilla"  → te envía el .pptx (NEXUS-OFFICE)
  "redacta un oficio para…" / "hazme un excel de…"      → .docx / .xlsx
  "prográmame una función que…"                         → el TALLER la programa y prueba (queda para tu aprobación)
  "prende la televisión" / "apaga la lavadora"          → NEXUS-HOME (Home Assistant)
  "analiza WALMEX.MX" / "cómo va AAPL"                  → NEXUS-BUSINESS (análisis, nunca compra sola)
  cualquier otra cosa                                   → conversa con el cerebro de Arkani
Seguridad: solo responde a los chats autorizados en agente.json.
Arranque:  /opt/arkani/NEXUS/NEXUS-LANG/venv/bin/python agente.py
"""
import re
import sys
import json
import time
import subprocess
import threading
from pathlib import Path

import requests

AQUI = Path(__file__).resolve().parent
CFG = json.loads((AQUI / "agente.json").read_text(encoding="utf-8"))
TG = f"https://api.telegram.org/bot{CFG['telegram_token']}"
TGF = f"https://api.telegram.org/file/bot{CFG['telegram_token']}"
OFFICE = CFG.get("office_url", "http://127.0.0.1:8095")
ARKANI = CFG.get("arkani_url", "http://127.0.0.1:8081/api/modulo/chat")
LANG = Path("/opt/arkani/NEXUS/NEXUS-LANG")
sys.path.insert(0, str(AQUI.parent.parent / "NEXUS-HOME"))
sys.path.insert(0, str(AQUI.parent.parent / "NEXUS-BUSINESS"))


# ── Telegram ────────────────────────────────────────────────────────────────
def enviar(chat, texto):
    for i in range(0, max(1, len(texto)), 3900):
        requests.post(f"{TG}/sendMessage", data={"chat_id": chat, "text": texto[i:i + 3900]}, timeout=30)


def enviar_archivo(chat, nombre, contenido, texto=""):
    requests.post(f"{TG}/sendDocument", data={"chat_id": chat, "caption": texto[:1000]},
                  files={"document": (nombre, contenido)}, timeout=120)


def transcribir(file_id):
    """Nota de voz → texto con faster-whisper (local, sin nube)."""
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        return None
    ruta = requests.get(f"{TG}/getFile", params={"file_id": file_id}, timeout=30).json()["result"]["file_path"]
    tmp = AQUI / "voz.ogg"
    tmp.write_bytes(requests.get(f"{TGF}/{ruta}", timeout=60).content)
    global _WHISPER
    if "_WHISPER" not in globals():
        _WHISPER = WhisperModel(CFG.get("whisper_modelo", "small"), device="cpu", compute_type="int8")
    segs, _ = _WHISPER.transcribe(str(tmp), language="es")
    return " ".join(s.text for s in segs).strip()


# ── Cerebro y herramientas ──────────────────────────────────────────────────
def arkani(mensaje):
    try:
        r = requests.post(ARKANI, headers={"X-Arkani-Key": CFG["arkani_key"]},
                          json={"modulo": "agent", "mensaje": mensaje, "usuario": "agent"}, timeout=600)
        return r.json().get("respuesta") or f"⚠ {r.text[:200]}"
    except Exception as e:
        return f"⚠ Arkani no responde (¿está encendido?): {e}"


def office(tipo, pedido):
    d = requests.post(f"{OFFICE}/api/arkani", json={"tipo": tipo, "pedido": pedido}, timeout=900).json()
    titulo = re.sub(r"[^\w ]", "", pedido)[:50] or "nexus"
    if tipo == "presentacion":
        r = requests.post(f"{OFFICE}/api/exportar/pptx", json={"titulo": titulo, "diapositivas": d.get("diapositivas", [])}, timeout=120)
        return f"{titulo}.pptx", r.content
    if tipo == "hoja":
        r = requests.post(f"{OFFICE}/api/exportar/xlsx", json={"titulo": titulo, "filas": d.get("filas", [])}, timeout=120)
        return f"{titulo}.xlsx", r.content
    r = requests.post(f"{OFFICE}/api/exportar/docx", json={"titulo": titulo, "html": d.get("html", "")}, timeout=120)
    return f"{titulo}.docx", r.content


def taller(pedido):
    p = subprocess.run([str(LANG / "venv/bin/python"), "arkani_taller.py", pedido], cwd=LANG,
                       capture_output=True, text=True, timeout=3600)
    lineas = [l for l in (p.stdout + p.stderr).splitlines() if re.search(r"PROPUESTA|✅|❌|Pasaron", l)]
    return ("🛠 Taller terminado:\n" + "\n".join(lineas[-6:]) +
            "\n\nQueda como PROPUESTA: apruébala en EDITOR → Propuestas.") if lineas else "🛠 El taller no produjo resultado."


INTENCIONES = [
    ("presentacion", r"\b(presentaci[oó]n|power ?point|diapositivas)\b"),
    ("hoja", r"\b(excel|hoja de c[aá]lculo|tabla de)\b"),
    ("documento", r"\b(documento|word|oficio|informe|carta|redacta)\b"),
    ("programar", r"\b(progr[aá]ma(me)?|crea un programa|haz un programa|funci[oó]n que|script)\b"),
    ("hogar", r"\b(prende|enciende|apaga|abre|cierra|sube|baja|temperatura|lavadora|televisi[oó]n|tele|luz|luces|aire)\b"),
    ("negocio", r"\b(acci[oó]n|acciones|bolsa|mercado|analiza|cotizaci[oó]n|portafolio|inversi[oó]n|cripto|bitcoin)\b"),
]


def entender(texto):
    t = texto.lower()
    for nombre, patron in INTENCIONES:
        if re.search(patron, t):
            return nombre
    return "charla"


def atender(chat, texto):
    tipo = entender(texto)
    try:
        if tipo in ("presentacion", "hoja", "documento"):
            enviar(chat, f"✨ Preparando tu {tipo}… (unos minutos)")
            nombre, datos = office(tipo, texto)
            enviar_archivo(chat, nombre, datos, "Listo 📎 — generado por Arkani en NEXUS-OFFICE")
        elif tipo == "programar":
            enviar(chat, "🛠 Lo mando al taller: lo programa, lo prueba en el sandbox y lo deja para tu aprobación…")
            enviar(chat, taller(texto))
        elif tipo == "hogar":
            try:
                import hogar
                enviar(chat, hogar.ejecutar_orden(texto))
            except ImportError:
                enviar(chat, "🏠 NEXUS-HOME aún no está instalado.")
        elif tipo == "negocio":
            try:
                import negocio
                enviar(chat, negocio.responder(texto, arkani))
            except ImportError:
                enviar(chat, "📈 NEXUS-BUSINESS aún no está instalado.")
        else:
            enviar(chat, arkani(texto))
    except Exception as e:
        enviar(chat, f"⚠ No pude completar eso: {e}")


def main():
    permitidos = {int(c) for c in CFG.get("chats_permitidos", [])}
    ofs = 0
    print("🤖 NEXUS-AGENT escuchando Telegram…", flush=True)
    while True:
        try:
            r = requests.get(f"{TG}/getUpdates", params={"timeout": 50, "offset": ofs}, timeout=60).json()
        except Exception as e:
            print("⚠", e, flush=True); time.sleep(5); continue
        for u in r.get("result", []):
            ofs = u["update_id"] + 1
            m = u.get("message") or {}
            chat = m.get("chat", {}).get("id")
            if not chat:
                continue
            if chat not in permitidos:
                enviar(chat, f"🔒 No autorizado. Tu chat_id es {chat} (pídele al Alpha que lo agregue).")
                continue
            texto = m.get("text")
            if not texto and m.get("voice"):
                texto = transcribir(m["voice"]["file_id"])
                if texto is None:
                    enviar(chat, "🎙 Falta instalar el reconocimiento de voz (faster-whisper)."); continue
                enviar(chat, f"🎙 Entendí: «{texto}»")
            if texto:
                threading.Thread(target=atender, args=(chat, texto), daemon=True).start()


if __name__ == "__main__":
    main()
