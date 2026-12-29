NAME = "LISTENER_EMA50"
ALIASES = ["ENOLA_EMA50"]
VERSION = 1
DESCRIPTION = "Sequenza di candele direzionali + inversione + chiusura oltre EMA"
REQUIRED_TFS = []
PARAMS = {
    "ema_period": {"type": "int", "default": 50, "min": 5, "label": "Periodo EMA"},
    "sequence_candles": {"type": "int", "default": 1, "min": 1, "label": "Candele sequenza"},
}


def build_signals(ctx):
    p = ctx.params
    df = ctx.bars()
    min_bars = 3 + max(1, int(p["sequence_candles"]))
    if len(df) < min_bars:
        return []
    d = df.reset_index(drop=True).copy()
    d["ema"] = ctx.ind.ema(d["Close"].astype(float), p["ema_period"])
    seq = int(p["sequence_candles"])
    signals = []
    for i in range(min_bars, len(d)):
        w = d.iloc[:i]
        ok_buy = all(float(w["Close"].iloc[-s]) > float(w["Open"].iloc[-s]) for s in range(3, 3 + seq))
        if ok_buy and float(w["Close"].iloc[-2]) < float(w["Open"].iloc[-2]) and float(w["Close"].iloc[-1]) > float(w["Open"].iloc[-1]):
            if float(w["Close"].iloc[-1]) > float(w["Open"].iloc[-2]) and float(w["ema"].iloc[-1]) < float(w["Close"].iloc[-1]):
                signals.append({"dt": d.loc[i, "dt"], "side": "BUY"})
                continue
        ok_sell = all(float(w["Close"].iloc[-s]) < float(w["Open"].iloc[-s]) for s in range(3, 3 + seq))
        if ok_sell and float(w["Close"].iloc[-2]) > float(w["Open"].iloc[-2]) and float(w["Close"].iloc[-1]) < float(w["Open"].iloc[-1]):
            if (float(w["Close"].iloc[-1]) < float(w["Open"].iloc[-2])
                    and float(w["Open"].iloc[-1]) > float(w["Close"].iloc[-2])
                    and float(w["ema"].iloc[-1]) > float(w["Close"].iloc[-1])):
                signals.append({"dt": d.loc[i, "dt"], "side": "SELL"})
    return signals