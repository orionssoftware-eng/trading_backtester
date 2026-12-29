NAME = "TF_TREND_SLTP"
ALIASES = ["TF_CUSTOM_SLTP"]
VERSION = 1
DESCRIPTION = "Trend EMA + breakout con SL/TP espliciti da ATR e struttura recente"
REQUIRED_TFS = []
PARAMS = {
    "ema_fast": {"type": "int", "default": 20, "min": 2, "label": "EMA veloce"},
    "ema_slow": {"type": "int", "default": 50, "min": 3, "label": "EMA lenta"},
    "atr_period": {"type": "int", "default": 14, "min": 2, "label": "Periodo ATR"},
    "tp_mult": {"type": "float", "default": 1.8, "min": 0.1, "label": "Moltiplicatore TP"},
    "min_bars": {"type": "int", "default": 70, "min": 10, "label": "Barre minime"},
}


def build_signals(ctx):
    p = ctx.params
    df = ctx.bars()
    if len(df) < int(p["min_bars"]):
        return []
    d = df.reset_index(drop=True)
    o, h, l, c = (d[k].astype(float) for k in ("Open", "High", "Low", "Close"))
    ema_fast = ctx.ind.ema(c, p["ema_fast"])
    ema_slow = ctx.ind.ema(c, p["ema_slow"])
    atr = ctx.ind.atr(h, l, c, p["atr_period"]).bfill()
    signals = []
    for i in range(4, len(d) - 1):
        cur_atr = float(atr.iloc[i])
        if cur_atr <= 0:
            continue
        entry_price = float(o.iloc[i + 1])
        if ema_fast.iloc[i] > ema_slow.iloc[i] and c.iloc[i] > ema_slow.iloc[i] and c.iloc[i] > o.iloc[i]:
            if (c.iloc[i - 2] < o.iloc[i - 2] or c.iloc[i - 1] < o.iloc[i - 1]) and c.iloc[i] > h.iloc[i - 1]:
                sl = min(float(l.iloc[i - 2: i + 1].min()), entry_price - cur_atr)
                if sl < entry_price:
                    signals.append({"dt": d.loc[i + 1, "dt"], "side": "BUY", "sl": sl,
                                    "tp": entry_price + p["tp_mult"] * (entry_price - sl)})
        elif ema_fast.iloc[i] < ema_slow.iloc[i] and c.iloc[i] < ema_slow.iloc[i] and c.iloc[i] < o.iloc[i]:
            if (c.iloc[i - 2] > o.iloc[i - 2] or c.iloc[i - 1] > o.iloc[i - 1]) and c.iloc[i] < l.iloc[i - 1]:
                sl = max(float(h.iloc[i - 2: i + 1].max()), entry_price + cur_atr)
                if sl > entry_price:
                    signals.append({"dt": d.loc[i + 1, "dt"], "side": "SELL", "sl": sl,
                                    "tp": entry_price - p["tp_mult"] * (sl - entry_price)})
    return signals