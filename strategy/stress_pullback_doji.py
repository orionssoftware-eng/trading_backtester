NAME = "STRESS_PULLBACK_DOJI"
ALIASES = ["STRESS_DOJI"]
VERSION = 1
DESCRIPTION = "Trend EMA + pullback 2-5 barre con candele bodyless + conferma RSI/MACD"
REQUIRED_TFS = []
PARAMS = {
    "ema_fast": {"type": "int", "default": 20, "min": 2, "label": "EMA veloce"},
    "ema_slow": {"type": "int", "default": 50, "min": 3, "label": "EMA lenta"},
    "rsi_period": {"type": "int", "default": 14, "min": 2, "label": "Periodo RSI"},
    "rsi_overbought": {"type": "float", "default": 65.0, "min": 50, "max": 100, "label": "RSI ipercomprato"},
    "rsi_oversold": {"type": "float", "default": 35.0, "min": 0, "max": 50, "label": "RSI ipervenduto"},
    "min_bars": {"type": "int", "default": 70, "min": 10, "label": "Barre minime"},
    "body_ratio": {"type": "float", "default": 0.10, "min": 0.0, "max": 1.0, "label": "Rapporto body/range doji"},
    "against_min": {"type": "int", "default": 1, "min": 0, "label": "Candele contro min"},
    "against_max": {"type": "int", "default": 2, "min": 0, "label": "Candele contro max"},
}


def build_signals(ctx):
    p = ctx.params
    df = ctx.bars()
    if len(df) < int(p["min_bars"]):
        return []
    d = df.reset_index(drop=True)
    close, open_p = d["Close"].astype(float), d["Open"].astype(float)
    ema_fast = ctx.ind.ema(close, p["ema_fast"])
    ema_slow = ctx.ind.ema(close, p["ema_slow"])
    rsi = ctx.ind.rsi(close, p["rsi_period"])
    macd, sig, hist = ctx.ind.macd(close)
    signals = []
    for i in range(3, len(d) - 1):
        for win_len in (4, 5):
            start_w = i - win_len + 1
            if start_w < 1:
                continue
            up_t = ema_fast.iloc[i] > ema_slow.iloc[i] and close.iloc[i] > ema_slow.iloc[i]
            dn_t = ema_fast.iloc[i] < ema_slow.iloc[i] and close.iloc[i] < ema_slow.iloc[i]
            if not up_t and not dn_t:
                continue
            pull = d.iloc[start_w + 1: i + 1]
            if len(pull) not in (2, 3, 4):
                continue
            bodyless = sum(
                1 for _, r in pull.iterrows()
                if (float(r["High"]) - float(r["Low"])) <= 0
                or (abs(float(r["Close"]) - float(r["Open"])) / (float(r["High"]) - float(r["Low"]))) <= p["body_ratio"])
            if bodyless < 1:
                continue
            if (up_t and close.iloc[start_w] > open_p.iloc[start_w] and rsi.iloc[start_w] >= p["rsi_overbought"]
                    and macd.iloc[start_w] > sig.iloc[start_w] and hist.iloc[start_w] >= hist.iloc[start_w - 1]):
                against = sum(1 for _, r in pull.iterrows() if float(r["Close"]) < float(r["Open"]))
                if p["against_min"] <= against <= p["against_max"]:
                    signals.append({"dt": d.loc[i + 1, "dt"], "side": "BUY"})
                    break
            if (dn_t and close.iloc[start_w] < open_p.iloc[start_w] and rsi.iloc[start_w] <= p["rsi_oversold"]
                    and macd.iloc[start_w] < sig.iloc[start_w] and hist.iloc[start_w] <= hist.iloc[start_w - 1]):
                against = sum(1 for _, r in pull.iterrows() if float(r["Close"]) > float(r["Open"]))
                if p["against_min"] <= against <= p["against_max"]:
                    signals.append({"dt": d.loc[i + 1, "dt"], "side": "SELL"})
                    break
    return signals