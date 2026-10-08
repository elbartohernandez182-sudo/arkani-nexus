"""
NEXUS-BUSINESS v1 (Fase 11, base) · Análisis de mercados con Arkani — SIN operar dinero real
===========================================================================================
- Datos: Yahoo Finance (biblioteca yfinance). Bolsa Mexicana con sufijo .MX (WALMEX.MX, AMXB.MX…).
- Indicadores: precio, cambio, medias móviles 20/50, RSI 14, volatilidad, máximo/mínimo de 52 semanas.
- Arkani explica los números en lenguaje claro.
- Portafolio de PRÁCTICA (simulado) en portafolio.json: "compra simulada 10 AAPL".
AVISO: es análisis informativo, NO asesoría financiera. Ningún modelo predice la bolsa de forma confiable.
Cualquier operación real la decide y la ejecuta una persona, con su casa de bolsa.
"""
import re
import json
import math
from pathlib import Path
from datetime import datetime

PORTAFOLIO = Path(__file__).resolve().parent / "portafolio.json"
AVISO = "\n\n⚠ Análisis informativo, no asesoría financiera. Las decisiones de inversión son tuyas."


def sma(v, n):
    return sum(v[-n:]) / n if len(v) >= n else None


def rsi(v, n=14):
    if len(v) <= n:
        return None
    g = [max(0, v[i] - v[i - 1]) for i in range(len(v) - n, len(v))]
    p = [max(0, v[i - 1] - v[i]) for i in range(len(v) - n, len(v))]
    ag, ap = sum(g) / n, sum(p) / n
    return 100.0 if ap == 0 else 100 - 100 / (1 + ag / ap)


def volatilidad(v, n=20):
    if len(v) <= n:
        return None
    r = [math.log(v[i] / v[i - 1]) for i in range(len(v) - n, len(v))]
    m = sum(r) / n
    return math.sqrt(sum((x - m) ** 2 for x in r) / (n - 1)) * math.sqrt(252) * 100


def precios(simbolo):
    import yfinance as yf
    h = yf.Ticker(simbolo).history(period="1y")
    if h.empty:
        raise ValueError(f"No encontré datos de {simbolo}")
    return [float(x) for x in h["Close"].tolist()]


def analizar(simbolo, cierre=None):
    v = cierre or precios(simbolo)
    s20, s50, r = sma(v, 20), sma(v, 50), rsi(v)
    tendencia = ("alcista" if s20 and s50 and s20 > s50 else "bajista" if s20 and s50 else "sin datos suficientes")
    zona = "sobrecompra" if r and r > 70 else "sobreventa" if r and r < 30 else "neutral"
    return {"simbolo": simbolo.upper(), "precio": round(v[-1], 2),
            "cambio_dia_pct": round((v[-1] / v[-2] - 1) * 100, 2) if len(v) > 1 else 0.0,
            "sma20": round(s20, 2) if s20 else None, "sma50": round(s50, 2) if s50 else None,
            "rsi14": round(r, 1) if r else None, "volatilidad_anual_pct": round(volatilidad(v) or 0, 1),
            "max_52s": round(max(v), 2), "min_52s": round(min(v), 2), "tendencia": tendencia, "rsi_zona": zona}


def _simbolos(texto):
    return [s for s in re.findall(r"\b[A-Z][A-Z0-9]{0,6}(?:\.[A-Z]{1,3})?(?:-USD)?\b", texto)
            if s not in {"RSI", "SMA", "AAA"}]


def simular(texto):
    m = re.search(r"(compra|vende)\w* simulad\w* (\d+(?:\.\d+)?) ([A-Z0-9\.\-]+)", texto, re.I)
    if not m:
        return None
    op, cant, sim = m.group(1).lower(), float(m.group(2)), m.group(3).upper()
    precio = precios(sim)[-1]
    port = json.loads(PORTAFOLIO.read_text()) if PORTAFOLIO.exists() else {"efectivo": 100000.0, "posiciones": {}, "historial": []}
    signo = 1 if op.startswith("compra") else -1
    tiene = port["posiciones"].get(sim, 0)
    if signo < 0 and tiene < cant:
        return f"📈 Simulación: no tienes {cant} {sim} (tienes {tiene})."
    if signo > 0 and port["efectivo"] < cant * precio:
        return "📈 Simulación: efectivo de práctica insuficiente."
    port["efectivo"] -= signo * cant * precio
    port["posiciones"][sim] = tiene + signo * cant
    port["historial"].append({"fecha": datetime.now().isoformat(timespec="seconds"), "op": op, "simbolo": sim,
                              "cantidad": cant, "precio": precio})
    PORTAFOLIO.write_text(json.dumps(port, indent=2))
    return (f"📈 SIMULACIÓN ({op}) {cant} {sim} a {precio:.2f}. Efectivo de práctica: {port['efectivo']:,.2f}"
            f"\n(Portafolio de práctica, no es dinero real.)")


def responder(texto, arkani=None):
    try:
        s = simular(texto)
        if s:
            return s
        sims = _simbolos(texto)
        if not sims:
            return "📈 Dime el símbolo, por ejemplo: «analiza AAPL» o «analiza WALMEX.MX»." + AVISO
        datos = [analizar(x) for x in sims[:3]]
    except ImportError:
        return "📈 Falta instalar yfinance (ver INSTALAR)."
    except Exception as e:
        return f"📈 No pude obtener datos: {e}"
    resumen = "\n".join(f"• {d['simbolo']}: {d['precio']} ({d['cambio_dia_pct']:+}% hoy) · tendencia {d['tendencia']} · "
                        f"RSI {d['rsi14']} ({d['rsi_zona']}) · volatilidad {d['volatilidad_anual_pct']}%/año" for d in datos)
    if arkani:
        explicacion = arkani("Explica en español, breve y claro, para un inversionista principiante, qué indican estos "
                             "datos técnicos (sin recomendar comprar ni vender): " + json.dumps(datos, ensure_ascii=False))
        resumen += "\n\n🧠 " + explicacion
    return "📈 " + resumen + AVISO
