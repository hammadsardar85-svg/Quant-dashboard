"""Shared closed-candle invalidation rules for Quant Forecast horizons."""
from __future__ import annotations

import pandas as pd

MINUTE_MS = 60_000
HOUR_MS = 60 * MINUTE_MS
DAY_MS = 24 * HOUR_MS
WEEK_MS = 7 * DAY_MS

RULES = {
    "1h": (("15m", 15 * MINUTE_MS, 2), ("1h", HOUR_MS, 1)),
    "4h": (("1h", HOUR_MS, 2), ("4h", 4 * HOUR_MS, 1)),
    "1d": (("1h", HOUR_MS, 2), ("4h", 4 * HOUR_MS, 1)),
    "1w": (("1d", DAY_MS, 1),),
    "1M": (("1w", WEEK_MS, 1),),
}
TIMEFRAME_LABELS = {
    "15m": "15-minute",
    "1h": "hourly",
    "4h": "4-hour",
    "1d": "daily",
    "1w": "weekly",
}


def _beyond(close: float, side: str, level: float) -> bool:
    return close >= level if side == "above" else close <= level


def _closed_rows(frame, bar_ms: int, start_ms: int, now_ms: int,
                 end_ms: int | None, timeframe: str):
    if frame is None or frame.empty or not {
            "timestamp", "high", "low", "close"}.issubset(frame.columns):
        return frame.iloc[0:0] if frame is not None else pd.DataFrame()
    stamps = frame["timestamp"].astype("int64")
    close_ms = stamps + bar_ms
    alignment = (4 * DAY_MS if timeframe == "1w" else 0)
    valid = (
        (stamps >= int(start_ms))
        & (close_ms <= int(now_ms))
        & ((stamps - alignment) % bar_ms == 0)
    )
    if end_ms is not None:
        valid &= close_ms <= int(end_ms)
    return frame.loc[valid].sort_values("timestamp")


def evaluate(horizon: str, levels: dict, frames: dict, start_ms: int,
             now_ms: int, end_ms: int | None = None) -> dict:
    """Evaluate closed candle closes; isolated wicks are reported as caution only."""
    if horizon not in RULES:
        raise ValueError(f"Unsupported Quant Forecast horizon: {horizon}")
    touched = False
    confirmations = []
    for timeframe, bar_ms, needed in RULES[horizon]:
        frame = frames.get(timeframe)
        rows = _closed_rows(
            frame, bar_ms, start_ms, now_ms, end_ms, timeframe)
        if rows.empty:
            continue
        high = rows["high"].astype(float)
        low = rows["low"].astype(float)
        touched |= bool(
            levels.get("below") is not None and (low <= float(levels["below"])).any()
            or levels.get("above") is not None and (high >= float(levels["above"])).any()
        )
        for side, raw_level in levels.items():
            if side not in ("above", "below") or raw_level is None:
                continue
            level = float(raw_level)
            closes = rows["close"].astype(float)
            beyond = closes.map(lambda value: _beyond(value, side, level))
            if needed == 1:
                indices = rows.index[beyond]
            else:
                indices = []
                positions = list(rows.index)
                for pos in range(needed - 1, len(positions)):
                    span = positions[pos - needed + 1:pos + 1]
                    first_ts = int(rows.loc[span[0], "timestamp"])
                    last_ts = int(rows.loc[span[-1], "timestamp"])
                    if (last_ts - first_ts == (needed - 1) * bar_ms
                            and bool(beyond.loc[span].all())):
                        indices.append(span[-1])
            if len(indices):
                last_index = indices[0]
                close_ms = int(rows.loc[last_index, "timestamp"]) + bar_ms
                confirmations.append({
                    "side": side,
                    "level": level,
                    "close": float(rows.loc[last_index, "close"]),
                    "close_ms": close_ms,
                    "basis": (f"{needed} {TIMEFRAME_LABELS[timeframe]} closes in a row"
                              if needed > 1 else
                              f"{TIMEFRAME_LABELS[timeframe]} close"),
                })
    breach = min(confirmations, key=lambda item: item["close_ms"]) if confirmations else None
    return {
        "breached": breach is not None,
        "wick_touched": touched,
        "basis": breach["basis"] if breach else None,
        "close": breach["close"] if breach else None,
        "close_ms": breach["close_ms"] if breach else None,
        "side": breach["side"] if breach else None,
        "level": breach["level"] if breach else None,
    }
