#!/usr/bin/env python3
"""
trading_basico.py — NEXUS-BUSINESS · análisis técnico + backtest + opinión de Arkani
====================================================================================
1) Descarga precios (yfinance; Yahoo, uso personal) o usa datos de prueba (--demo).
2) Calcula indicadores con `ta`: RSI 14, SMA 20/50, MACD, Bandas de Bollinger, ATR.
3) Backtest de una estrategia simple (cruce de medias) con backtesting.py vs. comprar y mantener.
4) (--arkani) le pasa el RESUMEN en números a Arkani para que lo explique y señale riesgos.

Reglas del módulo:
  - Es SIMULACIÓN y ANÁLISIS. No hay conexión a brokers ni órdenes reales.
  - Un backtest bueno NO garantiza ganancias (sobreajuste, comisiones, deslizamiento).
  - Arkani no da órdenes de compra/venta: explica y advierte. La decisión es del usuario.

  ../venv/bin/python trading_basico.py --simbolo BTC-USD --desde 2024-01-01 --arkani
  ../venv/bin/python trading_basico.py --simbolo AAPL --rapida 10 --lenta 30
  ../venv/bin/python trading_basico.py --demo                 (sin internet, para probar)
"""
import argparse
import datetime
import json
import os
import sys

import numpy as np
import pandas as pd
import ta
from backtesting import Backtest, Strategy
from backtesting.lib import crossover

AQUI = os.path.dirname(os.path.abspath(__file__))
REPORTES = os.path.join(AQUI, "reportes")


def precios(simbolo, desde, demo):
    if demo:
        rng = np.random.default_rng(7)
        n = 600
        cierre = 100 * np.exp(np.cumsum(rng.normal(0.0004, 0.02, n)))
        idx = pd.bdate_range("2024-01-01", periods=n)
        abre = cierre * (1 + rng.normal(0, 0.005, n))
        return pd.DataFrame({"Open": abre, "High": np.maximum(abre, cierre) * 1.01,
                             "Low": np.minimum(abre, cierre) * 0.99, "Close": cierre,
                             "Volume": rng.integers(1e5, 1e6, n)}, index=idx)
    import yfinance as yf
    df = yf.download(simbolo, start=desde, progress=False, auto_adjust=True)
    if df.empty:
        sys.exit(f"Sin datos para {simbolo} (¿símbolo correcto? ¿internet?)")
    if isinstance(df.columns, pd.MultiIndex):        # yfinance 1.x devuelve columnas (campo, símbolo)
        df.columns = df.columns.get_level_values(0)
    return df[["Open", "High", "Low", "Close", "Volume"]].dropna()


def indicadores(df):
    c = df["Close"]
    bb = ta.volatility.BollingerBands(c, window=20, window_dev=2)
    macd = ta.trend.MACD(c)
    u = {
        "precio": c.iloc[-1],
        "cambio_30d_pct": 100 * (c.iloc[-1] / c.iloc[-31] - 1) if len(c) > 31 else None,
        "rsi14": ta.momentum.RSIIndicator(c, 14).rsi().iloc[-1],
        "sma20": c.rolling(20).mean().iloc[-1],
        "sma50": c.rolling(50).mean().iloc[-1],
        "macd": macd.macd().iloc[-1], "macd_senal": macd.macd_signal().iloc[-1],
        "bollinger_sup": bb.bollinger_hband().iloc[-1], "bollinger_inf": bb.bollinger_lband().iloc[-1],
        "atr14_pct": 100 * ta.volatility.AverageTrueRange(df["High"], df["Low"], c, 14)
                     .average_true_range().iloc[-1] / c.iloc[-1],
        "volatilidad_anual_pct": 100 * c.pct_change().std() * (252 ** 0.5),
    }
    return {k: (round(float(v), 4) if v is not None else None) for k, v in u.items()}


class CruceMedias(Strategy):
    rapida, lenta = 20, 50

    def init(self):
        c = pd.Series(self.data.Close)
        self.r = self.I(lambda: c.rolling(self.rapida).mean().values)
        self.l = self.I(lambda: c.rolling(self.lenta).mean().values)

    def next(self):
        if crossover(self.r, self.l):
            self.position.close(); self.buy()
        elif crossover(self.l, self.r):
            self.position.close()


def backtest(df, rapida, lenta, comision):
    bt = Backtest(df, CruceMedias, cash=10_000, commission=comision, finalize_trades=True)
    s = bt.run(rapida=rapida, lenta=lenta)
    res = {k: s.get(k) for k in ("Return [%]", "Buy & Hold Return [%]", "Max. Drawdown [%]",
                                  "# Trades", "Win Rate [%]", "Sharpe Ratio")}
    return {k: (round(float(v), 2) if v is not None and v == v else None) for k, v in res.items()}, bt


def opinion_arkani(simbolo, ind, bt):
    sys.path.insert(0, os.path.dirname(AQUI))
    from arkani_cliente import preguntar
    texto = (f"Eres el analista de NEXUS-BUSINESS. Datos CALCULADOS (no los cambies) de {simbolo}:\n"
             f"Indicadores: {json.dumps(ind, ensure_ascii=False)}\n"
             f"Backtest cruce de medias (comisión incluida): {json.dumps(bt, ensure_ascii=False)}\n"
             "Explica en español, en 6-10 líneas: qué indican RSI, medias, MACD y Bollinger; si la estrategia "
             "le ganó o no a comprar y mantener; y los RIESGOS (volatilidad, drawdown, sobreajuste). "
             "No des órdenes de compra o venta ni prometas ganancias: termina con 'La decisión es tuya'.")
    return preguntar(texto, timeout=900)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--simbolo", default="BTC-USD")
    ap.add_argument("--desde", default=(datetime.date.today() - datetime.timedelta(days=730)).isoformat())
    ap.add_argument("--rapida", type=int, default=20)
    ap.add_argument("--lenta", type=int, default=50)
    ap.add_argument("--comision", type=float, default=0.002, help="0.002 = 0.2 %% por operación")
    ap.add_argument("--demo", action="store_true", help="datos simulados, sin internet")
    ap.add_argument("--arkani", action="store_true", help="pedir explicación a Arkani")
    a = ap.parse_args()
    simbolo = "DEMO" if a.demo else a.simbolo
    df = precios(a.simbolo, a.desde, a.demo)
    ind = indicadores(df)
    res, bt = backtest(df, a.rapida, a.lenta, a.comision)
    os.makedirs(REPORTES, exist_ok=True)
    base = os.path.join(REPORTES, f"{simbolo}_{datetime.datetime.now():%Y%m%d_%H%M}")
    bt.plot(filename=base + ".html", open_browser=False)
    print(f"== {simbolo} · {len(df)} días · {df.index[0]:%Y-%m-%d} a {df.index[-1]:%Y-%m-%d}")
    for k, v in ind.items():
        print(f"  {k:22} {v}")
    print(f"== Backtest cruce SMA {a.rapida}/{a.lenta} (comisión {a.comision * 100:.1f} %)")
    for k, v in res.items():
        print(f"  {k:22} {v}")
    salida = {"simbolo": simbolo, "indicadores": ind, "backtest": res, "grafica": base + ".html"}
    if a.arkani:
        print("== Arkani (puede tardar ~1 min)…")
        salida["arkani"] = opinion_arkani(simbolo, ind, res)
        print(salida["arkani"])
    json.dump(salida, open(base + ".json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"📄 {base}.json  ·  📈 {base}.html\n⚠ Simulación y análisis educativo: no es asesoría financiera.")


if __name__ == "__main__":
    main()
