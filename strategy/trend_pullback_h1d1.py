import pandas as pd

NAME = "PULLBACK_ON_TREND"
ALIASES = ["TREND_PULLBACK", "H1_D1_PULLBACK"]
VERSION = 1
DESCRIPTION = "Trend allineato H1+D1 (EMA25/100 + ADX) con pullback di una candela contraria"
REQUIRED_TFS = ["H1", "D1"]
PARAMS = {
    "ema_fast": {"type": "int", "default": 25, "min": 2, "label": "EMA veloce"},
    "ema_slow": {"type": "int", "default": 100, "min": 3, "label": "EMA lenta"},
    "adx_period": {"type": "int", "default": 14, "min": 2, "label": "Periodo ADX"},
    "adx_min": {"type": "float", "default": 20.0, "min": 0.0, "label": "Forza ADX minima"},
    "require_di": {"type": "bool", "default": True, "label": "Richiedi allineamento DI"},
    "strict_opposite": {"type": "bool", "default": True, "label": "Candela contraria stretta"},
}


def _trend_state(ctx, df, p):
    if df.empty:
        return pd.DataFrame(columns=["dt", "state"])
    close = df["Close"].astype(float)
    ef = ctx.ind.ema(close, p["ema_fast"])
    es = ctx.ind.ema(close, p["ema_slow"])
    pdi, mdi, adx = ctx.ind.adx(df["High"], df["Low"], close, p["adx_period"])
    states = []
    for i in range(len(df)):
        strong = adx.iloc[i] >= p["adx_min"]
        up = strong and (ef.iloc[i] > es.iloc[i])
        dn = strong and (ef.iloc[i] < es.iloc[i])
        if p["require_di"]:
            up = up and (pdi.iloc[i] > mdi.iloc[i])
            dn = dn and (mdi.iloc[i] > pdi.iloc[i])
        states.append("UP" if up else ("DOWN" if dn else "FLAT"))
    return pd.DataFrame({"dt": df["dt"], "state": states})


def build_signals(ctx):
    p = ctx.params
    main = ctx.bars()
    h1 = ctx.bars("H1")
    d1 = ctx.bars("D1")
    if h1.empty or d1.empty or len(main) < 2:
        return []
    merged = pd.merge_asof(_trend_state(ctx, h1, p).sort_values("dt"),
                           _trend_state(ctx, d1, p).sort_values("dt"),
                           on="dt", direction="backward", suffixes=("_h1", "_d1"))
    aligned = pd.merge_asof(main.sort_values("dt"), merged, on="dt", direction="backward").reset_index(drop=True)
    signals = []
    for i in range(len(aligned) - 1):
        o_p, c_p = float(aligned.loc[i, "Open"]), float(aligned.loc[i, "Close"])
        if aligned.loc[i, "state_h1"] == "UP" and aligned.loc[i, "state_d1"] == "UP":
            if (c_p < o_p) if p["strict_opposite"] else (c_p <= o_p):
                signals.append({"dt": aligned.loc[i + 1, "dt"], "side": "BUY"})
        elif aligned.loc[i, "state_h1"] == "DOWN" and aligned.loc[i, "state_d1"] == "DOWN":
            if (c_p > o_p) if p["strict_opposite"] else (c_p >= o_p):
                signals.append({"dt": aligned.loc[i + 1, "dt"], "side": "SELL"})
    return signals