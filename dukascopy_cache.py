import hashlib
import json
import os
from pathlib import Path

import pandas as pd

TF_RULES = {
    "M1": "1min",
    "M5": "5min",
    "M15": "15min",
    "M30": "30min",
    "H1": "1h",
    "H4": "4h",
    "D1": "1D",
}


def _build_cache_key(csv_path: Path, tf: str, spread_spike_mult: float = 5.0,
                     drop_spread_spikes: bool = False) -> str:
    st = csv_path.stat()
    payload = {
        "path": str(csv_path.resolve()).lower(),
        "size": st.st_size,
        "mtime_ns": st.st_mtime_ns,
        "tf": tf.strip().upper(),
        "price_basis": "bid",
        "spread_spike_mult": float(spread_spike_mult),
        "drop_spread_spikes": bool(drop_spread_spikes),
        "schema_v": 2,
    }
    raw = json.dumps(payload, sort_keys=True).encode("utf-8")
    return hashlib.sha1(raw).hexdigest()[:12]


def _parse_tick_timestamp(series: pd.Series) -> pd.Series:
    if pd.api.types.is_numeric_dtype(series):
        max_val = series.dropna().max()
        unit = "ms" if (pd.notna(max_val) and max_val > 1e12) else "s"
        return pd.to_datetime(series, unit=unit, utc=True, errors="coerce").dt.tz_convert(None)
    return pd.to_datetime(series, utc=True, errors="coerce").dt.tz_convert(None)


def build_tf_from_ticks_chunked(csv_path: Path, symbol: str, tf: str, anomalies_dir: Path,
                                spread_spike_mult: float = 5.0, drop_spread_spikes: bool = False,
                                chunksize: int = 500_000) -> tuple[pd.DataFrame, dict]:
    tf_up = str(tf).strip().upper()
    if tf_up not in TF_RULES:
        raise ValueError(f"Timeframe non supportato: {tf}")
    rule = TF_RULES[tf_up]
    anomalies_parts = []
    tf_parts = []
    total_ticks = 0
    prev_ts = None
    counts = {"ask_le_bid": 0, "non_monotonic_ts": 0, "spread_spike": 0}

    for chunk in pd.read_csv(csv_path, chunksize=chunksize):
        chunk.columns = [c.strip() for c in chunk.columns]
        lower = {c.lower(): c for c in chunk.columns}
        ts_col = lower.get("timestamp") or lower.get("time") or lower.get("datetime")
        bid_col = lower.get("bidprice") or lower.get("bid")
        ask_col = lower.get("askprice") or lower.get("ask")
        if not ts_col or not bid_col:
            raise ValueError(f"Colonne tick non valide in {csv_path}: {list(chunk.columns)}")

        dt = _parse_tick_timestamp(chunk[ts_col])
        bid = pd.to_numeric(chunk[bid_col], errors="coerce")
        ask = pd.to_numeric(chunk[ask_col], errors="coerce") if ask_col else bid
        df = pd.DataFrame({"dt": dt, "bid": bid, "ask": ask}).dropna(subset=["dt", "bid"])
        if df.empty:
            continue
        total_ticks += len(df)

        spread = df["ask"] - df["bid"]
        mask_inv = df["ask"] <= df["bid"]
        if mask_inv.any():
            counts["ask_le_bid"] += int(mask_inv.sum())
            anomalies_parts.append(df.loc[mask_inv, ["dt", "bid", "ask"]].assign(spread=spread[mask_inv], reason="ask_le_bid"))

        ts_ns = df["dt"].astype("int64")
        prev_shifted = ts_ns.shift(1)
        mask_mono = (ts_ns < prev_shifted) if prev_ts is None else (ts_ns < prev_shifted.fillna(prev_ts))
        if mask_mono.any():
            counts["non_monotonic_ts"] += int(mask_mono.sum())
            anomalies_parts.append(df.loc[mask_mono, ["dt", "bid", "ask"]].assign(spread=spread[mask_mono], reason="non_monotonic_ts"))
        prev_ts = int(ts_ns.iloc[-1])

        pos_spread = spread[spread > 0]
        med_spread = float(pos_spread.median()) if not pos_spread.empty else 0.0
        mask_spike = pd.Series(False, index=df.index)
        if med_spread > 0:
            mask_spike = spread > (spread_spike_mult * med_spread)
            if mask_spike.any():
                counts["spread_spike"] += int(mask_spike.sum())
                anomalies_parts.append(df.loc[mask_spike, ["dt", "bid", "ask"]].assign(spread=spread[mask_spike], reason="spread_spike"))

        df_clean = df.loc[~mask_inv].copy()
        if drop_spread_spikes and mask_spike.any():
            df_clean = df_clean.loc[~mask_spike]
        if df_clean.empty:
            continue
        df_clean["spread"] = (df_clean["ask"] - df_clean["bid"]).clip(lower=0.0)
        part = (
            df_clean.set_index("dt")
            .resample(rule, label="left", closed="left")
            .agg(Open=("bid", "first"), High=("bid", "max"), Low=("bid", "min"),
                 Close=("bid", "last"), Volume=("bid", "count"),
                 spread_median=("spread", "median"), spread_max=("spread", "max"))
            .dropna(subset=["Open", "High", "Low", "Close"])
        )
        tf_parts.append(part)

    if not tf_parts:
        empty = pd.DataFrame(columns=["dt", "Open", "High", "Low", "Close", "Volume",
                                      "spread_median", "spread_max", "timestamp"])
        return empty, {"ticks": total_ticks, "anomalies": counts, "anomalies_file": None}

    merged = pd.concat(tf_parts)
    df_tf = (
        merged.groupby(level=0)
        .agg(Open=("Open", "first"), High=("High", "max"), Low=("Low", "min"),
             Close=("Close", "last"), Volume=("Volume", "sum"),
             spread_median=("spread_median", "median"), spread_max=("spread_max", "max"))
        .sort_index()
        .reset_index()
        .rename(columns={"index": "dt"})
    )
    df_tf["timestamp"] = (df_tf["dt"].astype("int64") // 10**9).astype("int64")

    anomalies_file = None
    if anomalies_parts:
        anomalies_dir.mkdir(parents=True, exist_ok=True)
        anomalies_file = anomalies_dir / f"anomalies_{symbol.upper()}.csv"
        pd.concat(anomalies_parts, ignore_index=True).to_csv(anomalies_file, index=False)

    return df_tf, {"ticks": total_ticks, "anomalies": counts,
                   "anomalies_file": str(anomalies_file) if anomalies_file else None}


def load_dukascopy_tf_hybrid(csv_path, symbol: str, tf: str,
                             cache_dir=r"C:\trading\dukascopy\cache",
                             memory_cache: dict | None = None, force_rebuild: bool = False,
                             spread_spike_mult: float = 5.0, drop_spread_spikes: bool = False,
                             chunksize: int = 500_000) -> tuple[pd.DataFrame, dict]:
    path = Path(csv_path)
    if not path.is_file():
        raise FileNotFoundError(f"File CSV tick non trovato: {path}")
    tf_up = str(tf).strip().upper()
    key = _build_cache_key(path, tf_up, spread_spike_mult=spread_spike_mult, drop_spread_spikes=drop_spread_spikes)
    cache_key = f"{symbol.upper()}_{tf_up}_{key}"

    if not force_rebuild and memory_cache is not None and cache_key in memory_cache:
        return memory_cache[cache_key], {"cache": "ram", "key": cache_key}

    out_dir = Path(cache_dir) / symbol.upper()
    parquet_path = out_dir / f"{cache_key}_{tf_up}_bid.parquet"
    pkl_path = out_dir / f"{cache_key}_{tf_up}_bid.pkl"

    if not force_rebuild and parquet_path.is_file():
        df_tf = pd.read_parquet(parquet_path)
        meta = {"cache": "disk_parquet", "path": str(parquet_path), "key": cache_key}
    elif not force_rebuild and pkl_path.is_file():
        df_tf = pd.read_pickle(pkl_path)
        meta = {"cache": "disk_pickle", "path": str(pkl_path), "key": cache_key}
    else:
        df_tf, stats = build_tf_from_ticks_chunked(
            csv_path=path, symbol=symbol, tf=tf_up, anomalies_dir=out_dir,
            spread_spike_mult=spread_spike_mult, drop_spread_spikes=drop_spread_spikes, chunksize=chunksize)
        out_dir.mkdir(parents=True, exist_ok=True)
        try:
            df_tf.to_parquet(parquet_path, index=False)
            saved = str(parquet_path)
        except Exception:
            df_tf.to_pickle(pkl_path)
            saved = str(pkl_path)
        meta = {"cache": "miss_built_from_ticks", "path": saved, "key": cache_key, **stats}

    if memory_cache is not None:
        memory_cache[cache_key] = df_tf
    return df_tf, meta


# =====================================================================
# AGGIUNTA: lettore tick per il motore TICK (stessa logica del build).
# I timestamp sono NORMALIZZATI A NANOSECONDI (datetime64[ns]).
# =====================================================================
def iter_raw_tick_chunks(csv_path, chunksize: int = 500_000):
    path = Path(csv_path)
    if not path.is_file():
        raise FileNotFoundError(f"File CSV tick non trovato: {path}")
    for chunk in pd.read_csv(path, chunksize=chunksize):
        nraw = len(chunk)
        chunk.columns = [c.strip() for c in chunk.columns]
        lower = {c.lower(): c for c in chunk.columns}
        ts_col = lower.get("timestamp") or lower.get("time") or lower.get("datetime")
        bid_col = lower.get("bidprice") or lower.get("bid")
        ask_col = lower.get("askprice") or lower.get("ask")
        if not ts_col or not bid_col:
            raise ValueError(f"Colonne tick non valide in {path}: {list(chunk.columns)}")
        dt = _parse_tick_timestamp(chunk[ts_col])
        bid = pd.to_numeric(chunk[bid_col], errors="coerce")
        ask = pd.to_numeric(chunk[ask_col], errors="coerce") if ask_col else bid
        df = pd.DataFrame({"dt": dt, "bid": bid, "ask": ask}).dropna(subset=["dt", "bid"])
        if df.empty:
            yield (pd.Series(dtype="int64").to_numpy(),
                   pd.Series(dtype="float64").to_numpy(),
                   pd.Series(dtype="float64").to_numpy(), nraw)
            continue
        df["ask"] = df["ask"].fillna(df["bid"])
        yield (df["dt"].astype("datetime64[ns]").astype("int64").to_numpy(),
               df["bid"].to_numpy(dtype="float64"),
               df["ask"].to_numpy(dtype="float64"), nraw)