#!/usr/bin/env python3
"""
arkani_negocios.py — herramienta de NEXUS-BUSINESS para el cerebro de Arkani
  analizar_mercado → corre trading_basico.py (venv de NEXUS-BUSINESS) y devuelve los NÚMEROS:
  indicadores + backtest. Arkani los explica; no da órdenes de compra/venta.
"""
import json
import os
import re
import subprocess
from pathlib import Path

B = Path(os.environ.get("ARKANI_DIR", "/opt/arkani/NEXUS")) / "NEXUS-BUSINESS"


def analizar_mercado(simbolo: str, dias: int = 730) -> str:
    """Analiza un activo financiero (accion, cripto, divisa) con datos reales de Yahoo: RSI, medias,
    MACD, Bollinger, volatilidad y un backtest simple contra comprar y mantener. Usala cuando pregunten
    por el comportamiento, tendencia o riesgo de un activo. No predice el futuro ni da ordenes.

    Args:
        simbolo: simbolo de Yahoo, por ejemplo BTC-USD, AAPL, MXN=X, ^MXX, GC=F
        dias: cuantos dias de historia usar (por defecto 730)
    """
    py, script = B / "venv/bin/python", B / "trading/trading_basico.py"
    if not script.exists():
        return "El kit de trading de NEXUS-BUSINESS no esta instalado (instalar_trading.sh)."
    s = str(simbolo).strip().upper()
    if not re.fullmatch(r"[\^A-Z0-9=.\-]{1,15}", s):
        return f"Simbolo no valido: {simbolo}"
    import datetime
    desde = (datetime.date.today() - datetime.timedelta(days=max(60, min(int(dias), 3650)))).isoformat()
    try:
        r = subprocess.run([str(py), str(script), "--simbolo", s, "--desde", desde],
                           cwd=str(script.parent), capture_output=True, text=True, timeout=150)
    except subprocess.TimeoutExpired:
        return "El analisis tardo demasiado (¿internet lento?)."
    m = re.search(r"📄 (\S+\.json)", r.stdout)
    if r.returncode != 0 or not m:
        return f"No pude analizar {s}: {((r.stderr or r.stdout).strip().splitlines() or ['?'])[-1][:300]}"
    d = json.loads(Path(m.group(1)).read_text(encoding="utf-8"))
    return json.dumps({"fuente": "Yahoo Finance via yfinance (NEXUS-BUSINESS)", "simbolo": s,
                       "indicadores": d["indicadores"], "backtest_cruce_medias": d["backtest"],
                       "grafica": d["grafica"], "aviso": "Analisis educativo; no es asesoria financiera."},
                      ensure_ascii=False)


analizar_mercado._arkani_timeout = 170
HERRAMIENTAS_NEGOCIOS = {"analizar_mercado": analizar_mercado}

if __name__ == "__main__":
    import sys
    print(analizar_mercado(sys.argv[1] if len(sys.argv) > 1 else "BTC-USD"))
