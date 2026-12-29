
---

# 2) `strategy/_template.py`

```python
"""Template: copiare in un nuovo file senza underscore iniziale e compilare."""
import pandas as pd  # noqa: F401  (utile per merge/rollig personali)

NAME = "MIA_STRATEGIA"
VERSION = 1
DESCRIPTION = "Incrocio EMA veloce/lenta con ingresso sulla barra successiva"
REQUIRED_TFS = []          # es. ["H1", "D1"] se servi più TF
PARAMS = {
    "ema_fast": {"type": "int", "default": 20, "min": 2, "max": 400, "label": "EMA veloce"},
    "ema_slow": {"type": "int", "default": 50, "min": 3, "max": 800, "label": "EMA lenta"},
}


def build_signals(ctx):
    df = ctx.bars()                      # TF principale, già filtrato per date
    p = ctx.params
    if len(df) < p["ema_slow"] + 2:
        return []
    close = df["Close"].astype(float)
    fast = ctx.ind.ema(close, p["ema_fast"])
    slow = ctx.ind.ema(close, p["ema_slow"])

    signals = []
    for i in range(1, len(df) - 1):      # -1: l'ingresso avviene su i+1
        if fast.iloc[i - 1] <= slow.iloc[i - 1] and fast.iloc[i] > slow.iloc[i]:
            signals.append({"dt": df.loc[i + 1, "dt"], "side": "BUY"})
        elif fast.iloc[i - 1] >= slow.iloc[i - 1] and fast.iloc[i] < slow.iloc[i]:
            signals.append({"dt": df.loc[i + 1, "dt"], "side": "SELL"})
    return signals