"""
Dukascopy Backtest Engine
- Strategie ESTERNE in cartella strategy/ (contract NAME/VERSION/DESCRIPTION/REQUIRED_TFS/PARAMS/build_signals)
- Cache TF: modulo originale (RAW sempre necessario)
- Esecuzione BAR oppure TICK (ibrida)
- Capitale / Leva / Prop | Costi: slippage entry, commissioni, swap
- Report CSV operazioni con MAE
"""

import argparse
import csv
import importlib.util
import itertools
import json
import os
import sys
import time
import warnings
from datetime import datetime
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

os.environ["TF_CPP_MIN_LOG_LEVEL"] = "3"
os.environ["TF_ENABLE_ONEDNN_OPTS"] = "0"
warnings.simplefilter("ignore")

import numpy as np
import pandas as pd
from dukascopy_cache import load_dukascopy_tf_hybrid, iter_raw_tick_chunks

EXIT_OK = 0
EXIT_GENERIC = 1
EXIT_DATA_MISSING = 2

USE_COLORS = True
RAW_DATA_DIR = Path(r"C:\trading\dukascopy\download")
STRATEGY_DIR = Path(__file__).resolve().parent / "strategy"


def _enable_windows_ansi():
    if os.name == "nt":
        try:
            import ctypes
            k = ctypes.windll.kernel32
            h = k.GetStdHandle(-11)
            mode = ctypes.c_ulong()
            if k.GetConsoleMode(h, ctypes.byref(mode)):
                k.SetConsoleMode(h, mode.value | 0x0004)
        except Exception:
            pass


_enable_windows_ansi()

RESET = "\033[0m"
BOLD = "\033[1m"
DIM = "\033[2m"
GREEN = "\033[92m"
RED = "\033[91m"
YELLOW = "\033[93m"
CYAN = "\033[96m"
MAGENTA = "\033[95m"
WHITE = "\033[97m"


def paint(text, color):
    return str(text) if not USE_COLORS else f"{color}{text}{RESET}"


# =====================================================================
# CONFIGURAZIONE
# =====================================================================
ENABLE_MASSIVE_TEST = True
MASSIVE_TIMEFRAMES = ["M5", "M15", "H1"]
MASSIVE_RESULTS_CSV_DIR = r"C:\trading\dukascopy\reports"
CACHE_DIR = r"C:\trading\dukascopy\cache"

FORCE_REBUILD_TICK_CACHE = False
SPREAD_SPIKE_MULT = 5.0
DROP_SPREAD_SPIKES = False
TICK_CHUNKSIZE = 500_000

ACTIVE_SYMBOL = "EURUSD"

SYMBOL_CONFIGS = {
    "EURUSD": {"csv_path": r"C:\trading\dukascopy\data\eurusd.csv", "spread_price": 0.00015, "point": 0.00001, "digits": 5, "point_value_per_lot": 100000.0, "fixed_lot": 0.10},
    "GBPUSD": {"csv_path": r"C:\trading\dukascopy\data\gbpusd.csv", "spread_price": 0.00018, "point": 0.00001, "digits": 5, "point_value_per_lot": 100000.0, "fixed_lot": 0.10},
    "USDJPY": {"csv_path": r"C:\trading\dukascopy\data\usdjpy.csv", "spread_price": 0.018, "point": 0.001, "digits": 3, "point_value_per_lot": 700.0, "fixed_lot": 0.10},
    "XAGUSD": {"csv_path": r"C:\trading\dukascopy\data\xagusd.csv", "spread_price": 0.03, "point": 0.001, "digits": 3, "point_value_per_lot": 5000.0, "fixed_lot": 0.05},
    "XAUUSD": {"csv_path": r"C:\trading\dukascopy\data\xauusd.csv", "spread_price": 0.25, "point": 0.01, "digits": 2, "point_value_per_lot": 100.0, "fixed_lot": 0.02},
    "USA30IDXUSD": {"csv_path": r"C:\trading\dukascopy\data\usa30idxusd.csv", "spread_price": 1.50, "point": 0.01, "digits": 2, "point_value_per_lot": 1.0, "fixed_lot": 0.20},
    "USA500IDXUSD": {"csv_path": r"C:\trading\dukascopy\data\usa500idxusd.csv", "spread_price": 0.60, "point": 0.01, "digits": 2, "point_value_per_lot": 1.0, "fixed_lot": 0.02},
    "USATECHIDXUSD": {"csv_path": r"C:\trading\dukascopy\data\usatechidxusd.csv", "spread_price": 1.20, "point": 0.01, "digits": 2, "point_value_per_lot": 1.0, "fixed_lot": 0.02},
    "VOLIDXUSD": {"csv_path": r"C:\trading\dukascopy\data\volidxusd.csv", "spread_price": 0.50, "point": 0.01, "digits": 2, "point_value_per_lot": 1.0, "fixed_lot": 0.10},
    "DEUIDXEUR": {"csv_path": r"C:\trading\dukascopy\data\deuidxeur.csv", "spread_price": 0.50, "point": 0.01, "digits": 2, "point_value_per_lot": 1.0, "fixed_lot": 0.50},
    "GBRIDXGBP": {"csv_path": r"C:\trading\dukascopy\data\gbridxgbp.csv", "spread_price": 1.00, "point": 0.01, "digits": 2, "point_value_per_lot": 1.0, "fixed_lot": 0.10},
    "ITAIDXEUR": {"csv_path": r"C:\trading\dukascopy\data\itaidxeur.csv", "spread_price": 5.00, "point": 0.01, "digits": 2, "point_value_per_lot": 1.0, "fixed_lot": 0.10},
    "BRENTCMDUSD": {"csv_path": r"C:\trading\dukascopy\data\brentcmdusd.csv", "spread_price": 0.05, "point": 0.01, "digits": 2, "point_value_per_lot": 1000.0, "fixed_lot": 0.10},
    "GASCMDUSD": {"csv_path": r"C:\trading\dukascopy\data\gascmdusd.csv", "spread_price": 0.01, "point": 0.001, "digits": 3, "point_value_per_lot": 10000.0, "fixed_lot": 0.10},
    "LIGHTCMDUSD": {"csv_path": r"C:\trading\dukascopy\data\lightcmdusd.csv", "spread_price": 0.05, "point": 0.01, "digits": 2, "point_value_per_lot": 1000.0, "fixed_lot": 0.10},
    "COPPERCMDUSD": {"csv_path": r"C:\trading\dukascopy\data\coppercmdusd.csv", "spread_price": 0.005, "point": 0.0001, "digits": 4, "point_value_per_lot": 25000.0, "fixed_lot": 0.10},
    "COFFEECMDUSX": {"csv_path": r"C:\trading\dukascopy\data\coffeecmdusx.csv", "spread_price": 0.50, "point": 0.01, "digits": 2, "point_value_per_lot": 375.0, "fixed_lot": 0.10},
    "COTTONCMDUSX": {"csv_path": r"C:\trading\dukascopy\data\cottoncmdusx.csv", "spread_price": 0.20, "point": 0.01, "digits": 2, "point_value_per_lot": 500.0, "fixed_lot": 0.10},
    "BTCUSD": {"csv_path": r"C:\trading\dukascopy\data\btcusd.csv", "spread_price": 20.0, "point": 0.01, "digits": 2, "point_value_per_lot": 1.0, "fixed_lot": 0.05},
    "ETHUSD": {"csv_path": r"C:\trading\dukascopy\data\ethusd.csv", "spread_price": 1.50, "point": 0.01, "digits": 2, "point_value_per_lot": 1.0, "fixed_lot": 0.20},
    "LTCUSD": {"csv_path": r"C:\trading\dukascopy\data\ltcusd.csv", "spread_price": 0.20, "point": 0.01, "digits": 2, "point_value_per_lot": 1.0, "fixed_lot": 1.00},
    "XLMUSD": {"csv_path": r"C:\trading\dukascopy\data\xlmusd.csv", "spread_price": 0.001, "point": 0.0001, "digits": 4, "point_value_per_lot": 1.0, "fixed_lot": 100.0},
}

SIGNAL_TIMEFRAME = "M15"

INITIAL_BALANCE = 100000.0
LEVERAGE = 50

PROP_MODE = False
PROP_DAILY_DD_PCT = None
PROP_MAX_DD_PCT = None
PROP_DD_TRAILING = True
PROP_CONSISTENCY_PCT = None
PROP_TARGET_PCT = None
PROP_MAX_FLOATING_PCT = None

TP_PERCENT = 1.5
MAX_SPREAD_POINTS = 1000.0
ENABLE_NEXT_CANDLE_PROFIT = False
NEXT_CANDLE_WAIT_BARS = 1

LOT_SIZING_MODE = "FIXED"
RISK_PERCENT = 0.25
DEFAULT_FIXED_LOT = 0.10
TRADE_MODE = "NORMAL"

ENABLE_SL_REVERSAL = False
SL_REVERSAL_THRESHOLD = 0.90
SL_REVERSAL_LOT_MULTIPLIER = 2.0
ENABLE_TP_SL_STEP_5PCT = False
TP_SL_STEP_PCT = 0.05

EXECUTION_MODE = "BAR"
SLIPPAGE_POINTS = 0.0
COMMISSION_PER_LOT_SIDE = 0.0
SWAP_LONG_PER_LOT_NIGHT = 0.0
SWAP_SHORT_PER_LOT_NIGHT = 0.0
SWAP_ROLLOVER_HOUR = 22

STRATEGY_NAME = "STRESS_PULLBACK_DOJI"

SINGLE_REPORT_ENABLED = False
REPORT_CSV_SEP = ";"
REPORT_MAX_STEM = 180
DD_MEASURE_NOTE = "MAE: peggior PnL flottante (swap e commissioni inclusi), valori negativi"

_SILENT_TRADE_LOGS = False
_SILENT_CACHE_LOGS = False
_AUTO_CACHE_BUILT_COUNT = 0
_RAM_TF_CACHE: dict[str, pd.DataFrame] = {}
_NS_DAY = 86_400_000_000_000


def log_msg(msg, color=None, force=False):
    if _SILENT_TRADE_LOGS and not force:
        return
    ts = datetime.now().strftime("[%Y-%m-%d %H:%M:%S]")
    print(f"{paint(ts, DIM)} {paint(msg, color) if color else msg}", flush=True)


def emit_progress(phase, current, total, detail=""):
    total = max(1, int(total))
    current = max(0, min(int(current), total))
    pct = current / total * 100.0
    print(f"[PROG] phase={phase}|cur={current}|tot={total}|pct={pct:.1f}|detail={detail.replace('|', '/').strip()}", flush=True)


def fmt_dt(v):
    if v is None or pd.isna(v):
        return "N/A"
    return pd.Timestamp(v).strftime("%Y-%m-%d %H:%M:%S")


def get_symbol_config(name):
    sym = str(name).strip().upper()
    if sym not in SYMBOL_CONFIGS:
        raise ValueError(f"Simbolo '{name}' non presente in SYMBOL_CONFIGS.")
    cfg = dict(SYMBOL_CONFIGS[sym])
    cfg["symbol"] = sym
    return cfg


# =====================================================================
# RAW
# =====================================================================
def _is_anomaly_file(p: Path) -> bool:
    n = p.name.lower()
    return n.startswith("anomalies_") or n.startswith("anomaly_") or "_anomalies" in n


def resolve_raw_csv(symbol, configured_path=None, raw_dir=None):
    sym = str(symbol).strip().lower()
    base = Path(raw_dir) if raw_dir else RAW_DATA_DIR
    cands = []
    if configured_path:
        p = Path(configured_path)
        try:
            if p.is_file() and p.stat().st_size > 0 and not _is_anomaly_file(p):
                cands.append((4, p))
        except OSError:
            pass
    direct = base / f"{sym}.csv"
    try:
        if direct.is_file() and direct.stat().st_size > 0:
            cands.append((4, direct))
    except OSError:
        pass
    if base.is_dir():
        for p in base.rglob("*.csv"):
            try:
                if _is_anomaly_file(p) or not p.is_file() or p.stat().st_size == 0:
                    continue
            except OSError:
                continue
            n = p.name.lower()
            if sym not in n:
                continue
            cands.append(((2 if n.startswith(sym) else 1) + (1 if "tick" in n else 0), p))
    if not cands:
        return None
    best = max(cands, key=lambda t: (t[0], t[1].stat().st_size, t[1].stat().st_mtime_ns))
    return str(best[1])


def log_missing_raw(sym, tick_mode=False):
    log_msg(f"[ERROR] {sym}: nessun CSV tick trovato in {RAW_DATA_DIR}", RED, force=True)
    if tick_mode:
        log_msg("[HINT] Esecuzione TICK: colonne attese timestamp, askPrice, bidPrice.", YELLOW, force=True)


def load_tf_direct_from_ticks(cfg, tf, force_rebuild=None, silent_build=None):
    global _AUTO_CACHE_BUILT_COUNT
    eff_force = FORCE_REBUILD_TICK_CACHE if force_rebuild is None else bool(force_rebuild)
    eff_silent = _SILENT_CACHE_LOGS if silent_build is None else bool(silent_build)
    resolved = resolve_raw_csv(cfg["symbol"], cfg.get("csv_path"), RAW_DATA_DIR)
    df_tf, meta = load_dukascopy_tf_hybrid(
        csv_path=resolved, symbol=cfg["symbol"], tf=tf, cache_dir=CACHE_DIR,
        memory_cache=_RAM_TF_CACHE, force_rebuild=eff_force,
        spread_spike_mult=SPREAD_SPIKE_MULT, drop_spread_spikes=DROP_SPREAD_SPIKES,
        chunksize=TICK_CHUNKSIZE)
    if meta.get("cache") == "miss_built_from_ticks":
        _AUTO_CACHE_BUILT_COUNT += 1
    if not eff_silent and meta.get("cache") == "miss_built_from_ticks":
        log_msg(f"[CACHE BUILD] {cfg['symbol']} {tf} da tick ({meta.get('ticks', 0)}) -> {meta.get('path')}", YELLOW, force=True)
    return df_tf


def apply_date_range_filter(df_tf, date_from=None, date_to=None):
    if df_tf.empty or (not date_from and not date_to):
        return df_tf
    d = pd.to_datetime(df_tf["dt"])
    mask = pd.Series(True, index=df_tf.index)
    if date_from:
        mask &= d >= pd.Timestamp(date_from)
    if date_to:
        mask &= d <= (pd.Timestamp(date_to) + pd.Timedelta(days=1) - pd.Timedelta(seconds=1))
    return df_tf.loc[mask].reset_index(drop=True)


def estimate_total_ticks(csv_path, sample_rows=200_000):
    p = Path(csv_path)
    size = p.stat().st_size
    try:
        df = pd.read_csv(p, nrows=sample_rows)
        n = len(df)
        if n == 0:
            return 0
        with open(p, "rb") as f:
            head = f.read(2_000_000)
        lines = head.count(b"\n")
        bpr = (len(head) / lines) if lines > 1 else max(1.0, len(df.to_csv(index=False).encode()) / n)
        return max(n, int(size / max(1.0, bpr)))
    except Exception:
        return max(1, size // 40)


# =====================================================================
# LIBRERIA INDICATORI UFFICIALE (ctx.ind)
# =====================================================================
class _Indicators:
    @staticmethod
    def ema(series, span):
        return series.astype(float).ewm(span=int(span), adjust=False).mean()

    @staticmethod
    def sma(series, n):
        return series.astype(float).rolling(int(n)).mean()

    @staticmethod
    def rsi(series, period=14):
        c = series.astype(float)
        d = c.diff()
        gain = d.clip(lower=0.0).ewm(alpha=1.0 / period, adjust=False).mean()
        loss = (-d).clip(lower=0.0).ewm(alpha=1.0 / period, adjust=False).mean()
        rs = gain / loss.replace(0, float("nan"))
        return (100.0 - (100.0 / (1.0 + rs))).fillna(50.0)

    @staticmethod
    def macd(series, fast=12, slow=26, signal=9):
        c = series.astype(float)
        m = c.ewm(span=fast, adjust=False).mean() - c.ewm(span=slow, adjust=False).mean()
        s = m.ewm(span=signal, adjust=False).mean()
        return m, s, m - s

    @staticmethod
    def adx(high, low, close, period=14):
        h, l, c = high.astype(float), low.astype(float), close.astype(float)
        ph, pl, pc = h.shift(1), l.shift(1), c.shift(1)
        tr = pd.concat([(h - l).abs(), (h - pc).abs(), (l - pc).abs()], axis=1).max(axis=1)
        up, dn = h - ph, pl - l
        pdm, mdm = pd.Series(0.0, index=c.index), pd.Series(0.0, index=c.index)
        pdm[(up > dn) & (up > 0)] = up
        mdm[(dn > up) & (dn > 0)] = dn
        atr = tr.ewm(alpha=1.0 / period, adjust=False).mean()
        pdi = 100.0 * (pdm.ewm(alpha=1.0 / period, adjust=False).mean() / atr.replace(0, float("nan")))
        mdi = 100.0 * (mdm.ewm(alpha=1.0 / period, adjust=False).mean() / atr.replace(0, float("nan")))
        dx = 100.0 * ((pdi - mdi).abs() / (pdi + mdi).replace(0, float("nan")))
        return pdi.fillna(0.0), mdi.fillna(0.0), dx.ewm(alpha=1.0 / period, adjust=False).mean().fillna(0.0)

    @staticmethod
    def atr(high, low, close, period=14):
        h, l, c = high.astype(float), low.astype(float), close.astype(float)
        pc = c.shift(1)
        tr = pd.concat([(h - l).abs(), (h - pc).abs(), (l - pc).abs()], axis=1).max(axis=1)
        return tr.ewm(alpha=1.0 / period, adjust=False).mean()


IND = _Indicators()


# =====================================================================
# LOADER STRATEGIE ESTERNE
# =====================================================================
class StrategyError(Exception):
    pass


_PARAM_TYPES = {"float": float, "int": int, "bool": bool, "str": str}
_strategy_cache: dict[str, tuple] = {}


def _coerce_param(name, spec, raw):
    t = _PARAM_TYPES.get(str(spec.get("type", "float")).lower(), float)
    if t is bool:
        if isinstance(raw, bool):
            return raw
        s = str(raw).strip().lower()
        if s in ("1", "true", "yes", "on", "si", "sì"):
            return True
        if s in ("0", "false", "no", "off"):
            return False
        raise StrategyError(f"parametro '{name}': booleano non valido: {raw}")
    val = t(raw)
    if spec.get("min") is not None and val < spec["min"]:
        raise StrategyError(f"parametro '{name}': {val} < min {spec['min']}")
    if spec.get("max") is not None and val > spec["max"]:
        raise StrategyError(f"parametro '{name}': {val} > max {spec['max']}")
    return val


def resolve_params(mod, overrides=None):
    schema = getattr(mod, "PARAMS", {}) or {}
    overrides = overrides or {}
    out = {}
    for k, spec in schema.items():
        if not isinstance(spec, dict):
            spec = {"type": type(spec).__name__, "default": spec}
        raw = overrides.get(k, spec.get("default"))
        out[k] = _coerce_param(k, spec, raw)
    unknown = set(overrides) - set(schema)
    if unknown:
        raise StrategyError(f"parametri sconosciuti: {', '.join(sorted(unknown))}")
    return out


def _import_strategy_file(path: Path):
    mod_name = f"dkstrat_{path.stem}"
    spec = importlib.util.spec_from_file_location(mod_name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    return mod


def _meta_from_module(mod, path: Path):
    if not callable(getattr(mod, "build_signals", None)):
        raise StrategyError("manca la funzione build_signals(ctx)")
    return {
        "name": str(getattr(mod, "NAME", path.stem)).strip().upper(),
        "aliases": [a.strip().upper() for a in (getattr(mod, "ALIASES", []) or [])],
        "version": int(getattr(mod, "VERSION", 1)),
        "description": str(getattr(mod, "DESCRIPTION", "")).strip(),
        "required_tfs": [str(t).strip().upper() for t in (getattr(mod, "REQUIRED_TFS", []) or [])],
        "params": getattr(mod, "PARAMS", {}) or {},
        "file": str(path),
    }


def discover_strategies(strategy_dir=None, quiet=False):
    d = Path(strategy_dir or STRATEGY_DIR)
    metas = []
    if not d.is_dir():
        if not quiet:
            log_msg(f"[STRATEGY] cartella strategie assente: {d}", YELLOW, force=True)
        return metas
    for p in sorted(d.glob("*.py")):
        if p.name.startswith("_"):
            continue
        try:
            mod = _import_strategy_file(p)
            metas.append(_meta_from_module(mod, p))
        except Exception as e:
            if not quiet:
                log_msg(f"[STRATEGY] skip {p.name}: {type(e).__name__}: {e}", YELLOW, force=True)
    return metas


def load_strategy(name, strategy_dir=None):
    key = str(name).strip().upper()
    if key in _strategy_cache:
        return _strategy_cache[key]
    d = Path(strategy_dir or STRATEGY_DIR)
    if not d.is_dir():
        raise StrategyError(f"cartella strategie assente: {d}")
    for p in sorted(d.glob("*.py")):
        if p.name.startswith("_"):
            continue
        mod = _import_strategy_file(p)
        meta = _meta_from_module(mod, p)
        _strategy_cache[meta["name"]] = (mod, meta)
        for a in meta["aliases"]:
            _strategy_cache[a] = (mod, meta)
    if key not in _strategy_cache:
        raise StrategyError(f"strategia non trovata: {name} (cartella {d})")
    return _strategy_cache[key]


class StrategyContext:
    def __init__(self, symbol, tf, bars_main, extra_bars, cfg, params, date_from=None, date_to=None):
        self.symbol = symbol
        self.tf = str(tf).upper()
        self.point = float(cfg["point"])
        self.digits = int(cfg["digits"])
        self.spread_price = float(cfg["spread_price"])
        self.point_value_per_lot = float(cfg["point_value_per_lot"])
        self.date_from = date_from
        self.date_to = date_to
        self.params = params
        self._bars = {self.tf: bars_main}
        self._bars.update(extra_bars)
        self.ind = IND

    def bars(self, tf=None):
        t = str(tf or self.tf).upper()
        if t not in self._bars:
            raise StrategyError(f"TF {t} non caricato: dichiaralo in REQUIRED_TFS")
        return self._bars[t]


def _validate_signals(signals, name):
    if signals is None:
        return []
    if not isinstance(signals, (list, tuple)):
        raise StrategyError(f"{name}: build_signals deve restituire una lista")
    out = []
    for s in signals:
        if not isinstance(s, dict):
            raise StrategyError(f"{name}: segnale non dict: {s!r}")
        dt = pd.Timestamp(s.get("dt"))
        side = str(s.get("side", "")).strip().upper()
        if side == "LONG":
            side = "BUY"
        if side == "SHORT":
            side = "SELL"
        if side not in ("BUY", "SELL"):
            raise StrategyError(f"{name}: side non valido: {s.get('side')!r}")
        rec = {"dt": dt, "side": side}
        if s.get("sl") is not None:
            rec["sl"] = float(s["sl"])
        if s.get("tp") is not None:
            rec["tp"] = float(s["tp"])
        out.append(rec)
    out.sort(key=lambda r: r["dt"])
    return out


def build_strategy_signals(cfg, df_sim, strategy_name, tf, date_from=None, date_to=None,
                           param_overrides=None, strategy_dir=None):
    mod, meta = load_strategy(strategy_name, strategy_dir)
    params = resolve_params(mod, param_overrides)
    extra = {}
    for t in meta["required_tfs"]:
        if t == str(tf).upper():
            continue
        extra[t] = load_tf_direct_from_ticks(cfg, t)
    ctx = StrategyContext(cfg["symbol"], tf, df_sim, extra, cfg, params, date_from, date_to)
    sigs = _validate_signals(mod.build_signals(ctx), meta["name"])
    log_msg(f"[SIGNALS] {meta['name']} v{meta['version']}: {len(sigs)} segnali su {cfg['symbol']} {tf}")
    return sigs


def required_tfs_for(strategy, tf, strategy_dir=None):
    tfs = [str(tf).strip().upper()]
    try:
        _, meta = load_strategy(strategy, strategy_dir)
        for t in meta["required_tfs"]:
            if t not in tfs:
                tfs.append(t)
    except Exception:
        pass
    return tfs


# =====================================================================
# PROP
# =====================================================================
class PropGuard:
    def __init__(self, initial_balance, leverage=50, enabled=False, daily_dd_pct=None, max_dd_pct=None,
                 dd_trailing=True, consistency_pct=None, target_pct=None, max_floating_pct=None):
        self.initial_balance = float(initial_balance)
        self.leverage = max(1, int(leverage))
        self.enabled = bool(enabled)
        self.daily_dd_pct = self._norm(daily_dd_pct)
        self.max_dd_pct = self._norm(max_dd_pct)
        self.dd_trailing = bool(dd_trailing)
        self.consistency_pct = self._norm(consistency_pct)
        self.target_pct = self._norm(target_pct)
        self.max_floating_pct = self._norm(max_floating_pct)
        self.peak_equity = self.initial_balance
        self.day_key = None
        self.day_start_balance = self.initial_balance
        self.day_start_equity = self.initial_balance
        self.day_profit = 0.0
        self.best_day_profit = 0.0
        self.max_daily_dd_seen = 0.0
        self.max_dd_seen = 0.0
        self.max_floating_loss_seen = 0.0
        self.breached = False
        self.breach_reason = ""
        self.breach_dt = None
        self.target_hit = False
        self.target_dt = None
        self.consistency_value = None
        self.consistency_ok = None
        self.final_balance = self.initial_balance

    @staticmethod
    def _norm(v):
        if v is None or v == "":
            return None
        try:
            f = float(v)
        except (TypeError, ValueError):
            return None
        return f if 0.0 < f <= 100.0 else None

    def margin_required(self, volume, price, pv):
        return abs(float(volume) * float(pv) * float(price)) / self.leverage

    def _roll_day(self, dt, balance, equity):
        key = pd.Timestamp(dt).date()
        if self.day_key != key:
            if self.day_key is not None:
                self.best_day_profit = max(self.best_day_profit, self.day_profit)
            self.day_key = key
            self.day_start_balance = float(balance)
            self.day_start_equity = float(equity)
            self.day_profit = 0.0

    def update(self, dt, balance, equity, floating):
        self._roll_day(dt, balance, equity)
        self.peak_equity = max(self.peak_equity, float(equity))
        self.day_profit = float(balance) - self.day_start_balance
        d_dd = ((self.day_start_equity - equity) / self.day_start_equity * 100.0) if self.day_start_equity > 0 else 0.0
        base = self.peak_equity if self.dd_trailing else self.initial_balance
        g_dd = ((base - equity) / base * 100.0) if base > 0 else 0.0
        fl = (-float(floating) / self.initial_balance * 100.0) if floating < 0 else 0.0
        self.max_daily_dd_seen = max(self.max_daily_dd_seen, d_dd)
        self.max_dd_seen = max(self.max_dd_seen, g_dd)
        self.max_floating_loss_seen = max(self.max_floating_loss_seen, fl)
        if not self.enabled:
            return "", ""
        if self.daily_dd_pct is not None and d_dd >= self.daily_dd_pct:
            return "BREACH", f"DD_GIORNALIERO {d_dd:.2f}% >= {self.daily_dd_pct:.2f}%"
        if self.max_dd_pct is not None and g_dd >= self.max_dd_pct:
            k = "TRAILING_DD" if self.dd_trailing else "MAX_DD"
            return "BREACH", f"{k} {g_dd:.2f}% >= {self.max_dd_pct:.2f}%"
        if self.max_floating_pct is not None and fl >= self.max_floating_pct:
            return "BREACH", f"MAX_FLOATING {fl:.2f}% >= {self.max_floating_pct:.2f}%"
        if self.target_pct is not None:
            r = (float(balance) - self.initial_balance) / self.initial_balance * 100.0
            if r >= self.target_pct:
                return "TARGET", f"TARGET_PROFIT {r:.2f}% >= {self.target_pct:.2f}%"
        return "", ""

    def finalize(self, balance):
        self.final_balance = float(balance)
        self.best_day_profit = max(self.best_day_profit, self.day_profit)
        tp = self.final_balance - self.initial_balance
        if self.consistency_pct is not None:
            if tp > 0:
                self.consistency_value = round(self.best_day_profit / tp * 100.0, 2)
                self.consistency_ok = self.consistency_value <= self.consistency_pct
            else:
                self.consistency_value = None
                self.consistency_ok = False
        return self.report()

    def report(self):
        if not self.enabled:
            status = "OFF"
        elif self.breached:
            status = "BREACH"
        elif self.consistency_ok is False:
            status = "CONSISTENCY_FAIL"
        elif self.target_hit:
            status = "PASS"
        elif self.target_pct is None:
            status = "NO_BREACH"
        else:
            status = "NO_TARGET"
        ok = (self.enabled and not self.breached and self.consistency_ok is not False
              and (self.target_hit or self.target_pct is None))
        return {
            "enabled": self.enabled, "ok": bool(ok), "status": status, "reason": self.breach_reason,
            "leverage": self.leverage, "dd_trailing": self.dd_trailing,
            "initial_balance": round(self.initial_balance, 2), "final_balance": round(self.final_balance, 2),
            "return_pct": round((self.final_balance - self.initial_balance) / self.initial_balance * 100.0, 2),
            "peak_equity": round(self.peak_equity, 2),
            "max_daily_dd_pct": round(self.max_daily_dd_seen, 2), "max_dd_pct": round(self.max_dd_seen, 2),
            "max_floating_loss_pct": round(self.max_floating_loss_seen, 2),
            "best_day_profit": round(self.best_day_profit, 2),
            "consistency_pct": self.consistency_value, "consistency_ok": self.consistency_ok,
            "target_hit": self.target_hit, "breached": self.breached,
            "breach_time": fmt_dt(self.breach_dt) if self.breach_dt is not None else "",
            "target_time": fmt_dt(self.target_dt) if self.target_dt is not None else "",
        }


def build_prop_guard(initial_balance):
    return PropGuard(initial_balance, leverage=LEVERAGE, enabled=PROP_MODE,
                     daily_dd_pct=PROP_DAILY_DD_PCT, max_dd_pct=PROP_MAX_DD_PCT,
                     dd_trailing=PROP_DD_TRAILING, consistency_pct=PROP_CONSISTENCY_PCT,
                     target_pct=PROP_TARGET_PCT, max_floating_pct=PROP_MAX_FLOATING_PCT)


def prop_config_text():
    if not PROP_MODE:
        return f"[CAP] Deposito {INITIAL_BALANCE:.2f} | Leva 1:{LEVERAGE} | Prop OFF"
    parts = [f"{l}={float(v):g}%" for l, v in (("DDday", PROP_DAILY_DD_PCT), ("DDmax", PROP_MAX_DD_PCT),
             ("Cons", PROP_CONSISTENCY_PCT), ("Target", PROP_TARGET_PCT), ("Float", PROP_MAX_FLOATING_PCT))
             if PropGuard._norm(v) is not None]
    return (f"[PROP] Deposito {INITIAL_BALANCE:.2f} | Leva 1:{LEVERAGE} | "
            f"{'Trailing' if PROP_DD_TRAILING else 'Statico'} | {', '.join(parts) if parts else 'nessun limite'}")


def costs_config_text():
    return (f"[COSTI] exec={EXECUTION_MODE} | slippage={SLIPPAGE_POINTS:g} punti (solo entry) | "
            f"comm={COMMISSION_PER_LOT_SIDE:g}/lotto/lato | "
            f"swap L={SWAP_LONG_PER_LOT_NIGHT:g} S={SWAP_SHORT_PER_LOT_NIGHT:g}/lotto/notte @ {SWAP_ROLLOVER_HOUR:02d}:00")


# =====================================================================
# MOTORE
# =====================================================================
class _TickRow:
    __slots__ = ("dt", "timestamp", "close")

    def __init__(self, dt, ts, close):
        self.dt = dt
        self.timestamp = ts
        self.close = close

    def __getitem__(self, k):
        if k == "dt":
            return self.dt
        if k == "timestamp":
            return self.timestamp
        if k in ("Close", "High", "Low"):
            return self.close
        raise KeyError(k)


class SimPosition:
    def __init__(self, ticket, symbol, is_buy, volume, entry_price, sl, tp, open_time, open_dt,
                 signal_dt, source="SIGNAL", commission_paid=0.0, swap_rate=0.0):
        self.ticket = ticket
        self.symbol = symbol
        self.is_buy = is_buy
        self.volume = volume
        self.price_open = entry_price
        self.sl = sl
        self.tp = tp
        self.time = open_time
        self.open_dt = open_dt
        self.signal_dt = signal_dt
        self.source = source
        self.profit = 0.0
        self.swap = 0.0
        self.swap_rate = float(swap_rate)
        self.commission_paid = float(commission_paid)
        self.is_open = True
        self.sl_reversal_done = False
        self.initial_tp_span = abs(tp - entry_price) if tp and tp > 0 else (abs(entry_price - sl) if sl and sl > 0 else 0.0)
        self.step_5pct_count = 0
        self.margin = 0.0
        self.min_pnl = round(-float(commission_paid), 2)


class DukascopyBacktestEngine:
    def __init__(self, df_tf, symbol, tf, initial_balance=100000.0, spread_price=0.50, point=0.01,
                 digits=2, tp_percent=1.5, point_value_per_lot=1.0, fixed_lot=0.10, leverage=50, prop=None,
                 slippage_points=0.0, commission_per_lot_side=0.0,
                 swap_long_per_lot_night=0.0, swap_short_per_lot_night=0.0,
                 swap_rollover_hour=SWAP_ROLLOVER_HOUR):
        self.df_tf = df_tf
        self._bar_ns_arr = self.df_tf["dt"].astype("datetime64[ns]").astype("int64").to_numpy()
        self._bar_sec_arr = self._bar_ns_arr // 1_000_000_000
        self.symbol = symbol
        self.tf = tf
        self.balance = float(initial_balance)
        self.equity = float(initial_balance)
        self.spread_price = float(spread_price)
        self.point = float(point)
        self.digits = int(digits)
        self.tp_percent = float(tp_percent)
        self.point_value_per_lot = float(point_value_per_lot)
        self.fixed_lot = float(fixed_lot)
        self.current_idx = 0
        self.current_row = None
        self.current_tick = None
        self.positions = []
        self._open = []
        self.closed_trades = []
        self._next_ticket = 1
        self.leverage = max(1, int(leverage))
        self.prop = prop if prop is not None else PropGuard(initial_balance, leverage=self.leverage)
        self.margin_used = 0.0
        self.margin_free = float(initial_balance)
        self.floating = 0.0
        self.prop_stop = False
        self.prop_stop_reason = ""
        self.bars_processed = 0
        self.margin_skips = 0
        self.execution_mode = "BAR"
        self.slippage_price = max(0.0, float(slippage_points)) * self.point
        self.commission_per_lot_side = max(0.0, float(commission_per_lot_side))
        self.swap_long = float(swap_long_per_lot_night)
        self.swap_short = float(swap_short_per_lot_night)
        self.rollover_offset = int(swap_rollover_hour) * 3_600_000_000_000
        self._last_roll = None
        self.total_commission = 0.0
        self.total_swap = 0.0
        self.exec_stats = {}

    def _swap_rate(self, is_buy):
        return self.swap_long if is_buy else self.swap_short

    def _accrue_swap(self, dt_ns):
        if self.swap_long == 0.0 and self.swap_short == 0.0:
            return
        roll = (int(dt_ns) - self.rollover_offset) // _NS_DAY
        if self._last_roll is None:
            self._last_roll = roll
            return
        if roll > self._last_roll:
            nights = roll - self._last_roll
            for pos in self._open:
                if pos.swap_rate:
                    pos.swap = round(pos.swap + pos.swap_rate * pos.volume * nights, 2)
        self._last_roll = roll

    def get_open_positions(self):
        return self._open

    def _calc_pnl(self, pos, exit_price):
        diff = (exit_price - pos.price_open) if pos.is_buy else (pos.price_open - exit_price)
        return round(diff * pos.volume * self.point_value_per_lot, 2)

    def _track_excursion(self, pos, high_p, low_p):
        if pos.is_buy:
            worst = float(low_p)
            if pos.sl and pos.sl > 0:
                worst = max(worst, float(pos.sl))
        else:
            worst = float(high_p)
            if pos.sl and pos.sl > 0:
                worst = min(worst, float(pos.sl))
        adverse = round(self._calc_pnl(pos, worst) + pos.swap - pos.commission_paid, 2)
        if adverse < pos.min_pnl:
            pos.min_pnl = adverse

    def calculate_lot(self, entry_price, sl_price):
        if LOT_SIZING_MODE.upper() == "FIXED":
            return round(max(0.01, float(self.fixed_lot)), 2)
        d = abs(entry_price - sl_price)
        if d <= 0 or self.point_value_per_lot <= 0:
            return 0.0
        risk = self.margin_free * (RISK_PERCENT / 100.0)
        return round(max(0.01, ((risk / (d * self.point_value_per_lot)) // 0.01) * 0.01), 2)

    def _create_position(self, side_up, volume, entry_price, sl, tp, signal_dt, source="SIGNAL"):
        is_buy = side_up == "BUY"
        req = self.prop.margin_required(volume, entry_price, self.point_value_per_lot)
        if req > self.margin_free + 1e-9:
            self.margin_skips += 1
            log_msg(f"[MARGIN SKIP] {self.symbol} {volume:.2f} lot | margine {req:.2f} > libero {self.margin_free:.2f}", YELLOW)
            return False
        ticket = self._next_ticket
        self._next_ticket += 1
        comm = round(self.commission_per_lot_side * volume, 2)
        pos = SimPosition(ticket, self.symbol, is_buy, volume, entry_price, sl, tp,
                          int(self._bar_sec_arr[self.current_idx]), self.current_row["dt"], signal_dt, source,
                          commission_paid=comm, swap_rate=self._swap_rate(is_buy))
        pos.margin = req
        self.balance = round(self.balance - comm, 2)
        self.total_commission = round(self.total_commission + comm, 2)
        mark = float(self.current_tick["bid"] if is_buy else self.current_tick["ask"])
        pos.min_pnl = round(min(0.0, self._calc_pnl(pos, mark) - comm), 2)
        self.margin_used = round(self.margin_used + req, 2)
        self.equity = round(self.balance + self.floating, 2)
        self.margin_free = round(self.equity - self.margin_used, 2)
        self.positions.append(pos)
        self._open.append(pos)
        log_msg(f"[OPEN #{ticket}] {self.symbol} [{self.tf}] {side_up} @ {round(entry_price, self.digits)} | "
                f"SL:{round(sl, self.digits)} TP:{round(tp, self.digits)} | Marg:{req:.2f} | Comm:{comm:.2f}")
        return True

    def open_order(self, sig):
        side = str(sig["side"]).strip().upper()
        if TRADE_MODE.upper() == "INVERSE":
            side = "SELL" if side in ("BUY", "LONG") else ("BUY" if side in ("SELL", "SHORT") else side)
        if side not in ("BUY", "SELL") or self.current_idx < 1:
            return False
        ask, bid = float(self.current_tick["ask"]), float(self.current_tick["bid"])
        if (ask - bid) > (MAX_SPREAD_POINTS * self.point):
            return False
        is_buy = side == "BUY"
        entry = (ask + self.slippage_price) if is_buy else (bid - self.slippage_price)
        prev = self.df_tf.iloc[self.current_idx - 1]
        sl = float(prev["Low"]) if is_buy else float(prev["High"])
        if (is_buy and sl >= entry) or ((not is_buy) and sl <= entry):
            return False
        vol = self.calculate_lot(entry, sl)
        if vol <= 0:
            return False
        dist = abs(entry - sl)
        tp = sig["tp"] if sig.get("tp") else (entry + dist * self.tp_percent if is_buy else entry - dist * self.tp_percent)
        sl = sig["sl"] if sig.get("sl") else sl
        return self._create_position(side, vol, entry, sl, tp, sig["dt"], "SIGNAL")

    def close_position(self, pos, exit_price, reason):
        if not pos.is_open:
            return
        pos.is_open = False
        try:
            self._open.remove(pos)
        except ValueError:
            pass
        price_pnl = self._calc_pnl(pos, float(exit_price))
        pos.profit = price_pnl
        exit_comm = round(self.commission_per_lot_side * pos.volume, 2)
        total_comm = round(pos.commission_paid + exit_comm, 2)
        realized = round(price_pnl + pos.swap - exit_comm, 2)
        trade_total = round(price_pnl + pos.swap - total_comm, 2)
        if trade_total < pos.min_pnl:
            pos.min_pnl = trade_total
        max_dd = round(min(0.0, pos.min_pnl), 2)
        self.balance = round(self.balance + realized, 2)
        self.total_commission = round(self.total_commission + exit_comm, 2)
        self.total_swap = round(self.total_swap + pos.swap, 2)
        self.margin_used = round(max(0.0, self.margin_used - getattr(pos, "margin", 0.0)), 2)
        self.equity = self.balance
        self.margin_free = round(self.equity - self.margin_used, 2)
        outcome = "WIN" if trade_total > 0.01 else ("LOSS" if trade_total < -0.01 else "BE")
        cdt = self.current_row["dt"]
        try:
            dur = round(max(0.0, (pd.Timestamp(cdt) - pd.Timestamp(pos.open_dt)).total_seconds()) / 60.0, 1)
        except Exception:
            dur = 0.0
        self.closed_trades.append({
            "ticket": pos.ticket, "symbol": pos.symbol, "side": "BUY" if pos.is_buy else "SELL",
            "volume": pos.volume, "entry": pos.price_open, "exit": round(float(exit_price), self.digits),
            "sl": round(float(pos.sl), self.digits) if pos.sl else 0.0,
            "tp": round(float(pos.tp), self.digits) if pos.tp else 0.0,
            "swap": round(float(pos.swap), 2), "commission": round(-total_comm, 2),
            "pnl": trade_total, "max_dd_trade": max_dd, "balance_after": self.balance,
            "reason": reason, "outcome": outcome, "source": pos.source,
            "signal_time": fmt_dt(pos.signal_dt), "open_time": fmt_dt(pos.open_dt),
            "close_time": fmt_dt(cdt), "duration_min": dur, "time": str(cdt),
        })
        log_msg(f"[CLOSE #{pos.ticket}] {self.symbol} [{self.tf}] {'BUY' if pos.is_buy else 'SELL'} "
                f"@ {round(float(exit_price), self.digits)} | {reason} | {outcome} | PnL:{trade_total:+.2f} "
                f"(swap {pos.swap:+.2f}, comm {-total_comm:.2f}) | DDmax:{max_dd:.2f} | Balance:{self.balance:.2f}")

    def manage_order(self, pos, mid_close, high_p, low_p):
        if not pos.is_open:
            return False, 0.0
        self._track_excursion(pos, high_p, low_p)
        hit_sl = (pos.sl > 0 and low_p <= pos.sl) if pos.is_buy else (pos.sl > 0 and high_p >= pos.sl)
        hit_tp = (pos.tp > 0 and high_p >= pos.tp) if pos.is_buy else (pos.tp > 0 and low_p <= pos.tp)
        if hit_sl:
            self.close_position(pos, pos.sl, "SL")
            return True, 0.0
        if hit_tp:
            self.close_position(pos, pos.tp, "TP")
            return True, 0.0
        cur = float(self.current_tick["bid"] if pos.is_buy else self.current_tick["ask"])
        pos.profit = self._calc_pnl(pos, cur)
        net = pos.profit + pos.swap
        tot = round(net - pos.commission_paid, 2)
        if tot < pos.min_pnl:
            pos.min_pnl = tot

        if ENABLE_SL_REVERSAL and (not pos.sl_reversal_done) and pos.source != "SL_REVERSAL" and pos.sl > 0:
            span = abs(pos.price_open - pos.sl)
            adv = max(0.0, (pos.price_open - cur) if pos.is_buy else (cur - pos.price_open))
            if span > 0 and (adv / span) >= SL_REVERSAL_THRESHOLD:
                pos.sl_reversal_done = True
                rb = not pos.is_buy
                re = float(self.current_tick["ask"] if rb else self.current_tick["bid"])
                re = (re + self.slippage_price) if rb else (re - self.slippage_price)
                rsl = (re - span) if rb else (re + span)
                rtp = re + abs(re - rsl) * self.tp_percent if rb else re - abs(re - rsl) * self.tp_percent
                self._create_position("BUY" if rb else "SELL", round(pos.volume * SL_REVERSAL_LOT_MULTIPLIER, 2),
                                      re, rsl, rtp, self.current_row["dt"], "SL_REVERSAL")

        if ENABLE_NEXT_CANDLE_PROFIT:
            si = max(0, self.current_idx - max(1, int(NEXT_CANDLE_WAIT_BARS)))
            if pos.time < int(self._bar_sec_arr[si]) and net > 0:
                self.close_position(pos, mid_close, "NEXT_CANDLE_PROFIT")
                return True, 0.0

        if pos.tp > 0 and pos.sl != pos.price_open:
            td = abs(pos.tp - pos.price_open)
            cov = abs(cur - pos.price_open)
            if td > 0 and (cov / td) >= 0.90:
                if pos.is_buy and pos.sl < pos.price_open:
                    pos.sl = pos.price_open
                elif (not pos.is_buy) and (pos.sl > pos.price_open or pos.sl == 0):
                    pos.sl = pos.price_open

        if ENABLE_TP_SL_STEP_5PCT and pos.tp > 0 and pos.initial_tp_span > 0:
            step = pos.initial_tp_span * TP_SL_STEP_PCT
            fav = (cur - pos.price_open) if pos.is_buy else (pos.price_open - cur)
            tgt = int(fav // step)
            while tgt > pos.step_5pct_count:
                pos.step_5pct_count += 1
                pos.tp = round(pos.tp + step if pos.is_buy else pos.tp - step, self.digits)
                cand = round((pos.sl if pos.sl > 0 else pos.price_open) + (step if pos.is_buy else -step), self.digits)
                if pos.is_buy and cand > pos.sl:
                    pos.sl = cand
                elif (not pos.is_buy) and (pos.sl == 0 or cand < pos.sl):
                    pos.sl = cand
        return False, net

    def _eval_prop(self, dt, floating):
        self.floating = floating
        self.equity = round(self.balance + floating, 2)
        self.margin_free = round(self.equity - self.margin_used, 2)
        action, reason = self.prop.update(dt, self.balance, self.equity, floating)
        if action and not self.prop_stop:
            self.prop_stop = True
            self.prop_stop_reason = reason
            if action == "TARGET":
                self.prop.target_hit = True
                self.prop.target_dt = dt
            else:
                self.prop.breached = True
                self.prop.breach_reason = reason
                self.prop.breach_dt = dt

    def step_bar(self, idx, row):
        self.current_idx = idx
        self.current_row = row
        self.bars_processed += 1
        mc, hp, lp = float(row["Close"]), float(row["High"]), float(row["Low"])
        sp = float(row["spread_median"]) if "spread_median" in row and pd.notna(row["spread_median"]) and float(row["spread_median"]) > 0 else self.spread_price
        half = sp / 2.0
        self.current_tick = {"bid": round(mc - half, self.digits), "ask": round(mc + half, self.digits)}
        self._accrue_swap(int(pd.Timestamp(row["dt"]).value))
        floating = 0.0
        for pos in list(self._open):
            closed, net = self.manage_order(pos, mc, hp, lp)
            if not closed:
                floating += net
        self._eval_prop(row["dt"], floating)


class TickExecutionEngine(DukascopyBacktestEngine):
    def __init__(self, *a, raw_csv=None, signals=None, est_total_ticks=0, **kw):
        super().__init__(*a, **kw)
        self.execution_mode = "TICK"
        self.raw_csv = str(raw_csv)
        self.signals = list(signals or [])
        self._sig_ns = [int(pd.Timestamp(s["dt"]).value) for s in self.signals]
        self._bar_ns = self._bar_ns_arr
        self._bar_dt = list(self.df_tf["dt"])
        self._bar_ts = self._bar_sec_arr
        self._sig_idx = 0
        self._bar_ptr = -1
        self.est_total_ticks = max(1, int(est_total_ticks))
        self.ticks_processed = 0
        self.rows_read = 0
        self.rows_kept = 0
        self.chunks = 0
        self.drop_invalid = 0
        self.drop_range = 0
        self.drop_nonmono = 0
        self.first_tick_ns = None
        self.last_tick_ns = None
        self._last_bid = None
        self._last_ask = None
        self._last_emit = 0.0

    def _set_ctx(self, ns, bid, ask, bi):
        self.current_idx = bi
        self.current_row = _TickRow(pd.Timestamp(ns), ns // 1_000_000_000, bid)
        self.current_tick = {"bid": bid, "ask": ask}

    def _close_all(self, reason):
        for pos in list(self._open):
            px = self._last_bid if pos.is_buy else self._last_ask
            self.close_position(pos, px, reason)

    def run(self, date_from=None, date_to=None, chunksize=TICK_CHUNKSIZE, emit=True):
        lo = int(pd.Timestamp(date_from).value) if date_from else None
        hi = int((pd.Timestamp(date_to) + pd.Timedelta(days=1) - pd.Timedelta(seconds=1)).value) if date_to else None
        if emit:
            emit_progress("SINGLE", 0, self.est_total_ticks, f"{self.symbol} {self.tf} TICK")
        stopped = False
        prev_ns = None

        for dtns, bid, ask, nraw in iter_raw_tick_chunks(self.raw_csv, chunksize=chunksize):
            self.chunks += 1
            self.rows_read += int(nraw)
            if dtns.size == 0:
                continue
            keep = np.isfinite(bid) & np.isfinite(ask) & (ask > bid)
            self.drop_invalid += int((~keep).sum())
            if lo is not None:
                m = keep & (dtns >= lo)
                self.drop_range += int((keep & ~m).sum())
                keep = m
            if hi is not None:
                m = keep & (dtns <= hi)
                self.drop_range += int((keep & ~m).sum())
                keep = m
            prev = np.empty(dtns.size, dtype="int64")
            prev[0] = prev_ns if prev_ns is not None else dtns[0]
            if dtns.size > 1:
                prev[1:] = dtns[:-1]
            nonmono = dtns < prev
            self.drop_nonmono += int((keep & nonmono).sum())
            keep &= ~nonmono
            if not keep.any():
                continue

            dtns, bid, ask = dtns[keep], bid[keep], ask[keep]
            self.rows_kept += int(dtns.size)
            if self.first_tick_ns is None:
                self.first_tick_ns = int(dtns[0])
            bar_idx = np.searchsorted(self._bar_ns, dtns, side="right") - 1
            n = dtns.size

            for i in range(n):
                ns = int(dtns[i])
                b = float(bid[i])
                a = float(ask[i])
                bi = int(bar_idx[i])
                if bi < 0:
                    bi = 0
                prev_ns = ns
                self.last_tick_ns = ns
                self._last_bid, self._last_ask = b, a
                self.ticks_processed += 1

                if self._open:
                    self._set_ctx(ns, b, a, bi)
                    self._bar_ptr = bi
                    self.bars_processed = max(self.bars_processed, bi + 1)
                    self._accrue_swap(ns)
                    floating = 0.0
                    for pos in list(self._open):
                        mark = b if pos.is_buy else a
                        closed, net = self.manage_order(pos, mark, mark, mark)
                        if not closed:
                            floating += net
                    self._eval_prop(self.current_row["dt"], floating)
                else:
                    if bi != self._bar_ptr:
                        self._bar_ptr = bi
                        self.current_idx = bi
                        self.bars_processed = max(self.bars_processed, bi + 1)
                        self.current_row = _TickRow(self._bar_dt[bi], int(self._bar_ts[bi]), b)
                        self.current_tick = {"bid": b, "ask": a}
                        self._accrue_swap(ns)
                        self._eval_prop(self.current_row["dt"], 0.0)

                if self.prop_stop:
                    self._set_ctx(ns, b, a, bi)
                    self._close_all("PROP_TARGET" if self.prop.target_hit else "PROP_BREACH")
                    log_msg(f"[PROP STOP] {self.symbol} {self.tf} TICK | {self.prop_stop_reason}",
                            GREEN if self.prop.target_hit else RED, force=True)
                    stopped = True
                    break

                while self._sig_idx < len(self._sig_ns) and ns >= self._sig_ns[self._sig_idx]:
                    sig = self.signals[self._sig_idx]
                    self._sig_idx += 1
                    if not self._open:
                        self._set_ctx(ns, b, a, bi)
                        self.open_order(sig)

                if emit:
                    now = time.monotonic()
                    if now - self._last_emit >= 0.3:
                        self._last_emit = now
                        emit_progress("SINGLE", self.ticks_processed, self.est_total_ticks,
                                      f"{self.symbol} {self.tf} TICK")
            if stopped:
                break

        if not stopped and self.last_tick_ns is not None:
            self._set_ctx(self.last_tick_ns, self._last_bid, self._last_ask, max(0, self._bar_ptr))
            self._close_all("END_OF_DATA")

        self.prop.finalize(self.balance)
        self.exec_stats = {
            "execution_mode": "TICK", "raw_file": self.raw_csv,
            "chunks": self.chunks, "rows_read": self.rows_read, "rows_kept": self.rows_kept,
            "ticks_processed": self.ticks_processed, "ticks_estimated_total": self.est_total_ticks,
            "dropped_invalid": self.drop_invalid, "dropped_range": self.drop_range,
            "dropped_nonmono": self.drop_nonmono,
            "first_tick": fmt_dt(pd.Timestamp(self.first_tick_ns)) if self.first_tick_ns else "",
            "last_tick": fmt_dt(pd.Timestamp(self.last_tick_ns)) if self.last_tick_ns else "",
            "signals_total": len(self.signals), "signals_consumed": self._sig_idx,
        }
        if emit:
            emit_progress("SINGLE", self.est_total_ticks, self.est_total_ticks, f"{self.symbol} {self.tf} TICK done")
        return self


def _engine_kwargs(cfg, tf, prop):
    return dict(
        symbol=cfg["symbol"], tf=tf, initial_balance=INITIAL_BALANCE,
        spread_price=cfg["spread_price"], point=cfg["point"], digits=cfg["digits"],
        tp_percent=TP_PERCENT, point_value_per_lot=cfg["point_value_per_lot"],
        fixed_lot=DEFAULT_FIXED_LOT if LOT_SIZING_MODE.upper() == "FIXED" else cfg["fixed_lot"],
        leverage=LEVERAGE, prop=prop, slippage_points=SLIPPAGE_POINTS,
        commission_per_lot_side=COMMISSION_PER_LOT_SIDE,
        swap_long_per_lot_night=SWAP_LONG_PER_LOT_NIGHT,
        swap_short_per_lot_night=SWAP_SHORT_PER_LOT_NIGHT,
        swap_rollover_hour=SWAP_ROLLOVER_HOUR,
    )


def run_single_backtest(cfg, tf, strategy_name, df_tf=None, signals=None,
                        emit_bar_progress=False, date_from=None, date_to=None, param_overrides=None):
    if df_tf is None:
        df_tf = load_tf_direct_from_ticks(cfg, tf)
    if df_tf is None or df_tf.empty:
        return None
    df_sim = apply_date_range_filter(df_tf, date_from, date_to)
    if df_sim.empty:
        return None
    prop = build_prop_guard(INITIAL_BALANCE)
    engine = DukascopyBacktestEngine(df_tf=df_sim, **_engine_kwargs(cfg, tf, prop))
    if signals is None:
        signals = build_strategy_signals(cfg, df_sim, strategy_name, tf, date_from, date_to, param_overrides)
    total = len(df_sim)
    step = max(1, total // 25)
    last = 0.0
    si = 0
    for idx, row in df_sim.iterrows():
        engine.step_bar(idx, row)
        if engine.prop_stop:
            for pos in list(engine.get_open_positions()):
                engine.close_position(pos, float(row["Close"]), "PROP_TARGET" if prop.target_hit else "PROP_BREACH")
            log_msg(f"[PROP STOP] {cfg['symbol']} {tf} {strategy_name} | {engine.prop_stop_reason}",
                    GREEN if prop.target_hit else RED, force=True)
            if emit_bar_progress:
                emit_progress("SINGLE", total, total, f"{cfg['symbol']} {tf} PROP STOP")
            break
        while si < len(signals) and row["dt"] >= signals[si]["dt"]:
            sig = signals[si]
            si += 1
            if not engine.get_open_positions():
                engine.open_order(sig)
        if emit_bar_progress and (idx % step == 0 or idx == total - 1):
            now = time.monotonic()
            if now - last >= 0.15 or idx == total - 1:
                last = now
                emit_progress("SINGLE", idx + 1, total, f"{cfg['symbol']} {tf}")
    else:
        for pos in list(engine.get_open_positions()):
            engine.close_position(pos, float(df_sim.iloc[-1]["Close"]), "END_OF_DATA")
    prop.finalize(engine.balance)
    engine.exec_stats = {"execution_mode": "BAR", "bars_processed": engine.bars_processed}
    return engine


def run_single_backtest_tick(cfg, tf, strategy_name, df_bars, raw_csv,
                             date_from=None, date_to=None, emit=True, param_overrides=None):
    df_sim = apply_date_range_filter(df_bars, date_from, date_to)
    if df_sim.empty:
        log_msg(f"[ERROR] {cfg['symbol']} {tf}: nessuna barra nell'intervallo richiesto.", RED, force=True)
        return None
    signals = build_strategy_signals(cfg, df_sim, strategy_name, tf, date_from, date_to, param_overrides)
    log_msg(f"[TICK DIAG] barre {len(df_sim)} ({df_sim['dt'].iloc[0]} -> {df_sim['dt'].iloc[-1]}) | "
            f"segnali {len(signals)}" + (f" primo {signals[0]['dt']}" if signals else " NESSUN SEGNALE"), CYAN, force=True)
    prop = build_prop_guard(INITIAL_BALANCE)
    eng = TickExecutionEngine(df_tf=df_sim, raw_csv=raw_csv, signals=signals,
                              est_total_ticks=estimate_total_ticks(raw_csv),
                              **_engine_kwargs(cfg, tf, prop))
    eng.run(date_from=date_from, date_to=date_to, chunksize=TICK_CHUNKSIZE, emit=emit)
    es = eng.exec_stats
    log_msg(f"[TICK DIAG] chunk {es['chunks']} | lette {es['rows_read']:,} | valide {es['rows_kept']:,} | "
            f"processati {es['ticks_processed']:,} | scarti invalid {es['dropped_invalid']:,} "
            f"range {es['dropped_range']:,} nonmono {es['dropped_nonmono']:,}", CYAN, force=True)
    log_msg(f"[TICK DIAG] tick {es['first_tick']} -> {es['last_tick']} | "
            f"segnali consumati {es['signals_consumed']}/{es['signals_total']}", CYAN, force=True)
    if eng.ticks_processed == 0:
        log_msg("[ERROR] Zero tick processati: controlla intervallo date e contenuto del CSV.", RED, force=True)
        return None
    return eng


# =====================================================================
# REPORT
# =====================================================================
SINGLE_REPORT_COLUMNS = ["ticket", "signal_time", "open_time", "close_time", "side", "volume",
                         "entry", "exit", "sl_final", "tp_final", "reason", "outcome", "source",
                         "duration_min", "swap", "commission", "pnl", "max_dd_trade", "balance_after"]


def _sanitize_token(t):
    return "".join(c if (c.isalnum() or c in "._-") else "_" for c in str(t))


def _num_token(v):
    try:
        s = f"{float(v):g}"
    except (TypeError, ValueError):
        return "NA"
    return s.replace(".", "p").replace("-", "m")


def build_single_report_path(symbol, tf, strategy, date_from=None, date_to=None, report_dir=None):
    out = report_dir or MASSIVE_RESULTS_CSV_DIR
    os.makedirs(out, exist_ok=True)
    mode = "INV" if TRADE_MODE.upper() == "INVERSE" else "NORM"
    lot = f"FIX{_num_token(DEFAULT_FIXED_LOT)}" if LOT_SIZING_MODE.upper() == "FIXED" else f"RISK{_num_token(RISK_PERCENT)}"
    flags = (f"NCP{int(bool(ENABLE_NEXT_CANDLE_PROFIT))}REV{int(bool(ENABLE_SL_REVERSAL))}"
             f"ST5{int(bool(ENABLE_TP_SL_STEP_5PCT))}")
    tokens = ["single", str(symbol).upper(), str(tf).upper(), str(strategy).upper(),
              EXECUTION_MODE.upper(), f"SLP{_num_token(SLIPPAGE_POINTS)}", mode, lot,
              f"TP{_num_token(TP_PERCENT)}", flags, f"LEV{int(LEVERAGE)}", f"PROP{int(bool(PROP_MODE))}",
              str(date_from).replace("-", "") if date_from else "START",
              str(date_to).replace("-", "") if date_to else "END",
              datetime.now().strftime("%Y%m%d-%H%M%S")]
    stem = _sanitize_token("_".join(tokens))[:REPORT_MAX_STEM]
    path = os.path.join(out, stem + ".csv")
    n = 1
    while os.path.exists(path):
        path = os.path.join(out, f"{stem}_{n}.csv")
        n += 1
    return path


def _mv(v):
    if v is None:
        return ""
    if isinstance(v, bool):
        return "1" if v else "0"
    if isinstance(v, float):
        if v == float("inf"):
            return "inf"
        if v == float("-inf"):
            return "-inf"
        return f"{v:.6g}"
    return str(v).replace("\n", " ").replace("\r", " ")


def trade_dd_stats(trades):
    dds = [float(t.get("max_dd_trade", 0.0)) for t in trades]
    if not dds:
        return {"worst": 0.0, "total": 0.0, "avg": 0.0, "ticket": "", "time": "", "underwater": 0}
    w = min(dds)
    i = dds.index(w)
    return {"worst": round(w, 2), "total": round(sum(dds), 2), "avg": round(sum(dds) / len(dds), 2),
            "ticket": trades[i].get("ticket", ""), "time": trades[i].get("close_time", trades[i].get("time", "")),
            "underwater": sum(1 for d in dds if d < 0)}


def compute_single_stats(engine):
    trades = engine.closed_trades
    rep = engine.prop.report()
    initial = float(rep["initial_balance"])
    pnls = [float(t.get("pnl", 0.0)) for t in trades]
    wins = [p for p in pnls if p > 0.01]
    losses = [p for p in pnls if p < -0.01]
    n = len(pnls)
    gp, gl = round(sum(wins), 2), round(sum(losses), 2)
    net = round(sum(pnls), 2)
    pf = (gp / abs(gl)) if gl < 0 else (float("inf") if gp > 0 else None)
    peak = bal = initial
    mdc = 0.0
    for t in trades:
        bal = float(t.get("balance_after", bal))
        peak = max(peak, bal)
        if peak > 0:
            mdc = max(mdc, (peak - bal) / peak * 100.0)
    daily = {}
    for t in trades:
        k = str(t.get("close_time") or t.get("time") or "")[:10]
        if k:
            daily[k] = daily.get(k, 0.0) + float(t.get("pnl", 0.0))
    ds = engine.df_tf.iloc[0]["dt"] if len(engine.df_tf) else None
    de = engine.current_row["dt"] if engine.current_row is not None else None
    days, cagr = 0.0, None
    if ds is not None and de is not None:
        days = max(0.0, (pd.Timestamp(de) - pd.Timestamp(ds)).total_seconds() / 86400.0)
        y = days / 365.25
        g = 1.0 + (net / initial if initial > 0 else 0.0)
        if y > 0 and g > 0:
            cagr = ((g ** (1.0 / y)) - 1.0) * 100.0
    durs = [float(t.get("duration_min", 0.0)) for t in trades]
    return {
        "rep": rep, "total_trades": n, "wins": len(wins), "losses": len(losses),
        "breakeven": n - len(wins) - len(losses),
        "win_rate_pct": round(len(wins) / n * 100.0, 2) if n else 0.0,
        "gross_profit": gp, "gross_loss": gl,
        "profit_factor": round(pf, 4) if isinstance(pf, float) and pf != float("inf") else pf,
        "expectancy": round(net / n, 2) if n else 0.0, "net_profit": net,
        "final_balance": round(float(engine.balance), 2), "return_pct": rep["return_pct"],
        "max_dd_closed_pct": round(mdc, 2),
        "best_trade": round(max(pnls), 2) if pnls else 0.0,
        "worst_trade": round(min(pnls), 2) if pnls else 0.0,
        "avg_trade": round(net / n, 2) if n else 0.0,
        "avg_duration_min": round(sum(durs) / len(durs), 1) if durs else 0.0,
        "total_volume": round(sum(float(t.get("volume", 0.0)) for t in trades), 2),
        "best_day": round(max(daily.values()), 2) if daily else 0.0,
        "best_day_date": max(daily, key=daily.get) if daily else "",
        "worst_day": round(min(daily.values()), 2) if daily else 0.0,
        "worst_day_date": min(daily, key=daily.get) if daily else "",
        "trading_days": len(daily), "data_start": fmt_dt(ds), "data_end": fmt_dt(de),
        "period_days": round(days, 2), "cagr_pct": round(cagr, 2) if cagr is not None else None,
        "bars_processed": int(engine.bars_processed), "bars_available": int(len(engine.df_tf)),
        "margin_skips": int(engine.margin_skips), "open_at_end": len(engine.get_open_positions()),
        "total_commission": round(float(engine.total_commission), 2),
        "total_swap": round(float(engine.total_swap), 2),
        "dd": trade_dd_stats(trades),
    }


def save_single_trades_csv(engine, strategy, date_from=None, date_to=None, report_dir=None,
                           param_overrides=None):
    if engine is None:
        return None
    st = compute_single_stats(engine)
    rep, dd = st["rep"], st["dd"]
    path = build_single_report_path(engine.symbol, engine.tf, strategy, date_from, date_to, report_dir)
    sver, sfile = "", ""
    try:
        _, smeta = load_strategy(strategy)
        sver, sfile = smeta["version"], smeta["file"]
    except Exception:
        pass
    meta = [
        ("generated_at", datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        ("report_type", "SINGLE_BACKTEST_TRADES"), ("csv_separator", REPORT_CSV_SEP),
        ("symbol", engine.symbol), ("timeframe", engine.tf), ("strategy", str(strategy).upper()),
        ("strategy_version", sver), ("strategy_file", sfile),
        ("strategy_params", json.dumps(param_overrides or {}, sort_keys=True, default=str)),
        ("execution_mode", engine.execution_mode), ("slippage_points", SLIPPAGE_POINTS),
        ("slippage_scope", "entry_only"),
        ("commission_per_lot_side", COMMISSION_PER_LOT_SIDE),
        ("swap_long_per_lot_night", SWAP_LONG_PER_LOT_NIGHT),
        ("swap_short_per_lot_night", SWAP_SHORT_PER_LOT_NIGHT),
        ("swap_rollover_hour", SWAP_ROLLOVER_HOUR),
        ("date_from", date_from or ""), ("date_to", date_to or ""),
        ("data_start", st["data_start"]), ("data_end", st["data_end"]), ("period_days", st["period_days"]),
        ("bars_available", st["bars_available"]), ("bars_processed", st["bars_processed"]),
        ("initial_balance", rep["initial_balance"]), ("leverage", rep["leverage"]),
        ("lot_mode", LOT_SIZING_MODE.upper()), ("fixed_lot", DEFAULT_FIXED_LOT), ("risk_percent", RISK_PERCENT),
        ("trade_mode", TRADE_MODE.upper()), ("tp_percent", TP_PERCENT), ("max_spread_points", MAX_SPREAD_POINTS),
        ("sl_reversal", ENABLE_SL_REVERSAL), ("sl_rev_threshold", SL_REVERSAL_THRESHOLD),
        ("sl_rev_mult", SL_REVERSAL_LOT_MULTIPLIER), ("step_5pct", ENABLE_TP_SL_STEP_5PCT),
        ("step_5pct_val", TP_SL_STEP_PCT), ("next_candle_profit", ENABLE_NEXT_CANDLE_PROFIT),
        ("ncp_wait_bars", NEXT_CANDLE_WAIT_BARS), ("point", engine.point), ("digits", engine.digits),
        ("point_value_per_lot", engine.point_value_per_lot), ("spread_price", engine.spread_price),
        ("raw_dir", str(RAW_DATA_DIR)), ("cache_dir", CACHE_DIR), ("strategy_dir", str(STRATEGY_DIR)),
        ("prop_mode", rep["enabled"]), ("prop_dd_trailing", rep["dd_trailing"]),
        ("prop_daily_dd_pct", PROP_DAILY_DD_PCT), ("prop_max_dd_pct", PROP_MAX_DD_PCT),
        ("prop_consistency_pct", PROP_CONSISTENCY_PCT), ("prop_target_pct", PROP_TARGET_PCT),
        ("prop_max_floating_pct", PROP_MAX_FLOATING_PCT), ("prop_status", rep["status"]),
        ("prop_ok", rep["ok"]), ("prop_reason", rep["reason"]),
        ("prop_breach_time", rep["breach_time"]), ("prop_target_time", rep["target_time"]),
        ("total_trades", st["total_trades"]), ("wins", st["wins"]), ("losses", st["losses"]),
        ("breakeven", st["breakeven"]), ("win_rate_pct", st["win_rate_pct"]),
        ("gross_profit", st["gross_profit"]), ("gross_loss", st["gross_loss"]),
        ("profit_factor", st["profit_factor"]), ("expectancy", st["expectancy"]),
        ("net_profit", st["net_profit"]), ("final_balance", st["final_balance"]),
        ("return_pct", st["return_pct"]), ("cagr_pct", st["cagr_pct"]),
        ("total_commission", st["total_commission"]), ("total_swap", st["total_swap"]),
        ("peak_equity", rep["peak_equity"]), ("max_dd_equity_pct", rep["max_dd_pct"]),
        ("max_dd_closed_pct", st["max_dd_closed_pct"]), ("max_daily_dd_pct", rep["max_daily_dd_pct"]),
        ("max_floating_loss_pct", rep["max_floating_loss_pct"]),
        ("consistency_pct", rep["consistency_pct"]), ("consistency_ok", rep["consistency_ok"]),
        ("target_hit", rep["target_hit"]), ("best_trade", st["best_trade"]), ("worst_trade", st["worst_trade"]),
        ("avg_trade", st["avg_trade"]), ("avg_duration_min", st["avg_duration_min"]),
        ("total_volume", st["total_volume"]), ("best_day", st["best_day"]), ("best_day_date", st["best_day_date"]),
        ("worst_day", st["worst_day"]), ("worst_day_date", st["worst_day_date"]),
        ("trading_days", st["trading_days"]), ("margin_skips", st["margin_skips"]),
        ("open_at_end", st["open_at_end"]),
        ("dd_measure", DD_MEASURE_NOTE),
        ("max_single_trade_dd", dd["worst"]), ("max_single_trade_dd_ticket", dd["ticket"]),
        ("max_single_trade_dd_time", dd["time"]), ("total_dd_accumulated", dd["total"]),
        ("avg_trade_dd", dd["avg"]), ("trades_went_underwater", dd["underwater"]),
    ]
    for k, v in (engine.exec_stats or {}).items():
        meta.append((k, v))
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        for k, v in meta:
            f.write(f"# {k}{REPORT_CSV_SEP}{_mv(v)}\n")
        w = csv.writer(f, delimiter=REPORT_CSV_SEP)
        w.writerow(SINGLE_REPORT_COLUMNS)
        for t in engine.closed_trades:
            w.writerow([
                t.get("ticket", ""), t.get("signal_time", ""), t.get("open_time", ""), t.get("close_time", ""),
                t.get("side", ""), f"{float(t.get('volume', 0.0)):.2f}", t.get("entry", ""), t.get("exit", ""),
                t.get("sl", ""), t.get("tp", ""), t.get("reason", ""), t.get("outcome", ""), t.get("source", ""),
                f"{float(t.get('duration_min', 0.0)):.1f}", f"{float(t.get('swap', 0.0)):.2f}",
                f"{float(t.get('commission', 0.0)):.2f}", f"{float(t.get('pnl', 0.0)):.2f}",
                f"{float(t.get('max_dd_trade', 0.0)):.2f}", f"{float(t.get('balance_after', 0.0)):.2f}",
            ])
    return path


def save_massive_summary_csv(ranked):
    if not ranked:
        return None
    os.makedirs(MASSIVE_RESULTS_CSV_DIR, exist_ok=True)
    p = os.path.join(MASSIVE_RESULTS_CSV_DIR, f"massive_dukascopy_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv")
    pd.DataFrame(ranked).to_csv(p, index=False, sep=REPORT_CSV_SEP, encoding="utf-8-sig")
    return p


def run_massive_test(selected_symbols=None, selected_tfs=None, selected_strategies=None,
                     date_from=None, date_to=None):
    global ENABLE_NEXT_CANDLE_PROFIT, ENABLE_SL_REVERSAL, ENABLE_TP_SL_STEP_5PCT
    global _SILENT_TRADE_LOGS, _SILENT_CACHE_LOGS, _AUTO_CACHE_BUILT_COUNT
    combos = list(itertools.product([False, True], repeat=3))
    results = []
    _SILENT_TRADE_LOGS = True
    _SILENT_CACHE_LOGS = True
    _AUTO_CACHE_BUILT_COUNT = 0
    log_msg(prop_config_text(), CYAN, force=True)
    log_msg(costs_config_text() + " (massivo: sempre a barre)", CYAN, force=True)

    all_metas = discover_strategies(quiet=True)
    if not all_metas:
        _SILENT_TRADE_LOGS = False
        _SILENT_CACHE_LOGS = False
        log_msg(f"[ERROR] Nessuna strategia valida in {STRATEGY_DIR}", RED, force=True)
        sys.exit(EXIT_DATA_MISSING)
    if selected_strategies:
        wanted = [s.strip().upper() for s in selected_strategies if s.strip()]
        metas = [m for m in all_metas if m["name"] in wanted or set(wanted) & set(m["aliases"])]
        missing = set(wanted) - {m["name"] for m in metas} - {a for m in metas for a in m["aliases"]}
        for mm in sorted(missing):
            log_msg(f"[SKIP] strategia richiesta non trovata: {mm}", YELLOW, force=True)
    else:
        metas = all_metas
    strat_names = [m["name"] for m in metas]
    log_msg(f"[STRATEGIE] massivo su: {', '.join(strat_names)}", CYAN, force=True)

    syms = [s.strip().upper() for s in selected_symbols if s.strip()] if selected_symbols else list(SYMBOL_CONFIGS.keys())
    tfs = [t.strip().upper() for t in selected_tfs if t.strip()] if selected_tfs else list(MASSIVE_TIMEFRAMES)

    valid = []
    for sym in syms:
        if sym not in SYMBOL_CONFIGS:
            log_msg(f"[SKIP] Simbolo non configurato: {sym}", YELLOW, force=True)
            continue
        cfg = get_symbol_config(sym)
        if resolve_raw_csv(cfg["symbol"], cfg.get("csv_path"), RAW_DATA_DIR) is None:
            log_msg(f"[SKIP] {sym}: nessun CSV tick in {RAW_DATA_DIR}", YELLOW, force=True)
            continue
        valid.append(sym)
    if not valid:
        _SILENT_TRADE_LOGS = False
        _SILENT_CACHE_LOGS = False
        log_msg("[ERROR] Nessun simbolo con CSV tick disponibile.", RED, force=True)
        sys.exit(EXIT_DATA_MISSING)

    pairs = [(s, t) for s in valid for t in tfs]
    loaded = {}
    emit_progress("CACHE", 0, max(1, len(pairs)), "Preparazione cache")
    for i, (sym, tf) in enumerate(pairs, start=1):
        cfg = get_symbol_config(sym)
        try:
            d = load_tf_direct_from_ticks(cfg, tf, silent_build=True)
            if d is not None and not d.empty:
                loaded[(sym, tf)] = apply_date_range_filter(d, date_from, date_to)
        except Exception as e:
            log_msg(f"[SKIP] {sym} {tf}: {e}", YELLOW, force=True)
        emit_progress("CACHE", i, max(1, len(pairs)), f"{sym} {tf}")
    if _AUTO_CACHE_BUILT_COUNT:
        log_msg(f"[AUTO-CACHE] Costruiti {_AUTO_CACHE_BUILT_COUNT} Parquet mancanti.", CYAN, force=True)

    mains = [(key, df) for key, df in loaded.items() if key[1] in tfs]
    total_runs = max(1, len(mains) * len(strat_names) * len(combos))
    cur = 0
    emit_progress("MASSIVE", 0, total_runs, "Avvio griglia")
    try:
        for (sym, tf), dsim in mains:
            if dsim.empty:
                continue
            cfg = get_symbol_config(sym)
            for strat in strat_names:
                try:
                    sigs = build_strategy_signals(cfg, dsim, strat, tf, date_from, date_to)
                except Exception as e:
                    log_msg(f"[SKIP] {sym} {tf} {strat}: {type(e).__name__}: {e}", YELLOW, force=True)
                    cur += len(combos)
                    emit_progress("MASSIVE", min(cur, total_runs), total_runs, f"{sym} {tf} {strat}")
                    continue
                for ncp, rev, st5 in combos:
                    cur += 1
                    ENABLE_NEXT_CANDLE_PROFIT, ENABLE_SL_REVERSAL, ENABLE_TP_SL_STEP_5PCT = ncp, rev, st5
                    eng = run_single_backtest(cfg, tf, strat, df_tf=dsim, signals=sigs)
                    if eng:
                        tr = eng.closed_trades
                        tot = len(tr)
                        wins = sum(1 for t in tr if t["outcome"] == "WIN")
                        losses = sum(1 for t in tr if t["outcome"] == "LOSS")
                        rep = eng.prop.report()
                        dd = trade_dd_stats(tr)
                        sver = 1
                        try:
                            sver = load_strategy(strat)[1]["version"]
                        except Exception:
                            pass
                        results.append({
                            "symbol": eng.symbol, "strategy": strat, "strategy_version": sver, "tf": tf,
                            "ncp": int(ncp), "rev": int(rev), "step5": int(st5),
                            "trades": tot, "wins": wins, "losses": losses,
                            "win_rate": round(wins / tot * 100.0, 1) if tot else 0.0,
                            "profit": round(sum(t["pnl"] for t in tr), 2),
                            "commission": round(sum(t.get("commission", 0.0) for t in tr), 2),
                            "swap": round(sum(t.get("swap", 0.0) for t in tr), 2),
                            "max_trade_dd": dd["worst"], "sum_trade_dd": dd["total"],
                            "balance": rep["final_balance"], "return_pct": rep["return_pct"],
                            "prop_status": rep["status"], "prop_ok": int(rep["ok"]), "prop_reason": rep["reason"],
                            "max_daily_dd_pct": rep["max_daily_dd_pct"], "max_dd_pct": rep["max_dd_pct"],
                            "max_floating_pct": rep["max_floating_loss_pct"],
                            "consistency_pct": rep["consistency_pct"], "target_hit": int(rep["target_hit"]),
                        })
                    emit_progress("MASSIVE", min(cur, total_runs), total_runs, f"{sym} {tf} {strat}")
    finally:
        _SILENT_TRADE_LOGS = False
        _SILENT_CACHE_LOGS = False

    ranked = sorted(results, key=lambda r: r["profit"], reverse=True)
    for i, r in enumerate(ranked[:30], start=1):
        col = GREEN if r["profit"] > 0 else (RED if r["profit"] < 0 else YELLOW)
        ptxt = paint(f"{r['profit']:+.2f}", col)
        pr = f" | PROP={r.get('prop_status', '-')}" if PROP_MODE else ""
        print(f"{i:>3} | {r['symbol']:<13} | {r['strategy']:<20} v{r['strategy_version']} | {r['tf']:<4} | "
              f"NCP={r['ncp']} REV={r['rev']} 5%={r['step5']} | T={r['trades']:>4} W%={r['win_rate']:>5.1f} | "
              f"{ptxt} | DDtrade={r['max_trade_dd']:.2f}{pr}")
    if PROP_MODE and results:
        ok = sum(1 for r in results if r.get("prop_ok"))
        log_msg(f"[PROP] Run conformi: {ok}/{len(results)}", CYAN, force=True)
    saved = save_massive_summary_csv(ranked)
    if saved:
        log_msg(f"[CSV] Riepilogo salvato in: {saved}", GREEN, force=True)


# =====================================================================
# MAIN
# =====================================================================
def _parse_param_args(items):
    out = {}
    for it in items or []:
        if "=" not in it:
            raise StrategyError(f"--param malformato: {it} (atteso nome=valore)")
        k, v = it.split("=", 1)
        out[k.strip()] = v.strip()
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--symbol", default=ACTIVE_SYMBOL)
    p.add_argument("--symbols", default=None)
    p.add_argument("--tf", default=SIGNAL_TIMEFRAME)
    p.add_argument("--tfs", default=None)
    p.add_argument("--date-from", default=None)
    p.add_argument("--date-to", default=None)
    p.add_argument("--strategy", default=STRATEGY_NAME)
    p.add_argument("--strategies", default=None, help="Lista strategie per il massivo, es. A,B")
    p.add_argument("--strategy-dir", default=None)
    p.add_argument("--param", action="append", default=None, help="nome=valore (ripetibile)")
    p.add_argument("--describe-strategies", action="store_true")
    p.add_argument("--massive", action="store_true")
    p.add_argument("--rebuild-cache", action="store_true")
    p.add_argument("--cache-only", action="store_true")
    p.add_argument("--list-strategies", action="store_true")
    p.add_argument("--trades-json", default=None)
    p.add_argument("--trade-mode", choices=["NORMAL", "INVERSE"], default=None)
    p.add_argument("--tp-percent", type=float, default=None)
    p.add_argument("--max-spread-points", type=float, default=None)
    p.add_argument("--lot-mode", choices=["FIXED", "RISK"], default=None)
    p.add_argument("--risk-percent", type=float, default=None)
    p.add_argument("--fixed-lot", type=float, default=None)
    p.add_argument("--sl-reversal", choices=["0", "1"], default=None)
    p.add_argument("--sl-rev-threshold", type=float, default=None)
    p.add_argument("--sl-rev-mult", type=float, default=None)
    p.add_argument("--step-5pct", choices=["0", "1"], default=None)
    p.add_argument("--step-5pct-val", type=float, default=None)
    p.add_argument("--next-candle-profit", choices=["0", "1"], default=None)
    p.add_argument("--ncp-wait-bars", type=int, default=None)
    p.add_argument("--initial-balance", type=float, default=None)
    p.add_argument("--leverage", type=int, default=None)
    p.add_argument("--prop-mode", choices=["0", "1"], default=None)
    p.add_argument("--prop-daily-dd", type=float, default=None)
    p.add_argument("--prop-max-dd", type=float, default=None)
    p.add_argument("--prop-dd-trailing", choices=["0", "1"], default=None)
    p.add_argument("--prop-consistency", type=float, default=None)
    p.add_argument("--prop-target", type=float, default=None)
    p.add_argument("--prop-max-floating", type=float, default=None)
    p.add_argument("--single-report", choices=["0", "1"], default=None)
    p.add_argument("--report-dir", default=None)
    p.add_argument("--raw-dir", default=None)
    p.add_argument("--cache-dir", default=None)
    p.add_argument("--execution", choices=["BAR", "TICK"], default=None)
    p.add_argument("--slippage-points", type=float, default=None)
    p.add_argument("--commission-per-lot-side", type=float, default=None)
    p.add_argument("--swap-long", type=float, default=None)
    p.add_argument("--swap-short", type=float, default=None)
    p.add_argument("--swap-rollover-hour", type=int, default=None)
    args = p.parse_args()

    global FORCE_REBUILD_TICK_CACHE, _SILENT_CACHE_LOGS, _AUTO_CACHE_BUILT_COUNT
    global TRADE_MODE, TP_PERCENT, MAX_SPREAD_POINTS, LOT_SIZING_MODE, RISK_PERCENT, DEFAULT_FIXED_LOT
    global ENABLE_SL_REVERSAL, SL_REVERSAL_THRESHOLD, SL_REVERSAL_LOT_MULTIPLIER
    global ENABLE_TP_SL_STEP_5PCT, TP_SL_STEP_PCT, ENABLE_NEXT_CANDLE_PROFIT, NEXT_CANDLE_WAIT_BARS
    global INITIAL_BALANCE, LEVERAGE, PROP_MODE, PROP_DAILY_DD_PCT, PROP_MAX_DD_PCT
    global PROP_DD_TRAILING, PROP_CONSISTENCY_PCT, PROP_TARGET_PCT, PROP_MAX_FLOATING_PCT
    global SINGLE_REPORT_ENABLED, MASSIVE_RESULTS_CSV_DIR, RAW_DATA_DIR, CACHE_DIR, STRATEGY_DIR
    global EXECUTION_MODE, SLIPPAGE_POINTS, COMMISSION_PER_LOT_SIDE
    global SWAP_LONG_PER_LOT_NIGHT, SWAP_SHORT_PER_LOT_NIGHT, SWAP_ROLLOVER_HOUR

    FORCE_REBUILD_TICK_CACHE = bool(args.rebuild_cache)
    if args.raw_dir:
        RAW_DATA_DIR = Path(args.raw_dir)
    if args.cache_dir:
        CACHE_DIR = args.cache_dir
    if args.strategy_dir:
        STRATEGY_DIR = Path(args.strategy_dir)
    if args.initial_balance is not None and args.initial_balance > 0:
        INITIAL_BALANCE = float(args.initial_balance)
    if args.leverage is not None and args.leverage >= 1:
        LEVERAGE = int(args.leverage)
    if args.prop_mode is not None:
        PROP_MODE = args.prop_mode == "1"
    if args.prop_dd_trailing is not None:
        PROP_DD_TRAILING = args.prop_dd_trailing == "1"
    if args.prop_daily_dd is not None:
        PROP_DAILY_DD_PCT = args.prop_daily_dd
    if args.prop_max_dd is not None:
        PROP_MAX_DD_PCT = args.prop_max_dd
    if args.prop_consistency is not None:
        PROP_CONSISTENCY_PCT = args.prop_consistency
    if args.prop_target is not None:
        PROP_TARGET_PCT = args.prop_target
    if args.prop_max_floating is not None:
        PROP_MAX_FLOATING_PCT = args.prop_max_floating
    if args.single_report is not None:
        SINGLE_REPORT_ENABLED = args.single_report == "1"
    if args.report_dir:
        MASSIVE_RESULTS_CSV_DIR = args.report_dir
    if args.execution is not None:
        EXECUTION_MODE = args.execution
    if args.slippage_points is not None:
        SLIPPAGE_POINTS = max(0.0, args.slippage_points)
    if args.commission_per_lot_side is not None:
        COMMISSION_PER_LOT_SIDE = max(0.0, args.commission_per_lot_side)
    if args.swap_long is not None:
        SWAP_LONG_PER_LOT_NIGHT = args.swap_long
    if args.swap_short is not None:
        SWAP_SHORT_PER_LOT_NIGHT = args.swap_short
    if args.swap_rollover_hour is not None and 0 <= args.swap_rollover_hour <= 23:
        SWAP_ROLLOVER_HOUR = int(args.swap_rollover_hour)

    if args.describe_strategies:
        print(json.dumps(discover_strategies(quiet=True), indent=2, default=str))
        return
    if args.list_strategies:
        print(",".join(m["name"] for m in discover_strategies(quiet=True)))
        return

    if not args.massive:
        if args.trade_mode is not None:
            TRADE_MODE = args.trade_mode
        if args.tp_percent is not None:
            TP_PERCENT = args.tp_percent
        if args.max_spread_points is not None:
            MAX_SPREAD_POINTS = args.max_spread_points
        if args.lot_mode is not None:
            LOT_SIZING_MODE = args.lot_mode
        if args.risk_percent is not None:
            RISK_PERCENT = args.risk_percent
        if args.fixed_lot is not None:
            DEFAULT_FIXED_LOT = args.fixed_lot
        if args.sl_reversal is not None:
            ENABLE_SL_REVERSAL = args.sl_reversal == "1"
        if args.sl_rev_threshold is not None:
            SL_REVERSAL_THRESHOLD = args.sl_rev_threshold
        if args.sl_rev_mult is not None:
            SL_REVERSAL_LOT_MULTIPLIER = args.sl_rev_mult
        if args.step_5pct is not None:
            ENABLE_TP_SL_STEP_5PCT = args.step_5pct == "1"
        if args.step_5pct_val is not None:
            TP_SL_STEP_PCT = args.step_5pct_val
        if args.next_candle_profit is not None:
            ENABLE_NEXT_CANDLE_PROFIT = args.next_candle_profit == "1"
        if args.ncp_wait_bars is not None:
            NEXT_CANDLE_WAIT_BARS = args.ncp_wait_bars

    sel_syms = [x.strip().upper() for x in args.symbols.split(",") if x.strip()] if args.symbols else None
    sel_tfs = [x.strip().upper() for x in args.tfs.split(",") if x.strip()] if args.tfs else None
    sel_strats = [x.strip().upper() for x in args.strategies.split(",") if x.strip()] if args.strategies else None

    try:
        param_overrides = _parse_param_args(args.param)
    except StrategyError as e:
        log_msg(f"[ERROR] {e}", RED, force=True)
        sys.exit(EXIT_GENERIC)

    if args.cache_only:
        tfs = sel_tfs if sel_tfs else (list(MASSIVE_TIMEFRAMES) if args.massive else [args.tf.upper()])
        syms = sel_syms if sel_syms else (list(SYMBOL_CONFIGS.keys()) if args.massive else [args.symbol.upper()])
        pairs = [(s, t) for s in syms for t in tfs]
        _SILENT_CACHE_LOGS = True
        ok = err = 0
        emit_progress("CACHE", 0, max(1, len(pairs)), "Preparazione cache")
        for i, (s, t) in enumerate(pairs, start=1):
            if s not in SYMBOL_CONFIGS:
                err += 1
                emit_progress("CACHE", i, max(1, len(pairs)), f"{s} {t}")
                continue
            cfg = get_symbol_config(s)
            if resolve_raw_csv(cfg["symbol"], cfg.get("csv_path"), RAW_DATA_DIR) is None:
                log_missing_raw(s)
                err += 1
            else:
                try:
                    d = load_tf_direct_from_ticks(cfg, t, force_rebuild=args.rebuild_cache, silent_build=True)
                    log_msg(f"[CACHE OK] {s} {t}: {len(d)} barre", GREEN, force=True)
                    ok += 1
                except Exception as e:
                    log_msg(f"[ERROR] {s} {t}: {e}", RED, force=True)
                    err += 1
            emit_progress("CACHE", i, max(1, len(pairs)), f"{s} {t}")
        _SILENT_CACHE_LOGS = False
        if ok == 0 and err:
            sys.exit(EXIT_DATA_MISSING)
        return

    if args.massive or (not sys.argv[1:] and ENABLE_MASSIVE_TEST):
        run_massive_test(sel_syms, sel_tfs, sel_strats, args.date_from, args.date_to)
        return

    # ---------------- SINGOLO ----------------
    cfg = get_symbol_config(args.symbol)
    tf = args.tf.strip().upper()
    strat = args.strategy.strip().upper()
    tick_mode = EXECUTION_MODE.upper() == "TICK"
    raw = resolve_raw_csv(cfg["symbol"], cfg.get("csv_path"), RAW_DATA_DIR)
    if raw is None:
        log_missing_raw(cfg["symbol"], tick_mode)
        sys.exit(EXIT_DATA_MISSING)

    log_msg(prop_config_text(), CYAN, force=True)
    log_msg(costs_config_text(), CYAN, force=True)

    _SILENT_CACHE_LOGS = True
    _AUTO_CACHE_BUILT_COUNT = 0
    try:
        bars = load_tf_direct_from_ticks(cfg, tf, silent_build=True)
        for extra in required_tfs_for(strat, tf)[1:]:
            load_tf_direct_from_ticks(cfg, extra, silent_build=True)
    except FileNotFoundError as e:
        _SILENT_CACHE_LOGS = False
        log_msg(f"[ERROR] {e}", RED, force=True)
        sys.exit(EXIT_DATA_MISSING)
    except StrategyError as e:
        _SILENT_CACHE_LOGS = False
        log_msg(f"[ERROR] {e}", RED, force=True)
        sys.exit(EXIT_GENERIC)
    _SILENT_CACHE_LOGS = False
    if _AUTO_CACHE_BUILT_COUNT:
        log_msg(f"[AUTO-CACHE] Costruiti {_AUTO_CACHE_BUILT_COUNT} Parquet mancanti.", CYAN, force=True)
    if bars is None or bars.empty:
        log_msg(f"[ERROR] {cfg['symbol']} {tf}: nessuna barra costruita dai tick.", RED, force=True)
        sys.exit(EXIT_DATA_MISSING)

    try:
        if tick_mode:
            log_msg(f"[TICK] Segnali su barre {tf} | esecuzione su tick: {raw}", CYAN, force=True)
            eng = run_single_backtest_tick(cfg, tf, strat, bars, raw,
                                           date_from=args.date_from, date_to=args.date_to,
                                           emit=True, param_overrides=param_overrides)
        else:
            eng = run_single_backtest(cfg, tf, strat, df_tf=bars, emit_bar_progress=True,
                                      date_from=args.date_from, date_to=args.date_to,
                                      param_overrides=param_overrides)
    except StrategyError as e:
        log_msg(f"[ERROR] {e}", RED, force=True)
        sys.exit(EXIT_GENERIC)

    if eng is None:
        log_msg(f"[ERROR] {cfg['symbol']} {tf}: nessun risultato nell'intervallo {args.date_from} -> {args.date_to}.",
                RED, force=True)
        sys.exit(EXIT_DATA_MISSING)

    net = round(sum(t["pnl"] for t in eng.closed_trades), 2)
    rep = eng.prop.report()
    st = compute_single_stats(eng)
    dd = st["dd"]
    log_msg(f"[DONE] {eng.symbol} [{eng.tf}] {strat} ({eng.execution_mode}): {len(eng.closed_trades)} trade | "
            f"Netto: {net:+.2f} | Balance: {eng.balance:.2f}", GREEN if net >= 0 else RED, force=True)
    log_msg(f"[COSTI] commissioni {-st['total_commission']:.2f} | swap {st['total_swap']:+.2f}", CYAN, force=True)
    cons = "n/d" if rep["consistency_ok"] is None else ("OK" if rep["consistency_ok"] else "KO")
    log_msg(f"[PROP] {rep['status']} | Leva 1:{rep['leverage']} | Return {rep['return_pct']:+.2f}% | "
            f"DDday {rep['max_daily_dd_pct']:.2f}% | DDmax {rep['max_dd_pct']:.2f}% | "
            f"Float {rep['max_floating_loss_pct']:.2f}% | Cons {rep['consistency_pct']} ({cons})"
            + (f" | {rep['reason']}" if rep["reason"] else ""),
            GREEN if (rep["ok"] or not rep["enabled"]) else RED, force=True)
    log_msg(f"[DD-TRADE] peggiore {dd['worst']:.2f} (ticket {dd['ticket']} @ {dd['time']}) | "
            f"accumulato {dd['total']:.2f} | medio {dd['avg']:.2f} | sott'acqua {dd['underwater']}/{st['total_trades']}",
            CYAN, force=True)

    resolved_params = {}
    try:
        resolved_params = resolve_params(load_strategy(strat)[0], param_overrides)
    except Exception:
        pass

    report_path = None
    if SINGLE_REPORT_ENABLED:
        try:
            report_path = save_single_trades_csv(eng, strat, args.date_from, args.date_to,
                                                 args.report_dir, resolved_params)
            if report_path:
                log_msg(f"[REPORT] CSV operazioni salvato: {report_path}", GREEN, force=True)
                pf = st["profit_factor"]
                pft = "inf" if pf == float("inf") else ("n/d" if pf is None else f"{pf:.2f}")
                log_msg(f"[STATS] T={st['total_trades']} W={st['wins']} L={st['losses']} BE={st['breakeven']} | "
                        f"W%={st['win_rate_pct']:.2f} | PF={pft} | Exp={st['expectancy']:+.2f} | "
                        f"DDclosed={st['max_dd_closed_pct']:.2f}%", CYAN, force=True)
        except Exception as e:
            log_msg(f"[REPORT] Errore salvataggio CSV: {e}", RED, force=True)

    if args.trades_json:
        payload = {
            "symbol": eng.symbol, "tf": eng.tf, "strategy": strat,
            "strategy_params": resolved_params,
            "execution": eng.execution_mode, "balance": eng.balance, "equity": eng.equity,
            "prop": rep, "report_csv": report_path, "dd_summary": dd,
            "costs": {"commission": st["total_commission"], "swap": st["total_swap"],
                      "slippage_points": SLIPPAGE_POINTS},
            "exec_stats": eng.exec_stats, "trades": eng.closed_trades,
        }
        with open(args.trades_json, "w", encoding="utf-8") as f:
            json.dump(payload, f, default=str)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as exc:
        log_msg(f"[FATAL] {type(exc).__name__}: {exc}", RED, force=True)
        sys.exit(EXIT_GENERIC)