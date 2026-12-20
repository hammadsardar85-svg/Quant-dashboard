"""Unified multi-horizon Monte Carlo forecasts for the Quant Forecast sub-pages.

MATHEMATICALLY LOCKED: the core GARCH + Options + Velocity path engine is the
single source of forecast candle math. Future feature work (including Papu, UI
styling, and Discord alerts) must consume ``build_horizon_bundle`` read-only
and must not mutate or replace its candle math.
"""
from __future__ import annotations

import math
import logging
import time
from copy import copy
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

import numpy as np
import pandas as pd

from core.qf_audit_team import DRIFT_MAX, DRIFT_MIN
from core.indicators import garch
from core.indicators.liquidity import volume_profile
from core.indicators.volatility import hurst

HOUR_MS = 3_600_000
DAY_MS = 24 * HOUR_MS
WEEK_MS = 7 * DAY_MS
PATHS = 3000
SUB_STEPS = 6
SEED = 42
BAND_LOW, BAND_HIGH = 16.0, 84.0
STUDENT_DF = 4.5
SPOT_OUTLIER_LIMIT = 0.15
DIRECTION_DEADBAND = 0.05
DIRECTION_CONVICTION_THRESHOLD = 0.10
log = logging.getLogger(__name__)


@dataclass(frozen=True)
class HorizonSpec:
    label: str
    base_candle: str
    bar_ms: int
    steps: int
    iv_weight: float
    gamma_desk: str
    flow_primary: str
    flow_secondary: str | None
    minimum_history: int
    projected_candle_ms: int
    projected_steps: int
    substeps: int = SUB_STEPS


HORIZONS: dict[str, HorizonSpec] = {
    "1h": HorizonSpec("1-Hour", "15m", 15 * 60_000, 4, 0.35, "live", "15m", "1h", 100,
                      15 * 60_000, 4),
    "4h": HorizonSpec("4-Hour", "15m", 15 * 60_000, 4, 0.35, "live", "15m", "4h", 100,
                      HOUR_MS, 4),
    "1d": HorizonSpec("1-Day (24h)", "1h", HOUR_MS, 6, 0.35, "intraday", "1h", "4h", 100,
                      4 * HOUR_MS, 6),
    "1w": HorizonSpec("1-Week", "4h", 4 * HOUR_MS, 7, 0.50, "weekly", "4h", "1d", 100,
                      DAY_MS, 7),
    "1M": HorizonSpec("1-Month", "1d", DAY_MS, 5, 0.60, "monthly", "1d", "1w", 100,
                      WEEK_MS, 5),
}

FACTOR_WEIGHTS = {
    "Momentum": 0.19,
    "Value Area": 0.19,
    "Taker Delta": 0.19,
    "Open Interest": 0.14,
    "Funding": 0.14,
    "IV Skew": 0.09,
    "Dealer Gamma": 0.02,
    "Liquidation Pressure": 0.02,
    "Price Structure": 0.02,
}


def reset_qf_calibration_state(store, now_ms: int | None = None) -> dict[str, dict]:
    """Reject resets so frozen calibration values cannot be erased by a worker path."""
    raise PermissionError("Quant Forecast calibration is frozen by audit-only policy.")


def load_daily_plan_window(store, now_ms: int) -> tuple[int, list[dict], dict | None]:
    """Load the current UTC day's persisted daily plans and active version."""
    if store is None or not hasattr(store, "qf_plans"):
        raise ValueError("A store with daily-plan reads is required.")
    from core import quant_forecast

    day_ms = quant_forecast.day_start(int(now_ms))
    rows = store.qf_plans(day_ms)
    if not rows:
        rows = [
            row for row in store.qf_plans(limit=10000)
            if int(row.get("day_ms") or 0) == day_ms
        ]
    active = max(
        (row for row in rows if str(row.get("status") or "").lower() == "active"),
        key=lambda row: (int(row.get("version") or 0), int(row.get("id") or 0)),
        default=None,
    )
    return day_ms, rows, active


def json_safe_copy(value: Any, _ancestors: set[int] | None = None) -> Any:
    """Return a detached JSON-compatible copy, replacing cycles rather than propagating them."""
    ancestors = set() if _ancestors is None else _ancestors
    if value is None or isinstance(value, (str, bool, int, float)):
        if isinstance(value, float) and not math.isfinite(value):
            return None
        return value
    if isinstance(value, np.generic):
        return json_safe_copy(value.item(), ancestors)
    if isinstance(value, np.ndarray):
        return json_safe_copy(value.tolist(), ancestors)
    if isinstance(value, pd.DataFrame):
        return json_safe_copy(value.to_dict(orient="records"), ancestors)
    if isinstance(value, pd.Series):
        return json_safe_copy(value.tolist(), ancestors)
    if isinstance(value, Mapping):
        identity = id(value)
        if identity in ancestors:
            return "[circular reference omitted]"
        ancestors.add(identity)
        copied = {str(key): json_safe_copy(item, ancestors) for key, item in value.items()}
        ancestors.remove(identity)
        return copied
    if isinstance(value, (list, tuple, set)):
        identity = id(value)
        if identity in ancestors:
            return "[circular reference omitted]"
        ancestors.add(identity)
        copied = [json_safe_copy(item, ancestors) for item in value]
        ancestors.remove(identity)
        return copied
    if hasattr(value, "model_dump"):
        return json_safe_copy(value.model_dump(), ancestors)
    return str(value)


def _clip(value: float, lo: float = -1.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, float(value)))


def _finite(value) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def _direction_from_drift(net_drift: float) -> str:
    if net_drift > DIRECTION_DEADBAND:
        return "bullish"
    if net_drift < -DIRECTION_DEADBAND:
        return "bearish"
    return "neutral"


def _direction_with_mc_agreement(
        raw_net_score: float, origin: float,
        mc_median_close: float) -> tuple[str, str]:
    if abs(raw_net_score) < DIRECTION_CONVICTION_THRESHOLD:
        return "neutral", "weak_score"
    mc_move = mc_median_close - origin
    if mc_move == 0.0 or raw_net_score * mc_move <= 0.0:
        return "neutral", "mc_median_disagrees"
    return ("bullish" if raw_net_score > 0 else "bearish"), "directional_agreement"


def _centered_skewed_innovations(student: np.ndarray,
                                  skew_tail: float) -> np.ndarray:
    if not skew_tail:
        return student
    z = student - skew_tail * np.abs(student)
    z -= np.mean(z, axis=0, keepdims=True)
    scale = np.std(z, axis=0, keepdims=True)
    if not np.isfinite(scale).all() or np.any(scale <= 0.0):
        raise ValueError("Skewed Monte Carlo innovations have invalid variance.")
    return z / scale


def _active_sigma_level(active_sigma_band: str | None) -> int:
    try:
        value = float(str(active_sigma_band or "1σ").replace("σ", "").strip())
    except (TypeError, ValueError):
        value = 1.0
    if value >= 2.5:
        return 3
    if value >= 1.25:
        return 2
    return 1


def _primary_target_from_bands(sim: dict) -> tuple[float | None, str]:
    net_drift = float(sim.get("net_drift") or 0.0)
    origin = _finite(sim.get("origin"))
    mc_median_close = _finite(sim.get("mc_median_close"))
    attribution = sim.get("factor_attribution") or {}
    raw_score = _finite(attribution.get("raw_net_score"))
    if mc_median_close is not None and origin is not None:
        regime, _ = _direction_with_mc_agreement(
            net_drift if raw_score is None else raw_score,
            origin, mc_median_close)
    else:
        regime = _direction_from_drift(net_drift)
    if regime == "neutral":
        close = (sim.get("projected_close") or {}).get("price")
        return (float(close) if close is not None else None), "NEUTRAL"
    side = "UP" if regime == "bullish" else "DOWN"
    endpoint = sim.get("projected_high" if side == "UP" else "projected_low") or {}
    exact = sim.get("exact_target_price")
    exact_is_directional = (
        exact is not None and origin is not None
        and (float(exact) > origin if side == "UP" else float(exact) < origin)
    )
    value = exact if exact_is_directional else endpoint.get("price")
    if value is None:
        return None, side
    return float(value), side


def _sync_primary_target(sim: dict) -> None:
    close = sim.get("projected_close") or {}
    price = _finite(close.get("price"))
    if price is None:
        price = _finite(sim.get("exact_target_price"))
    regime = str(sim.get("directional_regime") or "").lower()
    if regime == "bullish":
        side = "UP"
    elif regime == "bearish":
        side = "DOWN"
    else:
        _, side = _primary_target_from_bands(sim)
    if price is not None:
        price = round(price, 2)
        sim["exact_target_price"] = price
        sim["expected_close"] = price
        if isinstance(close, dict):
            close["price"] = price
    sim["primary_target_price"] = round(price, 2) if price is not None else None
    sim["primary_target_side"] = side
    target = {}
    if price is not None:
        target["price"] = round(price, 2)
        target["name"] = "projected_close"
        target_time = close.get("t_ms") or sim.get("exact_target_time_ms")
        if target_time is not None:
            target["t_ms"] = int(target_time)
    if target.get("t_ms") is not None:
        target["time_pkt"] = _pkt_time(int(target["t_ms"]), str(sim.get("horizon") or "") in ("1w", "1M"))
    sim["primary_target"] = target


def _sync_secondary_target(sim: dict) -> None:
    sim["secondary_target"] = {}


def candle_open_ms(horizon: str, now_ms: int) -> int:
    spec = HORIZONS[horizon]
    if horizon == "1w":
        epoch_monday = 4 * DAY_MS
        return now_ms - (now_ms - epoch_monday) % WEEK_MS
    if horizon == "1M":
        from datetime import datetime, timezone
        d = datetime.fromtimestamp(now_ms / 1000, timezone.utc)
        return int(datetime(d.year, d.month, 1, tzinfo=timezone.utc).timestamp() * 1000)
    if horizon == "1d":
        return now_ms - now_ms % DAY_MS
    if horizon == "1h":
        return now_ms - now_ms % HOUR_MS
    if horizon == "4h":
        return now_ms - now_ms % (4 * HOUR_MS)
    return now_ms - now_ms % spec.bar_ms


def window_bounds(horizon: str, now_ms: int) -> tuple[int, int]:
    """Return the PKT-defined anchor and close as UTC epoch milliseconds."""
    start = candle_open_ms(horizon, now_ms)
    if horizon == "1M":
        d = datetime.fromtimestamp(start / 1000, timezone.utc)
        next_month = datetime(d.year + (d.month == 12), 1 if d.month == 12 else d.month + 1,
                              1, tzinfo=timezone.utc)
        end = int(next_month.timestamp() * 1000)
    elif horizon == "1w":
        end = start + WEEK_MS
    elif horizon == "1d":
        end = start + DAY_MS
    elif horizon == "1h":
        end = start + HOUR_MS
    else:
        end = start + 4 * HOUR_MS
    return start, end


def cache_key(horizon: str, candle_open_ms: int, spot: float | None) -> tuple[str, int, int]:
    rounded = int(round(float(spot or 0.0)))
    return (horizon, int(candle_open_ms), rounded)


def has_perp_market_data(m) -> bool:
    """Only Gate's BTC_USDT perpetual feed is a valid Quant Forecast price source."""
    snapshot = getattr(m, "spot", None)
    return bool(
        getattr(snapshot, "available", False)
        and str(getattr(snapshot, "source", "")).lower() == "gate.io btc_usdt perp"
        and str(getattr(snapshot, "symbol", "")).upper() == "BTC_USDT PERP"
    )


def _perp_price(m, fallback: float | None = None) -> float | None:
    if not has_perp_market_data(m):
        return None
    snapshot = m.spot
    value = getattr(snapshot, "last", None)
    if value is None:
        value = fallback
    try:
        price = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return price if math.isfinite(price) and price > 0 else None


def _frame(m, horizon: str) -> pd.DataFrame | None:
    if not has_perp_market_data(m):
        return None
    spec = HORIZONS[horizon]
    df = (getattr(getattr(m, "spot", None), "frames", None) or {}).get(spec.base_candle)
    if df is None or df.empty:
        return None
    return df.copy()


def sanitize_spot_tick(m, now_ms: int):
    """Replace a spot tick more than 15% from the latest closed hourly close."""
    spot = getattr(m, "spot", None)
    frames = getattr(spot, "frames", None) or {}
    hourly = frames.get("1h")
    if (hourly is None or hourly.empty
            or not {"timestamp", "close"}.issubset(hourly.columns)):
        return m
    closed = hourly[
        hourly["timestamp"].astype("int64") + HOUR_MS <= int(now_ms)
    ].sort_values("timestamp")
    if closed.empty:
        return m
    try:
        reference = float(closed["close"].iloc[-1])
    except (TypeError, ValueError, OverflowError):
        return m
    if not math.isfinite(reference) or reference <= 0:
        log.warning(
            "Cannot validate spot tick against invalid latest closed 1h close %r",
            reference,
        )
        return m
    raw_tick = getattr(spot, "last", None)
    if raw_tick is None:
        return m
    try:
        tick = float(raw_tick)
    except (TypeError, ValueError, OverflowError):
        tick = math.nan
    if math.isfinite(tick) and tick > 0 and reference > 0:
        deviation = abs(tick - reference) / reference
        if deviation <= SPOT_OUTLIER_LIMIT:
            return m
    else:
        deviation = math.inf
    log.warning(
        "Ignoring outlier spot tick %.2f (%.2f%% from latest closed 1h close %.2f)",
        tick, deviation * 100, reference,
    )
    if hasattr(spot, "model_copy"):
        safe_spot = spot.model_copy(update={"last": reference})
    else:
        safe_spot = copy(spot)
        safe_spot.last = reference
    if hasattr(m, "model_copy"):
        return m.model_copy(update={"spot": safe_spot})
    safe_market = copy(m)
    safe_market.spot = safe_spot
    return safe_market


def current_horizon_atr(m, horizon: str) -> float | None:
    """Return the latest ATR in the horizon's base-candle units."""
    df = _frame(m, horizon)
    if df is None or not {"high", "low", "close"}.issubset(df.columns):
        return None
    from core.indicators.volatility import atr

    values = atr(df)
    if values.empty or pd.isna(values.iloc[-1]):
        return None
    value = float(values.iloc[-1])
    return value if math.isfinite(value) and value > 0 else None


def spot_drift_reanchor_reason(payload: dict, horizon: str, version: int,
                               created_ms: int, now_ms: int, spot: float,
                               current_atr: float | None) -> str | None:
    """Weekly and monthly anchors are immutable; spot drift never replaces their baseline."""
    return None


def _window_open_price(df: pd.DataFrame, window_open_ms: int,
                       bar_ms: int | None = None) -> float:
    timestamps = pd.to_numeric(df["timestamp"], errors="coerce")
    exact = df.loc[timestamps == int(window_open_ms)]
    if not exact.empty:
        return float(exact.iloc[-1]["open"])
    if bar_ms is None:
        historical = df.loc[timestamps <= int(window_open_ms)]
        return float(historical.iloc[-1]["close"]) if not historical.empty else float("nan")
    historical = df.loc[timestamps + int(bar_ms) <= int(window_open_ms)]
    return float(historical.iloc[-1]["close"]) if not historical.empty else float("nan")


def _annualized_rv(closes: np.ndarray, bar_ms: int) -> float | None:
    if len(closes) < 21:
        return None
    r = np.diff(np.log(closes[np.isfinite(closes) & (closes > 0)]))
    if len(r) < 20:
        return None
    sigma = float(np.std(r, ddof=1))
    if not math.isfinite(sigma) or sigma <= 0:
        return None
    bars_per_year = 365 * DAY_MS // bar_ms
    return sigma * math.sqrt(bars_per_year)


def _garch_sigmas(df: pd.DataFrame, spec: HorizonSpec) -> tuple[list[float], dict]:
    closes = df["close"].astype(float).to_numpy()
    returns = garch.log_returns(closes)
    if len(returns) < spec.minimum_history:
        sigma = float(np.std(returns, ddof=1)) if len(returns) > 1 else None
        if sigma is None or not math.isfinite(sigma) or sigma <= 0:
            return [], {"method": "rolling std fallback", "available": False, "reason": "insufficient history"}
        sigmas = [sigma * math.sqrt(spec.projected_candle_ms / spec.bar_ms)] * spec.projected_steps
        rv_ann = sigma * math.sqrt((365 * DAY_MS) / spec.bar_ms)
        return sigmas, {
            "method": "rolling std fallback",
            "available": True,
            "alpha": None,
            "beta": None,
            "rv_ann": rv_ann,
            "fit_bars": len(returns),
        }

    fit = garch.fit(returns, hours=500)
    if fit is None:
        sigma = float(np.std(returns[-500:], ddof=1))
        sigmas = [sigma * math.sqrt(spec.projected_candle_ms / spec.bar_ms)] * spec.projected_steps
        rv_ann = sigma * math.sqrt((365 * DAY_MS) / spec.bar_ms)
        return sigmas, {"method": "rolling std fallback", "available": True, "rv_ann": rv_ann,
                        "alpha": None, "beta": None, "fit_bars": len(returns)}

    base_per_projection = max(1, spec.projected_candle_ms // spec.bar_ms)
    sigmas = []
    for k in range(spec.projected_steps):
        variance = sum(max(fit.var_ahead(k * base_per_projection + j + 1), 0.0)
                       for j in range(base_per_projection))
        sigmas.append(math.sqrt(variance))
    rv_ann = math.sqrt(max(float(fit.var_ahead(1)), 0.0)) * math.sqrt((365 * DAY_MS) / spec.bar_ms)
    return sigmas, {"method": "GARCH(1,1)", "available": True, "alpha": fit.alpha, "beta": fit.beta,
                    "rv_ann": rv_ann, "fit_bars": fit.n,
                    "compression": round(fit.compression, 3)}


def _iv_from_m(m) -> tuple[float | None, float | None]:
    options = getattr(m, "options", None)
    if options is None or not getattr(options, "available", False):
        return None, None
    iv = getattr(options, "iv_atm", None)
    skew = getattr(options, "iv_skew", None)
    iv = float(iv) if iv is not None and math.isfinite(float(iv)) else None
    skew = float(skew) if skew is not None and math.isfinite(float(skew)) else None
    return iv, skew


def _gamma(m, desk: str) -> dict:
    options = getattr(m, "options", None)
    if options is None or not getattr(options, "available", False):
        return {"available": False, "regime": "unknown"}
    own = (getattr(options, "gamma_by_desk", None) or {}).get(desk)
    if isinstance(own, dict) and own.get("available"):
        return own
    gamma = getattr(options, "gamma", None)
    return gamma if isinstance(gamma, dict) else {"available": False, "regime": "unknown"}


def _perp_adjusted_gamma(m, desk: str) -> dict:
    gamma = json_safe_copy(_gamma(m, desk))
    if not gamma.get("available") or not has_perp_market_data(m):
        return gamma
    options = getattr(m, "options", None)
    index_spot = gamma.get("spot") or getattr(options, "underlying_price", None)
    snapshot = m.spot
    perp_mark = (getattr(snapshot, "perp_mark_price", None)
                 or getattr(snapshot, "last", None))
    try:
        index_spot = float(index_spot)
        perp_mark = float(perp_mark)
    except (TypeError, ValueError, OverflowError):
        index_spot = perp_mark = math.nan
    if not (math.isfinite(index_spot) and index_spot > 0
            and math.isfinite(perp_mark) and perp_mark > 0):
        gamma.update({
            "available": False,
            "regime": "unknown",
            "basis_error": "Perp mark or Deribit index price unavailable; unadjusted gamma levels omitted.",
        })
        for key in ("call_wall", "put_wall", "zero_gamma_level", "max_gamma_strike"):
            gamma.pop(key, None)
        return gamma
    basis = perp_mark - index_spot
    gamma["deribit_index_spot"] = index_spot
    gamma["perp_mark_price"] = perp_mark
    gamma["perp_basis"] = basis
    for key in ("call_wall", "put_wall", "zero_gamma_level", "max_gamma_strike"):
        if gamma.get(key) is not None:
            gamma[key] = round(float(gamma[key]) + basis, 2)
    return gamma


def _flow_frame(m, spec: HorizonSpec) -> pd.DataFrame | None:
    flow = getattr(m, "taker_flow", None)
    frames = (getattr(flow, "frames", None) or {}) if getattr(flow, "available", False) else {}
    if str(getattr(flow, "contract", "")).upper() != "BTC_USDT":
        return None
    df = frames.get(spec.flow_primary)
    if df is None or df.empty:
        df = frames.get(spec.flow_secondary) if spec.flow_secondary else None
    return None if df is None or df.empty else df.copy()


def _macro_events_in_window(m, now_ms: int, end_ms: int) -> list[dict]:
    calendar = getattr(m, "calendar", None)
    if calendar is None or not getattr(calendar, "available", False):
        return []
    out = []
    for event in getattr(calendar, "events", []) or []:
        t = event.get("time_ms")
        if (t is not None and now_ms <= int(t) < end_ms
                and str(event.get("impact", "")).lower() == "high"
                and str(event.get("country", "")).upper() in ("USD", "")):
            out.append(event)
    return out


def _realized_horizon_tier_thresholds(
        frame: pd.DataFrame, spec: HorizonSpec,
        bar_ms: int | None = None) -> dict[str, float] | None:
    closes = frame["close"].astype(float).to_numpy()
    closes = closes[np.isfinite(closes) & (closes > 0.0)]
    interval_ms = int(bar_ms or spec.bar_ms)
    window_bars = max(
        2,
        int(math.ceil(
            spec.projected_steps * spec.projected_candle_ms / interval_ms)),
    )
    returns = np.diff(np.log(closes))
    if len(returns) < window_bars * 2:
        return None
    windows = np.lib.stride_tricks.sliding_window_view(returns, window_bars)
    realized = np.std(windows, axis=1, ddof=1) * math.sqrt(
        (365 * DAY_MS) / interval_ms)
    realized = realized[np.isfinite(realized)]
    if len(realized) < 16:
        return None
    moderate, high, very_high = np.quantile(realized, (0.25, 0.50, 0.75))
    return {
        "moderate": float(moderate),
        "high": float(high),
        "very_high": float(very_high),
        "samples": int(len(realized)),
    }


def _plain_volatility_tier(annualized_vol: float | None, sigma: float | None = None,
                           horizon: str | None = None,
                           thresholds: dict | None = None) -> str:
    if annualized_vol is not None and thresholds:
        moderate = _finite(thresholds.get("moderate"))
        high = _finite(thresholds.get("high"))
        very_high = _finite(thresholds.get("very_high"))
        if moderate is not None and high is not None and very_high is not None:
            if annualized_vol >= very_high:
                return "Very High"
            if annualized_vol >= high:
                return "High"
            if annualized_vol >= moderate:
                return "Moderate"
            return "Low"
    quiet_hour = horizon in ("1h", "4h")
    very_high = 0.90 if quiet_hour else 0.80
    high = 0.65 if quiet_hour else 0.55
    moderate = 0.40 if quiet_hour else 0.30
    if annualized_vol is not None:
        if annualized_vol >= very_high:
            return "Very High"
        if annualized_vol >= high:
            return "High"
        if annualized_vol >= moderate:
            return "Moderate"
        return "Low"
    if sigma is not None:
        return "Very High" if sigma >= 0.02 else "High" if sigma >= 0.012 else "Moderate" if sigma >= 0.006 else "Low"
    return "Moderate"


def _blended_annual_vol(sim: dict, horizon: str) -> float | None:
    rv, iv = sim.get("rv_ann"), sim.get("iv_ann")
    if rv is None:
        return float(iv) if iv is not None else None
    if iv is None:
        return float(rv)
    weight = float(sim.get("iv_weight", HORIZONS[horizon].iv_weight))
    return math.sqrt((1.0 - weight) * float(rv) ** 2 + weight * float(iv) ** 2)


def _velocity_metrics(df: pd.DataFrame, spec: HorizonSpec, rv_ann: float | None,
                      iv_ann: float | None) -> dict:
    """Compare instantaneous and exponentially decayed impulse with expected step volatility."""
    closes = df["close"].astype(float).to_numpy()
    valid = closes[np.isfinite(closes) & (closes > 0)]
    returns = np.diff(np.log(valid))
    recent = returns[-3:]
    momentum = float(np.sum(recent)) if len(recent) else 0.0
    weight = spec.iv_weight
    if rv_ann is None:
        blended = float(iv_ann) if iv_ann is not None else None
    elif iv_ann is None:
        blended = float(rv_ann)
    else:
        blended = math.sqrt((1.0 - weight) * float(rv_ann) ** 2 + weight * float(iv_ann) ** 2)
    year_ms = 365 * DAY_MS
    expected_step_sigma = (blended * math.sqrt(spec.projected_candle_ms / year_ms)
                           if blended is not None else 0.0)
    expansion = 1.0
    if rv_ann is not None and iv_ann is not None and blended and blended > 0:
        expansion = math.sqrt(max(float(rv_ann), float(iv_ann)) / blended)
    impulse_returns = returns[-12:]
    decay = math.exp(-1.0 / 6.0)
    impulse = sum(float(value) * decay ** (len(impulse_returns) - index - 1)
                  for index, value in enumerate(impulse_returns))
    instantaneous = abs(float(recent[-1])) if len(recent) else 0.0
    impulse_velocity = max(instantaneous, abs(impulse))
    live_step_velocity = (impulse_velocity * math.sqrt(
        spec.projected_candle_ms / spec.bar_ms) * expansion)
    ratio = live_step_velocity / expected_step_sigma if expected_step_sigma > 0 else 0.0
    active_sigma_band = (
        f"{1.0 + 2.0 * max(0.0, math.tanh(math.log(max(ratio, 1e-6)))):.2f}σ")
    return {
        "velocity_ratio": round(float(ratio), 4),
        "velocity_side": "UP" if momentum >= 0 else "DOWN",
        "live_step_velocity": round(float(live_step_velocity), 8),
        "expected_step_sigma": round(float(expected_step_sigma), 8),
        "active_sigma_band": active_sigma_band,
        "velocity_volatility_adjustment": round(float(expansion), 4),
    }


def _context_direction(payload: dict) -> str:
    active_view = payload.get("active_scenario_view") or {}
    if str(payload.get("plan_status") or "").upper().startswith("SCENARIO B"):
        scenario_b = payload.get("scenario_b_plan") or {}
        return str(active_view.get("direction") or scenario_b.get("direction")
                   or payload.get("directional_regime") or "neutral").lower()
    return str(payload.get("directional_regime") or "neutral").lower()


def _higher_bias_direction(context: dict[str, dict] | None,
                            horizon: str | None = None) -> str | None:
    nearest_first = {
        "1h": ("4h", "1d", "1w", "1M"),
        "4h": ("1d", "1w", "1M"),
        "1d": ("1w", "1M"),
        "1w": ("1M",),
        "1M": (),
    }.get(horizon, ("1M", "1w", "1d"))
    for horizon in nearest_first:
        payload = (context or {}).get(horizon) or {}
        if payload.get("available"):
            direction = _context_direction(payload)
            if direction in ("bullish", "bearish"):
                return direction
    return None


def _nearest_locked_parent(horizon: str,
                           context: dict[str, dict] | None) -> tuple[str, dict, str] | None:
    nearest_first = {
        "1h": ("4h", "1d", "1w", "1M"),
        "4h": ("1d", "1w", "1M"),
        "1d": ("1w", "1M"),
        "1w": ("1M",),
        "1M": (),
    }.get(horizon, ())
    for name in nearest_first:
        parent = (context or {}).get(name) or {}
        if not parent.get("available"):
            continue
        direction = _context_direction(parent)
        if direction in ("bullish", "bearish"):
            return name, parent, direction
    return None





def _continuous_alignment_score(velocity_side: str, iv_skew: float | None,
                               context: dict[str, dict] | None,
                               sigma_log_ratio: float = 0.0,
                               horizon: str | None = None) -> float:
    """Measure directional agreement between velocity, options skew, and weekly/monthly drift."""
    velocity_sign = 1.0 if str(velocity_side).upper() == "UP" else -1.0
    weighted_bias = 0.0
    available_weight = 0.0
    weights = (
        (("4h", 0.5), ("1d", 0.25), ("1w", 0.15), ("1M", 0.10))
        if horizon == "1h" else
        (("1d", 0.5), ("1w", 0.3), ("1M", 0.2))
        if horizon == "4h" else (("1w", 0.6), ("1M", 0.4))
    )
    for name, weight in weights:
        payload = (context or {}).get(name) or {}
        if payload.get("available"):
            drift = float(payload.get("net_drift") or 0.0)
            pressure = math.tanh(2.0 * drift)
            if horizon == "4h" and name == "1d":
                parent_velocity = float(payload.get("velocity_ratio") or 0.0)
                parent_side = 1.0 if str(payload.get("velocity_side") or "").upper() == "UP" else -1.0
                pressure = 0.5 * pressure + 0.5 * parent_side * math.tanh(
                    math.log(max(parent_velocity, 1e-6)))
            weighted_bias += weight * pressure
            available_weight += weight
    htf_pressure = weighted_bias / max(available_weight, 1e-6)
    skew_pressure = math.tanh(
        (-float(iv_skew) / 10.0 if iv_skew is not None else 0.0)
        + 0.25 * float(sigma_log_ratio))
    component_weight = 0.5 * (iv_skew is not None) + 0.5 * (available_weight > 0.0)
    directional_pressure = (
        0.5 * skew_pressure + 0.5 * htf_pressure
    ) / max(component_weight, 1e-6)
    return _clip(velocity_sign * directional_pressure)


def _velocity_tail_scaling(velocity_ratio: float, realized_sigma: float,
                           garch_sigma: float, align_score: float,
                           elasticity: float) -> tuple[float, float, float]:
    log_velocity = math.log(max(float(velocity_ratio), 1e-6))
    log_sigma_ratio = math.log(max(
        float(realized_sigma) / max(float(garch_sigma), 1e-6), 1e-6))
    velocity_activation = max(0.0, math.tanh(log_velocity))
    signal = (
        max(0.0, math.tanh(log_velocity + 0.5 * log_sigma_ratio))
        * velocity_activation * max(0.0, float(align_score))
    )
    multiplier = 1.0 + _clip(float(elasticity), 0.25, 1.25) * signal
    return multiplier, _clip(signal, 0.0, 1.0), log_sigma_ratio


def _squeeze_tag(gamma: dict, net_score: float, sigma_ratio: float) -> str:
    if gamma.get("available") and gamma.get("regime") == "positive" and abs(net_score) < 0.35:
        return "High Squeeze"
    if gamma.get("available") and gamma.get("regime") == "negative":
        return "Trend Expansion"
    if sigma_ratio < 0.8:
        return "Low Squeeze"
    if abs(net_score) < 0.20:
        return "Choppy Range"
    return "Trend Expansion"


def _factor_scores(df: pd.DataFrame, m, spec: HorizonSpec, iv_skew: float | None,
                   volume: Any, weight_multipliers: dict[str, float] | None = None,
                   gamma: dict | None = None
                   ) -> dict[str, dict]:
    closes = df["close"].astype(float).to_numpy()
    price = float(closes[-1])
    returns = np.diff(np.log(closes[np.isfinite(closes) & (closes > 0)]))
    bars = max(5, spec.steps // 4)
    momentum_return = math.log(price / float(closes[-bars - 1])) if len(closes) > bars else 0.0
    sigma = float(np.std(returns[-max(50, bars):], ddof=1)) if len(returns) >= 2 else 0.0
    momentum = _clip(math.tanh(momentum_return / (2.0 * sigma)) if sigma > 0 else momentum_return / 0.01)

    if getattr(volume, "available", False):
        poc = float(volume.poc)
        lo, hi = float(volume.value_area_low), float(volume.value_area_high)
        value_score = _clip((price - poc) / max((hi - lo) / 2.0, price * 1e-6))
    else:
        value_score = 0.0

    flow_df = _flow_frame(m, spec)
    flow_score = 0.0
    oi_score = 0.0
    funding_score = 0.0
    if flow_df is not None:
        if "delta" in flow_df and len(flow_df):
            delta = flow_df["delta"].astype(float).tail(8)
            gross = float(delta.abs().sum())
            flow_score = _clip(float(delta.sum()) / gross * 2.0) if gross > 0 else 0.0
        if {"timestamp", "oi_btc"}.issubset(flow_df.columns):
            oi = flow_df["oi_btc"].astype(float).dropna()
            n = max(2, min(8, len(oi) - 1))
            if len(oi) >= n + 1 and float(oi.iloc[-1 - n]) > 0:
                oi_change = float(oi.iloc[-1] / oi.iloc[-1 - n] - 1.0)
                oi_score = _clip(math.copysign(1.0, momentum_return) * math.tanh(oi_change * 100 / 3.0))
        if "funding_rate" in flow_df:
            rates = flow_df["funding_rate"].astype(float).dropna()
            if len(rates):
                recent = rates.tail(48)
                rate = float(recent.iloc[-1])
                spread = float(recent.std(ddof=1)) if len(recent) > 1 else 0.0
                z_score = ((rate - float(recent.mean())) / spread
                           if spread > 1e-12 else 0.0)
                funding_score = _clip(-math.tanh(z_score / 2.0))

    skew_score = _clip(-float(iv_skew) / 10.0) if iv_skew is not None else 0.0
    gamma_score = 0.0
    zero_gamma = (gamma or {}).get("zero_gamma_level")
    if zero_gamma is not None and float(zero_gamma) > 0:
        gamma_side = math.tanh(math.log(price / float(zero_gamma)) / 0.02)
        gamma_score = _clip(gamma_side * (
            1.0 if (gamma or {}).get("regime") == "negative" else 0.5))
    liquidation_score = 0.0
    if flow_df is not None and {"long_liq_usd", "short_liq_usd"}.issubset(flow_df.columns):
        long_liq = float(flow_df["long_liq_usd"].astype(float).tail(24).sum())
        short_liq = float(flow_df["short_liq_usd"].astype(float).tail(24).sum())
        total_liq = long_liq + short_liq
        if total_liq > 0:
            liquidation_score = _clip((short_liq - long_liq) / total_liq)
    structure_score = 0.0
    lookback = min(20, max(5, len(closes) // 4))
    if len(closes) > lookback and np.all(closes[-lookback - 1:] > 0):
        structure_return = math.log(price / float(closes[-lookback - 1]))
        structure_sigma = (float(np.std(returns[-lookback:], ddof=1))
                           if len(returns) >= 2 else 0.0)
        structure_scale = max(2.0 * structure_sigma, 0.002)
        structure_score = _clip(math.tanh(structure_return / structure_scale))
    raw = {
        "Momentum": (momentum, "multi-bar log-return momentum"),
        "Value Area": (value_score, "position relative to POC and value area"),
        "Taker Delta": (flow_score, "8-bar taker buy/sell imbalance"),
        "Open Interest": (oi_score, "OI change aligned or opposed to price move"),
        "Funding": (funding_score, "funding stretched against the crowd"),
        "IV Skew": (skew_score, "positive put skew reads downside fear"),
        "Dealer Gamma": (gamma_score, "spot position relative to zero gamma"),
        "Liquidation Pressure": (liquidation_score, "short versus long liquidation imbalance"),
        "Price Structure": (structure_score, "multi-session close-to-close structure"),
    }
    adjusted = {
        name: FACTOR_WEIGHTS[name] * float((weight_multipliers or {}).get(name, 1.0))
        for name in raw
    }
    total_weight = sum(adjusted.values()) or 1.0
    return {
        name: {
            "score": round(score, 3),
            "weight": round(adjusted[name] / total_weight, 4),
            "weight_multiplier": round(float((weight_multipliers or {}).get(name, 1.0)), 4),
            "contribution": round(score * adjusted[name] / total_weight, 3),
            "note": note,
        }
        for name, (score, note) in raw.items()
    }


def _perp_derivatives_metrics(m, spec: HorizonSpec) -> dict:
    flow = _flow_frame(m, spec)
    if flow is None:
        return {
            "perp_cvd_8": None,
            "perp_taker_delta_8": None,
            "perp_open_interest_delta_8_pct": None,
            "perp_funding_rate_z_score": None,
        }
    delta = (flow["delta"].astype(float).dropna().tail(8)
             if "delta" in flow else pd.Series(dtype=float))
    cvd = float(delta.sum()) if not delta.empty else None
    oi_delta_pct = None
    if "oi_btc" in flow:
        oi = flow["oi_btc"].astype(float).dropna().tail(9)
        if len(oi) > 1 and float(oi.iloc[0]) > 0:
            oi_delta_pct = (float(oi.iloc[-1]) / float(oi.iloc[0]) - 1.0) * 100.0
    funding_z = None
    if "funding_rate" in flow:
        rates = flow["funding_rate"].astype(float).dropna().tail(48)
        if len(rates) > 1:
            spread = float(rates.std(ddof=1))
            if spread > 1e-12:
                funding_z = (float(rates.iloc[-1]) - float(rates.mean())) / spread
    return {
        "perp_cvd_8": cvd,
        "perp_taker_delta_8": cvd,
        "perp_open_interest_delta_8_pct": oi_delta_pct,
        "perp_funding_rate_z_score": funding_z,
    }


def _regime(iv_ann: float | None, rv_ann: float | None, skew: float | None) -> str:
    if iv_ann is not None and rv_ann is not None:
        spread = iv_ann - rv_ann
        if spread >= 0.10:
            return "IV CRUSH / OVERPRICED"
        if rv_ann >= 0.50:
            return "VOL EXPANSION"
        if rv_ann <= 0.25:
            return "COMPRESSED"
    if iv_ann is not None and skew is not None and iv_ann <= 0.25:
        return "COMPRESSED"
    return "NORMAL"


def enrich_daily_plan(daily_plan: dict | None, sim: dict | None = None) -> dict:
    plan = json_safe_copy(daily_plan or {})
    if sim is not None:
        plan["quantitative"] = json_safe_copy(sim)
    return plan


def volatility_schedule(horizon: str, m, sim: dict, now_ms: int) -> dict:
    """Plain-English volatility schedule; no raw volatility indices or formulas."""
    spec = HORIZONS[horizon]
    df = _frame(m, horizon)
    tier = sim.get("volatility_tier") or _plain_volatility_tier(
        _blended_annual_vol(sim, horizon), horizon=horizon,
        thresholds=sim.get("volatility_tier_thresholds"))
    schedule: list[dict] = []
    if horizon in ("1w", "1M"):
        names = ([f"Week {i + 1}" for i in range(len(sim.get("step_sigmas") or []))]
                 if horizon == "1M" else
                 ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"])
        historical: dict[int, list[float]] = {}
        frames = getattr(getattr(m, "spot", None), "frames", None) or {}
        source = frames.get("1d")
        if source is not None and len(source) >= 2:
            closes = source["close"].astype(float).to_numpy()
            ts = source["timestamp"].astype("int64").to_numpy()
            r = np.diff(np.log(closes))
            count = min(60, len(r))
            for value, stamp in zip(r[-count:], ts[1:][-count:]):
                key = (datetime.fromtimestamp(int(stamp) / 1000, timezone.utc).weekday()
                       if horizon == "1w" else
                       max(0, min(4, (datetime.fromtimestamp(
                           int(stamp) / 1000, timezone.utc).day - 1) // 7)))
                historical.setdefault(key, []).append(abs(float(value)))
        all_vals = [x for values in historical.values() for x in values]
        overall = float(np.mean(all_vals)) if all_vals else 1.0
        step_sigmas = sim.get("step_sigmas") or []
        step_times = sim.get("step_timestamps") or []
        for index, name in enumerate(names):
            sigma = float(step_sigmas[index]) if index < len(step_sigmas) else 0.0
            scaled = sigma * math.sqrt((365 * DAY_MS) / spec.projected_candle_ms)
            historic_key = index if horizon == "1M" else index
            vals = historical.get(historic_key) or []
            if vals:
                scaled *= float(np.mean(vals)) / max(overall, 1e-9)
            blended_ann = _blended_annual_vol(sim, horizon)
            if sigma <= 0 and blended_ann is not None:
                scaled = blended_ann
            label = _plain_volatility_tier(
                scaled, horizon=horizon,
                thresholds=sim.get("volatility_tier_thresholds"))
            if horizon == "1w":
                week_open = int(sim.get("window_open_ms") or window_bounds("1w", now_ms)[0])
                start = week_open + index * DAY_MS
                end = start + DAY_MS
            else:
                start = int(step_times[index]) if index < len(step_times) else now_ms + index * spec.projected_candle_ms
                end = start + spec.projected_candle_ms
            events = _macro_events_in_window(m, start, end)
            reason = "historical volatility and current forecast"
            if events:
                label = _raise_volatility_tier(label)
                reason = "high-impact macro event in this window"
            schedule.append({"day": name, "label": label, "reason": reason,
                             "text": f"{name} — {label} ({reason})"})
        return {"kind": "week", "schedule": schedule,
                "plain": [f"{x['day']} — {x['label']}" for x in schedule],
                "prime_window": None, "pivot_window": None}

    hi = sim.get("projected_high") or {}
    lo = sim.get("projected_low") or {}
    turns = [int(value) for value in (hi.get("t_ms"), lo.get("t_ms")) if value is not None]
    pivot_t = int(np.median(turns)) if turns else int(now_ms)
    pivot_hour = pivot_t - pivot_t % HOUR_MS
    source = df
    prime_start = ((now_ms + HOUR_MS - 1) // HOUR_MS) * HOUR_MS
    window_hours = 1 if horizon == "1h" else 4 if horizon == "4h" else 24
    prime_candidates = [prime_start + i * HOUR_MS for i in range(window_hours)]
    prime_t = prime_candidates[0] if prime_candidates else now_ms
    hour_rms: dict[tuple[int, int], list[float]] = {}
    if source is not None and len(source) >= 48:
        closes = source["close"].astype(float).to_numpy()
        ts = source["timestamp"].astype("int64").to_numpy()
        r = np.diff(np.log(closes))
        keep = ts[1:]
        lookback = max(1, 60 * DAY_MS // spec.bar_ms)
        count = min(lookback, len(r))
        for value, stamp in zip(r[-count:], keep[-count:]):
            dt = datetime.fromtimestamp(int(stamp) / 1000, timezone.utc)
            hour_rms.setdefault((dt.weekday(), dt.hour), []).append(float(value) ** 2)
    if prime_candidates and hour_rms:
        def historical_rms(stamp: int) -> float:
            dt = datetime.fromtimestamp(stamp / 1000, timezone.utc)
            values = hour_rms.get((dt.weekday(), dt.hour))
            if values is None:
                values = [value for (weekday, hour), group in hour_rms.items()
                          if hour == dt.hour for value in group]
            return float(np.mean(values)) if values else 0.0

        prime_t = max(
            prime_candidates,
            key=historical_rms)

    schedule_end = now_ms + window_hours * HOUR_MS
    prime_events = _macro_events_in_window(m, now_ms, schedule_end)
    if prime_events:
        prime_t = int(prime_events[0].get("time_ms") or prime_t)

    def utc_pkt(ms: int) -> dict:
        pkt = datetime.fromtimestamp(ms / 1000 + 5 * 60 * 60, timezone.utc)
        return {
            "pkt": pkt.strftime("%H:%M"),
            "text": f"{pkt.strftime('%H:%M')} PKT",
            "ms": int(ms),
        }
    return {
        "kind": "prime",
        "schedule": [],
        "plain": [],
        "prime_window": utc_pkt(prime_t),
        "pivot_window": utc_pkt(pivot_hour),
        "volatility": tier,
    }


def _raise_volatility_tier(tier: str) -> str:
    tiers = ("Low", "Moderate", "High", "Very High")
    try:
        return tiers[min(tiers.index(tier) + 1, len(tiers) - 1)]
    except ValueError:
        return "Moderate"


def _pkt_time(ms: int, include_date: bool = False) -> str:
    pkt = datetime.fromtimestamp(ms / 1000 + 5 * 60 * 60, timezone.utc)
    if include_date:
        return f"{pkt:%a %d · %H:%M} PKT"
    return f"{pkt:%H:%M} PKT"


def _market_structure(origin: float, close: float, range68: list[float] | tuple[float, float]) -> str:
    sigma_width = max(0.0, float(range68[1]) - float(range68[0]))
    drift = close - origin
    if abs(drift) <= sigma_width / 2:
        return "CHOPPY / RANGE-BOUND"
    return "TRENDING (BULLISH)" if drift > 0 else "TRENDING (BEARISH)"


def _path_sequence(projected_high: dict, projected_low: dict, close: float,
                   horizon: str = "4h", velocity_side: str | None = None) -> dict:
    high = {"name": "projected_high", **projected_high}
    low = {"name": "projected_low", **projected_low}
    include_date = horizon in ("1w", "1M")
    if high.get("t_ms") is not None:
        high["time_pkt"] = _pkt_time(int(high["t_ms"]), include_date)
    if low.get("t_ms") is not None:
        low["time_pkt"] = _pkt_time(int(low["t_ms"]), include_date)
    return {
        "swing_high": high,
        "swing_low": low,
        "final_close": round(float(close), 2),
        "locked_destination": round(float(close), 2),
    }


def _scenario_b_reversal_zone(
        target_price: float, direction: str, invalidation_a: dict,
        range_width: float) -> dict:
    half_width = max(range_width * 0.08, abs(target_price) * 0.0005)
    low, high = target_price - half_width, target_price + half_width
    direction = str(direction).upper()
    if direction == "BULLISH" and invalidation_a.get("above") is not None:
        level = float(invalidation_a["above"])
        low = max(low, level)
        high = max(high, low + 2.0 * half_width)
        directive = f"Reclaim zone at/above Invalidation A ${level:,.0f}."
    elif direction == "BEARISH" and invalidation_a.get("below") is not None:
        level = float(invalidation_a["below"])
        high = min(high, level)
        low = min(low, high - 2.0 * half_width)
        directive = f"Reject zone at/below Invalidation A ${level:,.0f}."
    else:
        directive = f"{direction.title()} reversal zone."
    return {
        "low": round(low, 2),
        "high": round(high, 2),
        "directive": directive,
    }


def _precommit_scenarios(sim: dict) -> None:
    high = sim.get("projected_high") or {}
    low = sim.get("projected_low") or {}
    close = (sim.get("projected_close") or {}).get("price")
    if high.get("price") is None or low.get("price") is None or close is None:
        return
    regime = str(sim.get("directional_regime") or "neutral").lower()
    side = str(sim.get("primary_target_side") or sim.get("velocity_side") or "").upper()
    direction = ("BULLISH" if side == "UP" else "BEARISH" if side == "DOWN" else
                 "BULLISH" if regime == "bullish" else
                 "BEARISH" if regime == "bearish" else "RANGE")
    invalidation_a = dict(sim.get("invalidation") or {})
    if direction == "BULLISH":
        b_direction, b_target, b_invalidation = "BEARISH", dict(low), {
            "above": round(float(sim.get("origin") or close), 2)}
        if invalidation_a.get("below") is not None:
            b_target["price"] = round(min(
                float(low["price"]),
                float(invalidation_a["below"]) - 0.25 * (
                    float(high["price"]) - float(low["price"]))), 2)
    else:
        b_direction, b_target, b_invalidation = "BULLISH", dict(high), {
            "below": round(float(sim.get("origin") or close), 2)}
        if invalidation_a.get("above") is not None:
            b_target["price"] = round(max(
                float(high["price"]),
                float(invalidation_a["above"]) + 0.25 * (
                    float(high["price"]) - float(low["price"]))), 2)
    origin = float(sim.get("origin") or close)
    b_close = round(float(b_target["price"]), 2)
    scenario_a = {
        "direction": direction,
        "conviction_status": str(sim.get("conviction_status") or "directional_agreement"),
        "sigma_band": str(sim.get("active_sigma_band") or "1σ"),
        "primary_target_price": round(float(close), 2),
        "exact_target_price": float(sim.get("exact_target_price") or close),
        "exact_target_time_pkt": str(sim.get("exact_target_time_pkt") or "—"),
        "expected_close": round(float(close), 2),
        "invalidation": invalidation_a,
        "invalidation_a": invalidation_a,
        "path_crosses_invalidation": bool(sim.get("path_crosses_invalidation")),
        "path_closes_beyond_invalidation": bool(
            sim.get("path_closes_beyond_invalidation")),
        "path_invalidation_warning": sim.get("path_invalidation_warning"),
        "projected_high": json_safe_copy(high),
        "projected_low": json_safe_copy(low),
        "projected_close": json_safe_copy(sim.get("projected_close") or {}),
        "projected_candles": json_safe_copy(sim.get("projected_candles") or []),
        "step_breakdown": json_safe_copy(sim.get("step_breakdown") or []),
        "band68_high": json_safe_copy(sim.get("band68_high") or []),
        "band68_low": json_safe_copy(sim.get("band68_low") or []),
        "band95_high": json_safe_copy(sim.get("band95_high") or []),
        "band95_low": json_safe_copy(sim.get("band95_low") or []),
        "band997_high": json_safe_copy(sim.get("band997_high") or []),
        "band997_low": json_safe_copy(sim.get("band997_low") or []),
    }
    scenario_b = {
        "direction": b_direction,
        "trigger": {"condition": "invalidation_a breached",
                    "levels": invalidation_a},
        "target": dict(b_target),
        "primary_target_price": round(float(b_target["price"]), 2),
        "expected_close": b_close,
        "invalidation_b": b_invalidation,
        "trade_zone": _scenario_b_reversal_zone(
            float(b_target["price"]), b_direction, invalidation_a,
            float(high["price"]) - float(low["price"])),
    }
    sim["scenario_a"] = scenario_a
    sim["scenario_b_plan"] = scenario_b
    sim["scenario_b_target"] = dict(b_target)
    sim["scenario_b_close"] = b_close
    sim["invalidation_a"] = invalidation_a
    sim["invalidation_b"] = b_invalidation
    baseline = sim.setdefault("initial_audit_baseline", {})
    baseline.setdefault("projected_high", json_safe_copy(high))
    baseline.setdefault("projected_low", json_safe_copy(low))
    baseline.setdefault("projected_close", json_safe_copy(sim.get("projected_close") or {}))
    baseline.setdefault("projected_candles", json_safe_copy(sim.get("projected_candles") or []))
    baseline.setdefault("step_breakdown", json_safe_copy(sim.get("step_breakdown") or []))


def _trade_zones(projected_high: dict, projected_low: dict, invalidation: dict,
                 range_width: float) -> dict:
    half_width = max(float(range_width) * 0.08, float(projected_high["price"]) * 0.0005)
    short_low = round(float(projected_high["price"]) - half_width, 2)
    short_high = round(float(projected_high["price"]) + half_width, 2)
    long_low = round(float(projected_low["price"]) - half_width, 2)
    long_high = round(float(projected_low["price"]) + half_width, 2)
    long_invalidation = invalidation.get("below")
    if long_invalidation is not None:
        zone_width = max(long_high - long_low, 2.0 * half_width)
        long_low = max(long_low, float(long_invalidation))
        long_high = max(long_high, long_low + zone_width)
    short_invalidation = invalidation.get("above")
    if short_invalidation is not None:
        zone_width = max(short_high - short_low, 2.0 * half_width)
        short_high = min(short_high, float(short_invalidation))
        short_low = min(short_low, short_high - zone_width)
    return {
        "short_zone": {
            "low": round(short_low, 2), "high": round(short_high, 2),
            "directive": (
                f"Look for Short rejection at or below Invalidation A "
                f"${float(short_invalidation):,.0f}."
                if short_invalidation is not None else
                f"Look for Short rejection if price sweeps into ${short_low:,.0f}–${short_high:,.0f} and stalls."
            ),
        },
        "long_zone": {
            "low": round(long_low, 2), "high": round(long_high, 2),
            "invalidation": (
                round(float(long_invalidation), 2)
                if long_invalidation is not None else None),
            "directive": (
                f"Look for Long reversal in ${long_low:,.0f}–${long_high:,.0f}; "
                f"zone is at or above Invalidation A ${float(long_invalidation):,.0f}."
                if long_invalidation is not None else
                f"Look for Long reversal if price sweeps into ${long_low:,.0f}–${long_high:,.0f}."
            ),
        },
    }


def _sync_reversal_zones(sim: dict) -> None:
    high = sim.get("projected_high") or {}
    low = sim.get("projected_low") or {}
    if high.get("price") is None or low.get("price") is None:
        return
    close = float((sim.get("projected_close") or {}).get(
        "price", (float(high["price"]) + float(low["price"])) / 2.0))
    range_width = max(
        0.0, float(high["price"]) - float(low["price"]),
        abs(float(high["price"]) - close), abs(float(low["price"]) - close))
    zones = _trade_zones(high, low, sim.get("invalidation") or {}, range_width)
    sim["reversal_zones"] = json_safe_copy(zones)
    sim["trade_zones"] = zones


def _weekly_velocity_blocks(sim: dict, now_ms: int) -> list[dict]:
    candles = sim.get("projected_candles") or []
    if len(candles) != 7:
        return []
    variances = [max(float(candle.get("step_sigma") or 0.0) ** 2, 1e-12)
                 for candle in candles]
    total_variance = sum(variances)
    weights = [variance / total_variance for variance in variances]
    origin = float(sim.get("origin") or 0.0)
    prior_close = origin
    weekly_close = float((sim.get("projected_close") or {}).get("price") or origin)
    monthly_structure = float(sim.get("monthly_structure_drift") or 0.0)
    structure_signal = math.tanh(2.0 * (
        0.6 * float(sim.get("net_drift") or 0.0) + 0.4 * monthly_structure))
    expansion = max(float(sim.get("velocity_expansion_factor") or 1.0), 0.0)
    displacement = (weekly_close - origin) + (
        origin * math.sqrt(total_variance) * (expansion - 1.0) * structure_signal)
    half_width = max(origin * math.sqrt(total_variance), 0.01)
    midpoint = (origin + weekly_close) / 2.0
    velocity_budget_level = midpoint + half_width * math.tanh(
        (origin + displacement - midpoint) / half_width)
    blocks = []
    week_open, _ = window_bounds("1w", now_ms)
    day_open, _ = window_bounds("1d", now_ms)
    active_index = max(0, min(6, (day_open - week_open) // DAY_MS))
    day_names = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
    for index, (day_name, candle, weight, variance) in enumerate(
            zip(day_names, candles, weights, variances)):
        target = float(candle["close"])
        sigma = origin * math.sqrt(variance)
        blocks.append({
            "day": day_name,
            "day_index": index,
            "window_open_ms": week_open + index * DAY_MS,
            "window_close_ms": week_open + (index + 1) * DAY_MS,
            "variance_weight": weight,
            "exact_level": candle["close"],
            "block_range": [round(max(0.0, min(prior_close, target) - sigma), 2),
                            round(max(prior_close, target) + sigma, 2)],
            "status": ("COMPLETE" if index < active_index else
                       "ACTIVE" if index == active_index else "UPCOMING"),
        })
        prior_close = target
    sim["weekly_variance_budget"] = total_variance
    sim["weekly_displacement_budget"] = velocity_budget_level - origin
    sim["weekly_structure_signal"] = structure_signal
    sim["exact_level"] = round(weekly_close, 2)
    sim["exact_target_time_ms"] = week_open + WEEK_MS
    pkt_close = datetime.fromtimestamp(
        (week_open + WEEK_MS) / 1000 + 5 * 60 * 60, timezone.utc)
    sim["exact_target_time_pkt"] = f"{pkt_close:%Y-%m-%d %H:%M} PKT"
    sim["weekly_invalidation"] = json_safe_copy(sim.get("invalidation") or {})
    sim["daily_velocity_blocks"] = blocks
    return blocks


def _structural_zones(m, horizon: str, spot: float, range_width: float) -> dict:
    timeframe = "1d" if horizon == "1d" else horizon
    frames = getattr(getattr(m, "spot", None), "frames", None) or {}
    frame = frames.get(timeframe)
    if frame is None or frame.empty or not {"high", "low"}.issubset(frame.columns):
        return {}
    window = frame.tail(30 if timeframe == "1d" else 12)
    highs = window["high"].astype(float).to_numpy()
    lows = window["low"].astype(float).to_numpy()
    supports = lows[np.isfinite(lows) & (lows < spot)]
    resistances = highs[np.isfinite(highs) & (highs > spot)]
    half_width = max(float(range_width) * 0.04, spot * 0.001)
    zones = {"timeframe": timeframe}
    if len(supports):
        level = float(supports.max())
        support_high = min(level + half_width, spot * 0.999)
        zones["support"] = {
            "low": round(min(max(0.0, level - half_width), support_high), 2),
            "high": round(support_high, 2),
        }
    if len(resistances):
        level = float(resistances.min())
        resistance_low = max(level - half_width, spot * 1.001)
        zones["resistance"] = {
            "low": round(resistance_low, 2),
            "high": round(max(level + half_width, resistance_low), 2),
        }
    return zones


def _candle_formation(open_price: float, high: float, low: float, close: float) -> str:
    body = abs(close - open_price)
    total = max(high - low, 0.01)
    upper_wick = high - max(open_price, close)
    lower_wick = min(open_price, close) - low
    if close >= open_price and lower_wick > max(body * 1.5, total * 0.25):
        return "Hammer Reversal"
    if close < open_price and upper_wick > max(body * 1.5, total * 0.25):
        return "Shooting Star"
    if body / total >= 0.75:
        return ("Bullish" if close > open_price else "Bearish") + " Marubozu / Expansion"
    return ("Bullish Expansion" if close > open_price else
            "Bearish Rejection / Sweep")


def _three_line_directive(sim: dict) -> list[str]:
    horizon = str(sim.get("horizon") or "4h")
    side = str(sim.get("primary_target_side") or sim.get("velocity_side") or
               ("UP" if str(sim.get("directional_regime") or "").lower() == "bullish" else "DOWN"))
    bullish = side == "UP"
    regime = str(sim.get("directional_regime") or "neutral").lower()
    direction = regime.upper() if regime in ("bullish", "bearish") else "RANGE"
    band = str(sim.get("active_sigma_band") or "1σ")
    include_date = horizon in ("1w", "1M")

    def directive_time(timestamp_ms: int | None) -> str:
        if timestamp_ms is None:
            return "—"
        if not include_date:
            return _pkt_time(int(timestamp_ms))
        pkt = datetime.fromtimestamp(int(timestamp_ms) / 1000 + 5 * 60 * 60, timezone.utc)
        return f"{pkt:%Y-%m-%d %H:%M} PKT"

    exact_price = sim.get("exact_target_price")
    exact_time = str(sim.get("exact_target_time_pkt") or "—")
    invalidation = sim.get("invalidation") or {}
    invalidation_price = invalidation.get("below" if bullish else "above")
    if invalidation_price is None:
        invalidation_price = sim.get("sigma1_dn" if bullish else "sigma1_up", sim.get("origin"))
    velocity = float(sim.get("velocity_ratio") or 0.0)
    velocity_label = (
        f"Continuous tail expansion Eᵥ={float(sim.get('velocity_expansion_factor') or 1.0):.2f}x")
    money = lambda value: f"${float(value):,.0f}" if value is not None else "—"
    close = (sim.get("projected_close") or {}).get("price")
    if close is None:
        close = sim.get("origin")
    refresh_ms = sim.get("window_close_ms")
    refresh = directive_time(int(refresh_ms)) if refresh_ms else "— PKT"
    invalidation_side = "below" if bullish else "above"
    primary_line = (
        f"1. Primary Call: {direction}; one locked exact destination "
        f"{money(exact_price)} at {exact_time}; expected close {money(close)} "
        f"(terminal band ±{band}).")
    return [
        primary_line,
        f"2. Velocity & Sigma Escalation: Velocity is integrated in this destination: "
        f"{velocity:.2f}x normal — "
        f"{velocity_label}; no secondary continuation target.",
        f"3. Hard Invalidation & Refresh Anchor: thesis fails {invalidation_side} "
        f"{money(invalidation_price)}; anchor refreshes at {refresh}.",
    ]


def three_line_directive(sim: dict) -> list[str]:
    """Return the committed velocity-led primary call and its escalation levels."""
    return _three_line_directive(sim)


def _locked_higher_tf_bridge(sim: dict, direction: str, target_price: float | None,
                             higher_tf_context: dict[str, dict] | None) -> dict | None:
    horizon = str(sim.get("horizon") or "")
    bias_order = {
        "1h": ("4h", "1d", "1w", "1M"),
        "4h": ("1d", "1w", "1M"),
        "1d": ("1w", "1M"),
    }.get(horizon, ())
    move_direction = str(direction).lower()
    current_price = float(
        sim.get("current_price") or sim.get("live_origin") or sim.get("origin") or 0.0)
    bullish_move = move_direction == "bullish"
    opposing_parents = []
    aligned_parent = None
    for name in bias_order:
        parent = (higher_tf_context or {}).get(name) or {}
        if not parent.get("available"):
            continue
        parent_direction = _context_direction(parent)
        if parent_direction not in ("bullish", "bearish"):
            continue
        if parent_direction == move_direction:
            aligned_parent = aligned_parent or (name, parent, parent_direction)
            continue
        opposing_parents.append((name, parent, parent_direction))

    def cap_candidates(name: str, parent: dict) -> list[dict]:
        candidates: list[dict] = []
        structural = ((higher_tf_context or {}).get(name) or {}).get("structural_zones") or {}
        zone_key = "resistance" if bullish_move else "support"
        zone = structural.get(zone_key) or {}
        zone_edge = zone.get("low" if bullish_move else "high")
        zone_high = float(zone.get("high") or zone_edge or 0.0)
        zone_low = float(zone.get("low") or zone_edge or 0.0)
        if zone_edge is not None and (
                float(zone_edge) > current_price if bullish_move
                else float(zone_edge) < current_price):
            candidates.append({
                "price": float(zone_edge),
                "low": zone_low,
                "high": zone_high,
                "source": f"{name.upper()} {zone_key}",
                "horizon": name,
            })
        elif zone_edge is not None and zone_low <= current_price <= zone_high:
            edge = zone_high if bullish_move else zone_low
            candidates.append({
                "price": edge, "low": zone_low, "high": zone_high,
                "source": f"{name.upper()} {zone_key}", "horizon": name,
            })
        wall_key = "dealer_call_wall" if bullish_move else "dealer_put_wall"
        gamma = parent.get("gamma") or {}
        wall = parent.get(wall_key)
        if wall is None:
            wall = gamma.get("call_wall" if bullish_move else "put_wall")
        if wall is not None and (
                float(wall) > current_price if bullish_move else float(wall) < current_price):
            candidates.append({
                "price": float(wall), "low": float(wall), "high": float(wall),
                "source": f"{name.upper()} dealer wall", "horizon": name,
            })
        return candidates

    for name, parent, parent_direction in opposing_parents:
        candidates = cap_candidates(name, parent)
        if not candidates:
            continue
        cap = min(candidates, key=lambda item: item["price"]) if bullish_move else max(
            candidates, key=lambda item: item["price"])
        bridge = {
            "classification": "COUNTER-TREND MOVE INSIDE LOCKED HTF",
            "parent_horizon": name,
            "parent_direction": parent_direction.upper(),
            "cap_zone": cap,
            "clamped_target_price": target_price,
        }
        if target_price is not None:
            bridge["clamped_target_price"] = (
                min(float(target_price), cap["price"]) if bullish_move
                else max(float(target_price), cap["price"]))
        return bridge

    if aligned_parent:
        name, _, parent_direction = aligned_parent
        return {
            "classification": "ALIGNED WITH HTF",
            "parent_horizon": name,
            "parent_direction": parent_direction.upper(),
            "cap_zone": None,
            "clamped_target_price": target_price,
        }
    if not opposing_parents:
        return None
    name, _, parent_direction = opposing_parents[0]
    return {
        "classification": "COUNTER-TREND MOVE INSIDE LOCKED HTF",
        "parent_horizon": name,
        "parent_direction": parent_direction.upper(),
        "cap_zone": None,
        "clamped_target_price": target_price,
        "cap_unavailable_reason": (
            "No locked parent resistance/support zone or dealer wall lies ahead of current price."),
    }


def _scenario_b_projection(sim: dict, direction: str, target: dict,
                           expected_close: float | None) -> tuple[list[dict], list[dict]]:
    """Build the display-only reversal path; the Scenario A forecast remains the audit baseline."""
    candles = sim.get("projected_candles") or []
    if not candles:
        return [], []
    target_price = target.get("price")
    if target_price is None:
        return [], []
    bullish = str(direction).lower() == "bullish"
    start = float(sim.get("current_price") or sim.get("live_origin")
                  or sim.get("origin") or candles[0].get("open") or target_price)
    target_price = float(target_price)
    final_close = float(expected_close if expected_close is not None else target_price)
    count = len(candles)
    reversal_candles = []
    previous_close = start
    for index, original in enumerate(candles):
        fraction = (index + 1) / count
        close = start + (final_close - start) * fraction
        amplitude = max(abs(target_price - start) * 0.012, abs(start) * 0.00015)
        open_price = previous_close
        high = max(open_price, close) + amplitude
        low = min(open_price, close) - amplitude
        if index == count - 1:
            if bullish and target_price >= max(open_price, close):
                high = target_price
            elif not bullish and target_price <= min(open_price, close):
                low = target_price
        candle = json_safe_copy(original)
        candle.update({
            "open": round(open_price, 2),
            "high": round(high, 2),
            "low": round(low, 2),
            "close": round(close, 2),
            "bullish": bullish,
            "formation": "Bullish Reversal / Expansion" if bullish
            else "Bearish Reversal / Expansion",
            "projected_close_label": "Scenario B expected close",
        })
        reversal_candles.append(candle)
        previous_close = close
    rows = _step_breakdown(
        str(sim.get("horizon") or "4h"), reversal_candles,
        sim.get("volatility_schedule") or {})
    if rows:
        rows[-1]["candle_type"] = (
            "Bullish Reversal / Expansion" if bullish
            else "Bearish Reversal / Expansion")
    return reversal_candles, rows


def _horizon_decision_card(sim: dict, active_view: dict) -> dict:
    horizon = str(sim.get("horizon") or "")
    direction = str(active_view.get("direction") or "RANGE").upper()
    status = str(active_view.get("status") or "SCENARIO A ACTIVE")
    target_view = active_view.get("target") or {}
    target = target_view.get("price")
    target_time_ms = target_view.get("t_ms") or sim.get("exact_target_time_ms")
    target_time_pkt = target_view.get("time_pkt")
    if not target_time_pkt and target_time_ms:
        target_time_pkt = _pkt_time(
            int(target_time_ms), horizon in ("1w", "1M"))
    if not target_time_pkt:
        target_time_pkt = sim.get("exact_target_time_pkt")
    invalidation = active_view.get("invalidation") or {}
    side, danger = next(iter(invalidation.items()), (None, None))
    safe_side = "above" if side == "below" else "below" if side == "above" else None
    labels = {"1h": "1H", "4h": "4H", "1d": "1D", "1w": "1W", "1M": "1M"}
    return {
        "horizon": horizon,
        "title": f"{labels.get(horizon, horizon.upper())} Decision",
        "overall_bias": "Range-Bound" if direction == "RANGE" else direction.title(),
        "active_scenario": (
            "Stopped" if _ab_state(status) == "STOPPED" else
            "Scenario B" if status.upper().startswith("SCENARIO B") else
            "Scenario A"),
        "window_open_ms": sim.get("window_open_ms"),
        "window_close_ms": sim.get("window_close_ms"),
        "target_price": target,
        "target_time_ms": target_time_ms,
        "target_time_pkt": target_time_pkt,
        "safe_direction": safe_side,
        "safe_price": danger,
        "danger_direction": side,
        "danger_price": danger,
        "invalidation": json_safe_copy(invalidation),
        "trade_zone": json_safe_copy(active_view.get("trade_zone") or {}),
        "higher_tf_bridge": json_safe_copy(active_view.get("higher_tf_bridge") or {}),
        "structural_zones": json_safe_copy(sim.get("structural_zones") or {}),
        "confluences": json_safe_copy(sim.get("confluences") or []),
    }


def _scenario_a_trade_zone(sim: dict, direction: str) -> dict:
    zones = sim.get("trade_zones") or {}
    zone_key = "long_zone" if direction.upper() == "BULLISH" else \
        "short_zone" if direction.upper() == "BEARISH" else None
    return json_safe_copy(zones.get(zone_key) or {}) if zone_key else json_safe_copy(zones)


def active_scenario_view(sim: dict, status: str,
                         higher_tf_context: dict[str, dict] | None = None) -> dict:
    """Return display-only active levels without changing either locked scenario."""
    state = str(status or "").upper()
    if any(token in state for token in (
            "DOUBLE FAILURE", "DOUBLE INVALIDATION", "CONTRACT VIOLATION",
            "STAND ASIDE")):
        return {
            "status": state,
            "direction": "FLAT",
            "origin": sim.get("origin"),
            "target": {},
            "invalidation": {},
            "trade_zone": {},
            "path": {},
            "expected_close": None,
            "projected_candles": [],
            "step_breakdown": [],
            "projected_high": {},
            "projected_low": {},
            "projected_close": {},
            "chart_target_overlay": {},
            "trajectory": [],
            "timestamps": [],
            "higher_tf_bridge": {},
        }
    if not state.startswith("SCENARIO B"):
        scenario_a = sim.get("scenario_a") or {}
        direction = str(scenario_a.get("direction")
                        or sim.get("directional_regime") or "RANGE").upper()
        scenario_a_close = scenario_a.get("projected_close") or {}
        stored_close = sim.get("projected_close") or {}
        target_price = scenario_a.get("primary_target_price")
        if target_price is None:
            target_price = scenario_a.get("exact_target_price")
        if target_price is None:
            target_price = scenario_a_close.get("price")
        if target_price is None:
            target_price = sim.get("exact_target_price")
        if target_price is None:
            target_price = scenario_a_close.get("price")
        if target_price is None:
            target_price = stored_close.get("price")
        target_time = (scenario_a.get("exact_target_time_ms")
                       or sim.get("exact_target_time_ms")
                       or scenario_a_close.get("t_ms")
                       or stored_close.get("t_ms"))
        candles = json_safe_copy(
            scenario_a.get("projected_candles") or sim.get("projected_candles") or [])
        high = scenario_a.get("projected_high") or sim.get("projected_high") or {}
        low = scenario_a.get("projected_low") or sim.get("projected_low") or {}
        close = scenario_a.get("projected_close") or sim.get("projected_close") or {}
        return {
            "status": state or "SCENARIO A ACTIVE",
            "direction": direction,
            "origin": sim.get("origin"),
            "target": {"price": target_price,
                       "t_ms": target_time},
            "invalidation": json_safe_copy(
                scenario_a.get("invalidation") or sim.get("invalidation_a")
                or sim.get("invalidation") or {}),
            "trade_zone": _scenario_a_trade_zone(sim, direction),
            "path": json_safe_copy(sim.get("path_sequence") or {}),
            "expected_close": target_price,
            "projected_candles": candles,
            "step_breakdown": json_safe_copy(
                scenario_a.get("step_breakdown") or sim.get("step_breakdown") or []),
            "projected_high": json_safe_copy(high),
            "projected_low": json_safe_copy(low),
            "projected_close": json_safe_copy(close or scenario_a_close or stored_close),
            "chart_target_overlay": {"price": target_price},
            "trajectory": [float(candle["close"]) for candle in candles]
            if candles else json_safe_copy(sim.get("trajectory") or []),
            "timestamps": [
                int(candle.get("end_ms") or candle.get("timestamp_ms") or 0)
                for candle in candles
            ] if candles else json_safe_copy(sim.get("timestamps") or []),
            "band68_high": json_safe_copy(
                scenario_a.get("band68_high") or sim.get("band68_high") or []),
            "band68_low": json_safe_copy(
                scenario_a.get("band68_low") or sim.get("band68_low") or []),
            "band95_high": json_safe_copy(
                scenario_a.get("band95_high") or sim.get("band95_high") or []),
            "band95_low": json_safe_copy(
                scenario_a.get("band95_low") or sim.get("band95_low") or []),
            "band997_high": json_safe_copy(
                scenario_a.get("band997_high") or sim.get("band997_high") or []),
            "band997_low": json_safe_copy(
                scenario_a.get("band997_low") or sim.get("band997_low") or []),
            "higher_tf_bridge": {},
        }

    scenario_b = sim.get("scenario_b_plan") or {}
    raw_target = scenario_b.get("target") or {}
    target = (json_safe_copy(raw_target) if isinstance(raw_target, dict)
              else {"price": raw_target})
    invalidation = json_safe_copy(
        scenario_b.get("invalidation_b") or sim.get("invalidation_b") or {})
    direction = str(scenario_b.get("direction") or "RANGE").upper()
    target_price = target.get("price")
    zones = scenario_b.get("trade_zone") or scenario_b.get("reversal_zone")
    if target_price is not None:
        target_price = float(target_price)
        ranges = sim.get("range_95") or sim.get("range_68") or []
        width = abs(float(ranges[-1]) - float(ranges[0])) if len(ranges) >= 2 else 0.0
        invalidation_a = sim.get("invalidation_a") or sim.get("invalidation") or {}
        zones = _scenario_b_reversal_zone(
            target_price, direction, invalidation_a, width)
    zones = json_safe_copy(zones or {})
    expected_close = target_price
    origin = sim.get("origin")
    candles, steps = _scenario_b_projection(
        sim, direction, target, float(expected_close) if expected_close is not None else None)
    if candles:
        high_candle = max(candles, key=lambda candle: float(candle["high"]))
        low_candle = min(candles, key=lambda candle: float(candle["low"]))
        projected_high = {
            "price": round(float(high_candle["high"]), 2),
            "t_ms": int(high_candle.get("end_ms") or high_candle.get("timestamp_ms") or 0),
        }
        projected_low = {
            "price": round(float(low_candle["low"]), 2),
            "t_ms": int(low_candle.get("end_ms") or low_candle.get("timestamp_ms") or 0),
        }
        close_ms = int(candles[-1].get("end_ms") or candles[-1].get("timestamp_ms") or 0)
        projected_close = {"price": round(float(expected_close), 2), "t_ms": close_ms}
    else:
        b_close = float(expected_close if expected_close is not None else target_price or origin or 0.0)
        b_points = [float(value) for value in (origin, target_price, b_close)
                    if value is not None]
        projected_high = {"price": max(b_points)} if b_points else {}
        projected_low = {"price": min(b_points)} if b_points else {}
        projected_close = {"price": b_close, "t_ms": target.get("t_ms")}
    projection_origin = (
        float(candles[0]["open"]) if candles else
        float(sim.get("current_price") or sim.get("live_origin") or origin or 0.0))
    return {
        "status": state,
        "direction": direction,
        "origin": origin,
        "projection_origin": projection_origin,
        "target": target,
        "invalidation": invalidation,
        "trade_zone": zones,
        "path": {
            "origin": origin,
            "trade_zone": zones,
            "target": target,
            "expected_close": expected_close,
        },
        "expected_close": expected_close,
        "higher_tf_bridge": {},
        "projected_candles": candles,
        "step_breakdown": steps,
        "projected_high": projected_high,
        "projected_low": projected_low,
        "projected_close": projected_close,
        "chart_target_overlay": json_safe_copy(target),
        "trajectory": [float(candle["close"]) for candle in candles],
        "timestamps": [
            int(candle.get("end_ms") or candle.get("timestamp_ms") or 0)
            for candle in candles
        ],
    }


def apply_active_scenario(sim: dict, status: str,
                          higher_tf_context: dict[str, dict] | None = None,
                          *, preserve_persisted: bool = False) -> dict:
    """Attach the selected display view while preserving locked plan levels."""
    sim["plan_status"] = status
    persisted_view = sim.get("active_scenario_view")
    persisted_card = sim.get("decision_card")
    if preserve_persisted and isinstance(persisted_view, dict) and isinstance(persisted_card, dict):
        if str(persisted_view.get("status") or "").upper() == str(status or "").upper():
            if not persisted_view.get("trade_zone"):
                direction = str(
                    persisted_view.get("direction")
                    or (sim.get("scenario_a") or {}).get("direction")
                    or sim.get("directional_regime") or "RANGE"
                )
                zone = _scenario_a_trade_zone(sim, direction)
                if zone:
                    persisted_view["trade_zone"] = zone
                    persisted_card["trade_zone"] = json_safe_copy(zone)
            return sim
    if preserve_persisted:
        sim.pop("current_price", None)
        sim.pop("live_origin", None)
    state_upper = str(status or "").upper()
    stopped = any(token in state_upper for token in (
        "DOUBLE FAILURE", "DOUBLE INVALIDATION", "CONTRACT VIOLATION",
        "STAND ASIDE"))
    if state_upper.startswith("SCENARIO B"):
        scenario_a = sim.setdefault("scenario_a", {})
        baseline = sim.setdefault("initial_audit_baseline", {})
        for key in ("projected_high", "projected_low", "projected_close",
                    "projected_candles", "step_breakdown", "band68_high", "band68_low",
                    "band95_high", "band95_low", "band997_high", "band997_low"):
            fallback = {} if key in ("projected_high", "projected_low", "projected_close") else []
            scenario_a.setdefault(key, json_safe_copy(sim.get(key) or fallback))
            baseline.setdefault(key, json_safe_copy(sim.get(key) or fallback))
    view = active_scenario_view(sim, status, higher_tf_context)
    sim["active_scenario_view"] = view
    sim["decision_card"] = _horizon_decision_card(sim, view)
    if str(status or "").upper().startswith("SCENARIO B"):
        target = view.get("target") or {}
        zone = view.get("trade_zone") or {}
        invalidation = view.get("invalidation") or {}
        side, invalidation_price = next(iter(invalidation.items()), ("—", None))
        target_price = target.get("price")
        origin = view.get("origin")
        close = view.get("expected_close")
        bridge = view.get("higher_tf_bridge") or {}
        cap = bridge.get("cap_zone") or {}
        bridge_text = ""
        if bridge.get("classification"):
            bridge_text = f" · {bridge['classification']}"
            if cap.get("price") is not None:
                bridge_text += (
                    f" · nearest locked {cap.get('horizon', '').upper()} "
                    f"{cap.get('source')} cap/exhaustion zone "
                    f"${float(cap.get('low')):,.0f}–${float(cap.get('high')):,.0f}")
            elif bridge.get("cap_unavailable_reason"):
                bridge_text += " · no locked parent cap is available"
        zone_text = (
            f"${float(zone['low']):,.0f}–${float(zone['high']):,.0f}"
            if zone.get("low") is not None and zone.get("high") is not None else "—")
        b_label = (
            "SCENARIO B TARGET HIT"
            if str(status or "").upper() == "SCENARIO B TARGET HIT"
            else "SCENARIO B ACTIVE"
        )
        sim["three_line_directive"] = [
            (f"1. {b_label} · {view['direction']} reversal; locked destination "
             f"${float(target_price):,.0f}."
             if target_price is not None else
             f"1. {b_label} · reversal destination unavailable."),
            (f"2. Reversal path: ${float(origin):,.0f} → {zone_text} → "
             f"${float(target_price):,.0f} → ${float(close):,.0f} expected close."
             if origin is not None and target_price is not None and close is not None else
             f"2. Reversal zone: {zone_text}."),
            (f"3. Scenario B invalidation: {side} ${float(invalidation_price):,.0f}; "
             f"anchor remains locked until its scheduled close{bridge_text}."
             if invalidation_price is not None else
             "3. Scenario B invalidation unavailable; anchor remains locked until its scheduled close."),
        ]
    elif stopped:
        sim["three_line_directive"] = [
            "1. STOPPED · flat; neither locked scenario is active.",
            "2. No Scenario A or B destination remains active.",
            "3. Wait for the next scheduled anchor.",
        ]
    else:
        sim["three_line_directive"] = _three_line_directive(sim)
    return sim


def _anchor_projected_candle_times(horizon: str, candles: list[dict],
                                  now_ms: int) -> list[int]:
    start, end = window_bounds(horizon, now_ms)
    interval = HORIZONS[horizon].projected_candle_ms
    return [min(start + (index if horizon == "1d" else index + 1) * interval, end)
            for index in range(len(candles))]


def _sync_targets_from_candles(sim: dict) -> None:
    candles = sim.get("projected_candles") or []
    if not candles:
        return
    horizon = str(sim.get("horizon") or "4h")
    high_candle = max(candles, key=lambda candle: float(candle.get("high") or 0.0))
    low_candle = min(candles, key=lambda candle: float(candle.get("low") or 0.0))
    high_ms = int(high_candle.get("high_time_ms") or high_candle.get("end_ms")
                  or high_candle.get("timestamp_ms") or 0)
    low_ms = int(low_candle.get("low_time_ms") or low_candle.get("end_ms")
                 or low_candle.get("timestamp_ms") or 0)
    sim["projected_high"] = {"price": round(float(high_candle["high"]), 2), "t_ms": high_ms}
    sim["projected_low"] = {"price": round(float(low_candle["low"]), 2), "t_ms": low_ms}
    sim["step_breakdown"] = _step_breakdown(
        horizon, candles, sim.get("volatility_schedule") or {})


def _enforce_projected_wicks(candles: list[dict]) -> None:
    for candle in candles:
        min_wick = max(
            0.35 * float(candle.get("step_sigma") or 0.0) * abs(float(candle.get("close") or 0.0)),
            0.01,
        )
        candle["high"] = round(max(
            float(candle["high"]),
            max(float(candle["open"]), float(candle["close"])) + min_wick,
        ), 2)
        candle["low"] = round(min(
            float(candle["low"]),
            min(float(candle["open"]), float(candle["close"])) - min_wick,
        ), 2)


def _set_path_invalidation_status(sim: dict) -> None:
    candles = sim.get("projected_candles") or []
    invalidation = sim.get("invalidation") or {}
    crossed = False
    closed_beyond = False
    for side, raw_level in invalidation.items():
        level = _finite(raw_level)
        if side not in ("above", "below") or level is None:
            continue
        extreme_key = "high" if side == "above" else "low"
        for candle in candles:
            extreme = _finite(candle.get(extreme_key))
            close = _finite(candle.get("close"))
            if extreme is not None:
                crossed |= extreme >= level if side == "above" else extreme <= level
            if close is not None:
                closed_beyond |= close >= level if side == "above" else close <= level
    sim["path_crosses_invalidation"] = bool(crossed)
    sim["path_closes_beyond_invalidation"] = bool(closed_beyond)
    sim["path_invalidation_warning"] = (
        "Projected Scenario A candles close beyond invalidation A; "
        "closed-market-candle confirmation still governs."
        if closed_beyond else
        "Projected Scenario A wicks cross invalidation A; "
        "closed-market-candle confirmation still governs."
        if crossed else None
    )


def _ab_state(status: str | None) -> str | None:
    value = str(status or "").upper()
    if value == "ON-TRACK":
        return "A_ACTIVE"
    if value == "TARGET HIT":
        return "A_HIT"
    if value.startswith("SCENARIO A TARGET HIT"):
        return "A_HIT"
    if value.startswith("SCENARIO A") or value.startswith("RECALIBRATED · SCENARIO A"):
        return "A_ACTIVE"
    if value.startswith("SCENARIO B TARGET HIT"):
        return "B_HIT"
    if value.startswith("SCENARIO B"):
        return "B_ACTIVE"
    if any(token in value for token in (
            "DOUBLE FAILURE", "DOUBLE INVALIDATION", "CONTRACT VIOLATION",
            "INVALIDATED", "STAND ASIDE", "CLOSED", "GRADED", "SUPERSEDED")):
        return "STOPPED"
    return None


def validate_ab_contract(
        payload: dict, *, previous_state: str | None = None,
        next_state: str | None = None,
        allow_admin_recovery: bool = False,
        row_version: int | None = None,
        strict_legacy: bool = False) -> list[str]:
    """Return explicit violations of the single locked A→B→STOPPED contract."""
    violations = []
    contract_version = int(payload.get("ab_contract_version") or 0)

    def add(message: str) -> None:
        if message not in violations:
            violations.append(message)

    if contract_version < 1:
        if strict_legacy:
            add("legacy_unverified")

    if contract_version >= 1:
        origin = _finite(payload.get("origin"))
        window_open = _finite(payload.get("window_open_ms"))
        window_close = _finite(payload.get("window_close_ms"))
        created = _finite(payload.get("created_ms"))
        version = max(
            int(payload.get("version") or 0), int(row_version or 0))
        admin_recovery = bool(
            allow_admin_recovery and payload.get("manual_admin_recovery") is True)
        baseline = payload.get("initial_audit_baseline") or {}
        baseline_origin = _finite(baseline.get("origin"))
        baseline_open = _finite(baseline.get("window_open_ms"))
        if origin is None or window_open is None or window_close is None:
            add("origin and active window bounds are required")
        elif not (window_open <= (created if created is not None else window_open)
                  < window_close):
            add("created_ms is outside the active window anchor")
        if baseline_origin is not None and origin is not None \
                and not math.isclose(origin, baseline_origin, abs_tol=0.01):
            add("origin differs from the v0 window-open anchor")
        if baseline_open is not None and window_open is not None \
                and not math.isclose(window_open, baseline_open, abs_tol=0.0):
            add("initial baseline uses a different window-open anchor")
        if version > 0 and not admin_recovery:
            add("version > 0 requires explicit manual admin recovery")

        projected_close = _finite(
            (payload.get("projected_close") or {}).get("price"))
        primary_target = _finite(payload.get("primary_target_price"))
        exact_target = _finite(payload.get("exact_target_price"))
        if projected_close is None or primary_target is None \
                or not math.isclose(primary_target, projected_close, abs_tol=0.01):
            add("Scenario A primary_target_price must equal projected_close")
        if projected_close is None or exact_target is None \
                or not math.isclose(exact_target, projected_close, abs_tol=0.01):
            add("Scenario A exact_target_price must equal projected_close")
        scenario_a = payload.get("scenario_a") or {}
        scenario_a_target = _finite(scenario_a.get("primary_target_price"))
        scenario_a_exact = _finite(scenario_a.get("exact_target_price"))
        scenario_a_close = _finite(
            (scenario_a.get("projected_close") or {}).get("price"))
        if scenario_a_target is None or scenario_a_close is None \
                or not math.isclose(scenario_a_target, scenario_a_close, abs_tol=0.01):
            add("Scenario A target must equal its projected_close")
        if scenario_a_target is None or scenario_a_exact is None \
                or not math.isclose(scenario_a_target, scenario_a_exact, abs_tol=0.01):
            add("Scenario A exact target must equal its primary target")
        scenario_b = payload.get("scenario_b_plan") or {}
        b_target = _finite((scenario_b.get("target") or {}).get("price"))
        b_primary = _finite(scenario_b.get("primary_target_price"))
        b_close = _finite(scenario_b.get("expected_close"))
        if b_target is None or b_primary is None \
                or not math.isclose(b_primary, b_target, abs_tol=0.01):
            add("Scenario B primary target must equal its locked target")
        if b_target is None or b_close is None \
                or not math.isclose(b_close, b_target, abs_tol=0.01):
            add("Scenario B expected_close must equal its locked target")
        root_b_target = _finite((payload.get("scenario_b_target") or {}).get("price"))
        root_b_close = _finite(payload.get("scenario_b_close"))
        if root_b_target is not None and b_target is not None \
                and not math.isclose(root_b_target, b_target, abs_tol=0.01):
            add("top-level Scenario B target must equal its locked target")
        if root_b_close is not None and b_target is not None \
                and not math.isclose(root_b_close, b_target, abs_tol=0.01):
            add("top-level Scenario B close must equal its locked target")

        invalidation_a = (
            scenario_a.get("invalidation_a")
            or payload.get("invalidation_a")
            or payload.get("invalidation") or {})
        zones = payload.get("trade_zones") or {}
        direction = str(
            scenario_a.get("direction") or payload.get("directional_regime") or ""
        ).upper()
        if direction == "BULLISH" and invalidation_a.get("below") is not None:
            long_zone = zones.get("long_zone") or {}
            if _finite(long_zone.get("low")) is None \
                    or float(long_zone["low"]) < float(invalidation_a["below"]):
                add("bullish Long Zone must sit at/above Invalidation A")
        if direction == "BEARISH" and invalidation_a.get("above") is not None:
            short_zone = zones.get("short_zone") or {}
            if _finite(short_zone.get("high")) is None \
                    or float(short_zone["high"]) > float(invalidation_a["above"]):
                add("bearish Short Zone must sit at/below Invalidation A")
        b_zone = scenario_b.get("trade_zone") or {}
        b_direction = str(scenario_b.get("direction") or "").upper()
        if b_direction == "BULLISH" and invalidation_a.get("above") is not None:
            if _finite(b_zone.get("low")) is None \
                    or float(b_zone["low"]) < float(invalidation_a["above"]):
                add("bullish Scenario B zone must sit at/above Invalidation A")
        if b_direction == "BEARISH" and invalidation_a.get("below") is not None:
            if _finite(b_zone.get("high")) is None \
                    or float(b_zone["high"]) > float(invalidation_a["below"]):
                add("bearish Scenario B zone must sit at/below Invalidation A")
        candles = scenario_a.get("projected_candles") or payload.get("projected_candles") or []
        for index, candle in enumerate(candles):
            close = _finite(candle.get("close"))
            if close is None:
                continue
            if (invalidation_a.get("below") is not None
                    and close <= float(invalidation_a["below"])):
                add(f"Scenario A step {index + 1} closes at/below Invalidation A")
            if (invalidation_a.get("above") is not None
                    and close >= float(invalidation_a["above"])):
                add(f"Scenario A step {index + 1} closes at/above Invalidation A")

    if previous_state is not None and next_state is not None:
        previous = _ab_state(previous_state)
        following = _ab_state(next_state)
        allowed = {
            "A_ACTIVE": {"A_ACTIVE", "A_HIT", "B_ACTIVE", "STOPPED"},
            "A_HIT": {"A_HIT", "STOPPED"},
            "B_ACTIVE": {"B_ACTIVE", "B_HIT", "STOPPED"},
            "B_HIT": {"B_HIT", "STOPPED"},
            "STOPPED": {"STOPPED"},
        }
        if previous is None or following not in allowed.get(previous, set()):
            add(f"illegal state transition {previous_state!r} → {next_state!r}")
        if following == "B_ACTIVE":
            basis = str(payload.get("invalidation_a_breach_basis") or "").lower()
            if (not payload.get("invalidation_a_breached")
                    or payload.get("invalidation_a_close_ms") is None
                    or not ("close" in basis or "closes" in basis)):
                add("Scenario B requires a confirmed close-based Invalidation A breach")
        if previous == "B_ACTIVE" and following == "STOPPED" \
                and "DOUBLE FAILURE" in str(next_state or "").upper():
            basis = str(payload.get("invalidation_b_breach_basis") or "").lower()
            if (not payload.get("invalidation_b_breached")
                    or payload.get("invalidation_b_close_ms") is None
                    or not ("close" in basis or "closes" in basis)):
                add("DOUBLE FAILURE requires a confirmed close-based Invalidation B breach")
    return violations


def _sync_horizon_outputs(sim: dict) -> None:
    candles = sim.get("projected_candles") or []
    if not candles:
        return
    high_candle = max(candles, key=lambda candle: float(candle["high"]))
    low_candle = min(candles, key=lambda candle: float(candle["low"]))
    close_candle = candles[-1]
    close = round(float(close_candle["close"]), 2)
    high_ms = int(high_candle.get("high_time_ms") or high_candle.get("end_ms")
                  or high_candle.get("timestamp_ms") or 0)
    low_ms = int(low_candle.get("low_time_ms") or low_candle.get("end_ms")
                 or low_candle.get("timestamp_ms") or 0)
    sim["projected_high"] = {"price": round(float(high_candle["high"]), 2), "t_ms": high_ms}
    sim["projected_low"] = {"price": round(float(low_candle["low"]), 2), "t_ms": low_ms}
    close_ms = int(close_candle.get("end_ms") or close_candle.get("timestamp_ms") or 0)
    sim["projected_close"] = {"price": close, "t_ms": close_ms}
    sim["exact_target_price"] = close
    if str(sim.get("horizon") or "") == "1w":
        sim["exact_level"] = close
    sim["expected_close"] = close
    sim["exact_target_time_ms"] = close_ms
    sim["exact_target_time_pkt"] = _pkt_time(
        close_ms, str(sim.get("horizon") or "") == "1w")
    origin = float(sim.get("origin") or close)
    sigmas = [float(value) for value in (sim.get("sigma_per_bar") or [])]
    horizon_sigma_dollars = abs(origin) * math.sqrt(sum(value * value for value in sigmas))
    net_drift = float(sim.get("net_drift") or 0.0)
    regime = _direction_from_drift(net_drift)
    if str(sim.get("horizon") or "") == "1M":
        master_regime = str(sim.get("directional_regime") or "").lower()
        if master_regime in ("bullish", "bearish"):
            net_drift = (1.0 if master_regime == "bullish" else -1.0) * max(
                abs(net_drift), DIRECTION_DEADBAND + 0.001)
            sim["net_drift"] = round(net_drift, 3)
            regime = master_regime
    attribution = sim.get("factor_attribution")
    mc_median_close = _finite(sim.get("mc_median_close"))
    conviction_status = "directional_agreement"
    if mc_median_close is not None:
        raw_score = _finite(
            (attribution or {}).get("raw_net_score")
            if isinstance(attribution, dict) else None)
        if raw_score is None:
            raw_score = net_drift
        regime, conviction_status = _direction_with_mc_agreement(
            raw_score, origin, mc_median_close)
        sim["conviction_status"] = conviction_status
    sim["directional_regime"] = regime
    if isinstance(attribution, dict):
        attribution["net_score"] = round(net_drift, 3)
        attribution["regime"] = regime
    if regime == "bearish":
        sim["primary_target_side"] = "DOWN"
        sim["invalidation"] = {"above": round(origin + 1.5 * horizon_sigma_dollars, 2)}
    elif regime == "bullish":
        sim["primary_target_side"] = "UP"
        sim["invalidation"] = {"below": round(origin - 1.5 * horizon_sigma_dollars, 2)}
    else:
        sim["primary_target_side"] = "NEUTRAL"
        sim["invalidation"] = {"above": round(origin + max(abs(origin) * 0.005, 0.01), 2)}
    _set_path_invalidation_status(sim)
    _sync_primary_target(sim)
    sim["step_breakdown"] = _step_breakdown(
        str(sim.get("horizon") or "4h"), candles, sim.get("volatility_schedule") or {})


def _rescale_candles_to_envelope(candles: list[dict], parent: dict) -> bool:
    if not candles:
        return False
    bounds = {
        key: _finite(parent.get(key))
        for key in ("open", "high", "low", "close")
    }
    if any(value is None for value in bounds.values()):
        return False
    parent_open = float(bounds["open"])
    parent_high = float(bounds["high"])
    parent_low = float(bounds["low"])
    parent_close = float(bounds["close"])
    if parent_high < max(parent_open, parent_close) or \
            parent_low > min(parent_open, parent_close):
        return False

    original = json_safe_copy(candles)
    source_values = [
        {key: _finite(candle.get(key)) for key in ("open", "high", "low", "close")}
        for candle in original
    ]
    if any(value is None for candle in source_values for value in candle.values()):
        return False
    source_open = float(source_values[0]["open"])
    source_close = float(source_values[-1]["close"])
    source_high = max(float(candle["high"]) for candle in source_values)
    source_low = min(float(candle["low"]) for candle in source_values)
    source_span = source_high - source_low
    scale = (parent_high - parent_low) / source_span if source_span > 0 else 0.0
    source_change = source_close - source_open
    high_index = max(range(len(source_values)), key=lambda index: source_values[index]["high"])
    low_index = min(range(len(source_values)), key=lambda index: source_values[index]["low"])
    previous_close = parent_open
    for index, (candle, old) in enumerate(zip(candles, source_values)):
        old_close = float(old["close"])
        progress = (
            (old_close - source_open) / source_change
            if abs(source_change) > 1e-9
            else (index + 1) / len(original)
        )
        close = _clip(
            parent_open + progress * (parent_close - parent_open),
            parent_low, parent_high)
        if index == len(original) - 1:
            close = parent_close
        open_price = parent_open if index == 0 else previous_close
        mapped_high = parent_low + (float(old["high"]) - source_low) * scale
        mapped_low = parent_low + (float(old["low"]) - source_low) * scale
        high = min(parent_high, max(open_price, close, mapped_high))
        low = max(parent_low, min(open_price, close, mapped_low))
        if index == high_index:
            high = parent_high
        if index == low_index:
            low = parent_low
        candle.update({
            "open": round(open_price, 2),
            "high": round(high, 2),
            "low": round(low, 2),
            "close": round(close, 2),
            "bullish": close >= open_price,
            "formation": "Bullish" if close >= open_price else "Bearish",
        })
        previous_close = close
    return True


def _sync_aligned_projection(sim: dict) -> None:
    candles = sim.get("projected_candles") or []
    if not candles:
        return
    _sync_targets_from_candles(sim)
    close_candle = candles[-1]
    close = round(float(close_candle["close"]), 2)
    close_ms = int(close_candle.get("end_ms") or close_candle.get("timestamp_ms") or 0)
    sim["projected_close"] = {"price": close, "t_ms": close_ms}
    sim["expected_close"] = close
    sim["exact_target_price"] = close
    sim["exact_target_time_ms"] = close_ms
    sim["exact_target_time_pkt"] = _pkt_time(
        close_ms, str(sim.get("horizon") or "") == "1w")
    sim["trajectory"] = [round(float(candle["close"]), 2) for candle in candles]
    sim["timestamps"] = [
        int(candle.get("end_ms") or candle.get("timestamp_ms") or 0)
        for candle in candles
    ]
    sim["path_sequence"] = _path_sequence(
        sim.get("projected_high") or {}, sim.get("projected_low") or {},
        close, str(sim.get("horizon") or "4h"),
        sim.get("primary_target_side") or sim.get("velocity_side"))
    _sync_primary_target(sim)
    _sync_secondary_target(sim)
    scenario_a = sim.get("scenario_a")
    if isinstance(scenario_a, dict):
        for key in (
            "projected_candles", "projected_high", "projected_low",
            "projected_close", "step_breakdown", "trajectory", "timestamps",
        ):
            scenario_a[key] = json_safe_copy(sim.get(key))
        scenario_a["expected_close"] = close
        scenario_a["exact_target_price"] = close
        scenario_a["primary_target_price"] = close
        scenario_a["exact_target_time_ms"] = close_ms
        scenario_a["exact_target_time_pkt"] = sim["exact_target_time_pkt"]
        scenario_a["primary_target"] = json_safe_copy(sim.get("primary_target") or {})
        scenario_a.pop("secondary_target", None)
        scenario_a.pop("first_target", None)
        scenario_a.pop("second_target", None)
    sim["three_line_directive"] = _three_line_directive(sim)


def _align_live_horizon_bundle(bundle: dict[str, dict], now_ms: int) -> None:
    return


def align_live_horizon_bundle(bundle: dict[str, dict], now_ms: int) -> dict[str, dict]:
    """Return a display copy without reconciling one horizon to another."""
    aligned = json_safe_copy(bundle)
    for horizon, sim in aligned.items():
        if not sim.get("available"):
            continue
        apply_active_scenario(
            sim, str(sim.get("plan_status") or sim.get("status") or "SCENARIO A ACTIVE"),
            {})
    return aligned


def _sync_session_windows(sim: dict) -> None:
    if str(sim.get("horizon") or "") != "1d":
        return
    candles = sim.get("projected_candles") or []
    day_open = int(sim.get("window_open_ms") or 0)
    if not candles or not day_open:
        sim["session_windows"] = []
        return
    now_ms = int(sim.get("live_projection_now_ms") or sim.get("created_ms") or day_open)
    specs = (
        ("05:00–09:00 PKT", 0, 4 * HOUR_MS),
        ("09:00–18:00 PKT", 4 * HOUR_MS, 13 * HOUR_MS),
        ("18:00–21:00 PKT", 13 * HOUR_MS, 16 * HOUR_MS),
        ("21:00–01:00 PKT", 16 * HOUR_MS, 20 * HOUR_MS),
    )
    invalidation = json_safe_copy(sim.get("invalidation") or {})
    windows = []
    for label, start_offset, end_offset in specs:
        start_ms = day_open + start_offset
        end_ms = day_open + end_offset
        overlapping = [
            candle for candle in candles
            if int(candle.get("timestamp_ms") or 0) < end_ms
            and int(candle.get("end_ms") or 0) > start_ms
        ]
        if not overlapping:
            continue
        high_candle = max(overlapping, key=lambda candle: float(candle.get("high") or 0.0))
        low_candle = min(overlapping, key=lambda candle: float(candle.get("low") or 0.0))
        high_time = _clip(
            float(high_candle.get("high_time_ms") or high_candle.get("end_ms") or start_ms),
            start_ms, end_ms)
        low_time = _clip(
            float(low_candle.get("low_time_ms") or low_candle.get("end_ms") or start_ms),
            start_ms, end_ms)
        windows.append({
            "label": label,
            "start_ms": start_ms,
            "end_ms": end_ms,
            "status": ("ACTIVE" if start_ms <= now_ms < end_ms
                       else "PENDING" if now_ms < start_ms else "COMPLETE"),
            "projected_high": {
                "price": round(float(high_candle["high"]), 2),
                "t_ms": int(high_time),
            },
            "projected_low": {
                "price": round(float(low_candle["low"]), 2),
                "t_ms": int(low_time),
            },
            "invalidation": json_safe_copy(invalidation),
            "target_timestamps": {"high": int(high_time), "low": int(low_time)},
        })
    sim["session_windows"] = windows


def _reconcile_horizon_bundle(bundle: dict[str, dict], now_ms: int,
                              newly_built: set[str] | None = None) -> None:
    for horizon, sim in bundle.items():
        if newly_built is not None and horizon not in newly_built:
            continue
        if sim.get("available"):
            _sync_horizon_outputs(sim)
            close = float((sim.get("projected_close") or {}).get(
                "price", sim.get("origin") or 0.0))
            sim["path_sequence"] = _path_sequence(
                sim.get("projected_high") or {}, sim.get("projected_low") or {},
                close, str(sim.get("horizon") or "4h"),
                sim.get("primary_target_side") or sim.get("velocity_side"))
            _sync_primary_target(sim)
            _sync_secondary_target(sim)
            if str(sim.get("horizon") or "") in (newly_built or set()):
                _precommit_scenarios(sim)
                if sim.get("horizon") == "1w":
                    sim["weekly_invalidation"] = json_safe_copy(
                        sim.get("invalidation") or {})
            _sync_reversal_zones(sim)
            sim["three_line_directive"] = _three_line_directive(sim)


def _step_breakdown(horizon: str, candles: list[dict], schedule: dict) -> list[dict]:
    if horizon == "1h":
        labels = [f"{index * 15:02d}–{(index + 1) * 15:02d}"
                  for index in range(len(candles))]
    elif horizon == "4h":
        labels = [f"H{i + 1}" for i in range(len(candles))]
    elif horizon == "1d":
        labels = [f"{hour:02d}–{(hour + 4) % 24:02d}" for hour in range(0, 24, 4)]
    elif horizon == "1w":
        labels = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    else:
        labels = [f"Week {i + 1}" for i in range(len(candles))]
    rows = []
    scheduled = schedule.get("schedule") or []
    for index, candle in enumerate(candles):
        direction = "Bullish" if candle.get("close", 0) >= candle.get("open", 0) else "Bearish"
        step = labels[index] if index < len(labels) else f"Step {index + 1}"
        if horizon == "1h":
            end = int(candle.get("end_ms") or candle.get("timestamp_ms") or 0)
            start = end - HORIZONS["1h"].projected_candle_ms
            step = f"{_pkt_time(start)}–{_pkt_time(end)}"
        elif horizon == "4h":
            step = f"{step} · {candle.get('time_pkt', '')}"
        elif horizon == "1d":
            start = datetime.fromtimestamp(int(candle.get("timestamp_ms") or 0) / 1000
                                            + 5 * 60 * 60, timezone.utc)
            end = start + timedelta(hours=4)
            step = f"{start:%H:%M}–{end:%H:%M} PKT"
        elif horizon in ("1w", "1M"):
            step = f"{step} · {candle.get('time_pkt', '')}"
        end_ms = int(candle.get("end_ms") or (
            int(candle.get("timestamp_ms") or 0)
            + (HORIZONS[horizon].projected_candle_ms if horizon == "1d" else 0)))
        high_time = int(candle.get("high_time_ms") or end_ms)
        low_time = int(candle.get("low_time_ms") or end_ms)
        high_time_pkt = _pkt_time(high_time, horizon in ("1w", "1M")) if high_time else None
        low_time_pkt = _pkt_time(low_time, horizon in ("1w", "1M")) if low_time else None
        step_sigma = max(float(candle.get("step_sigma") or 0.0), 1e-9)
        baseline_sigma = max(float(candle.get("baseline_sigma") or step_sigma), 1e-9)
        sigma_ratio = step_sigma / baseline_sigma
        tier_score = 1.5 + 1.5 * math.tanh(math.log(max(sigma_ratio, 1e-6)))
        row = {"step": step,
               "high": candle.get("high"), "low": candle.get("low"),
               "close": candle.get("close"), "direction": direction,
               "candle_type": candle.get("formation") or direction,
               "time_pkt": candle.get("time_pkt"),
               "high_time_pkt": high_time_pkt, "low_time_pkt": low_time_pkt,
               "volatility": candle.get("vol_label") or "Moderate",
               "volatility_tier": tier_score,
               "step_sigma_ratio": sigma_ratio}
        if index < len(scheduled):
            row["volatility"] = scheduled[index].get("label", row["volatility"])
            row["reason"] = scheduled[index].get("reason", "")
        rows.append(row)
    return rows


def _higher_tf_alignment(horizon: str, net_score: float,
                         context: dict[str, dict] | None) -> tuple[str, float]:
    order = {"1h": ("4h", "1d", "1w", "1M"),
             "4h": ("1d", "1w", "1M"), "1d": ("1w", "1M"),
             "1w": ("1M",), "1M": ()}[horizon]
    available = [(name, context[name]) for name in order
                 if context and context.get(name, {}).get("available")]
    if not available:
        return ("Top timeframe; no higher-horizon alignment" if horizon == "1M"
                else "No higher-timeframe context"), 1.0
    own = "bullish" if net_score >= 0.20 else "bearish" if net_score <= -0.20 else "neutral"
    labels = []
    opposing = []
    for name, payload in available:
        direction = _context_direction(payload)
        symbol = {"bullish": "Bullish", "bearish": "Bearish"}.get(direction, "Range")
        labels.append(f"{name.upper()} {symbol}")
        if direction in ("bullish", "bearish") and net_score:
            if (net_score > 0) != (direction == "bullish"):
                opposing.append((name, symbol))
    if own == "neutral":
        return "Higher-timeframe context: " + " & ".join(labels), 1.0
    if opposing and own in ("bullish", "bearish"):
        first_name, first_direction = opposing[0]
        text = f"Counter-trend {own} move inside {first_name.upper()} {first_direction}"
        return text, 0.85
    aligned = [payload for _, payload in available
               if _context_direction(payload) == own
               and own in ("bullish", "bearish")]
    if aligned:
        return "Aligned with " + " & ".join(labels), 1.15
    return "Higher-timeframe context: " + " & ".join(labels), 1.0


def _live_forward_overlay(initial: dict, forward: dict, horizon: str,
                          now_ms: int, spot: float) -> dict:
    """Overlay a live remaining-window projection without changing the saved anchor."""
    opening, closing = window_bounds(horizon, now_ms)
    window_duration = max(closing - opening, 1)
    remaining_fraction = max(0.0, min(
        1.0, (closing - int(now_ms)) / window_duration))
    original = json_safe_copy(initial)
    locked_keys = (
        "origin", "invalidation", "invalidation_a", "invalidation_b",
        "exact_target_price", "locked_exact_target", "exact_target_time_ms",
        "exact_target_time_pkt", "expected_close", "projected_high",
        "projected_low", "projected_close", "range_68", "range_95",
        "range997", "sigma1_dn", "sigma1_up", "sigma2_dn", "sigma2_up",
        "sigma3_dn", "sigma3_up", "directional_regime", "primary_target_side",
        "primary_target_price", "primary_target", "secondary_target",
        "path_sequence", "scenario_a", "scenario_b_plan", "scenario_b_target",
        "scenario_b_close", "trade_zones", "reversal_zones", "session_windows",
        "projected_candles", "step_breakdown", "trajectory", "timestamps",
        "band68_high", "band68_low", "band95_high", "band95_low",
        "band997_high", "band997_low", "volatility_schedule",
        "higher_timeframe_bias", "higher_tf_alignment", "higher_tf_drift_scale",
        "htf_clamp_weight", "net_drift", "factor_attribution",
        "active_sigma_band",
    )
    locked_levels = {key: json_safe_copy(original[key])
                     for key in locked_keys if key in original}
    anchor = original.get("origin", forward.get("origin"))
    if anchor is None:
        raise ValueError(f"{horizon} recalibration has no window-open origin")
    forward_origin = float(anchor)
    baseline = original.get("initial_audit_baseline") or {
        "origin": original.get("origin"),
        "window_open_ms": original.get("window_open_ms", opening),
        "window_close_ms": original.get("window_close_ms", closing),
        "projected_high": json_safe_copy(original.get("projected_high") or {}),
        "projected_low": json_safe_copy(original.get("projected_low") or {}),
        "projected_close": json_safe_copy(original.get("projected_close") or {}),
    }
    original.setdefault("initial_audit_baseline", baseline)

    original_candles = original.get("projected_candles") or []
    if horizon in ("1h", "4h"):
        interval = HORIZONS[horizon].projected_candle_ms
        elapsed_steps = int(max(
            0, min(len(original_candles), (int(now_ms) - opening) // interval)))
        completed = json_safe_copy(original_candles[:elapsed_steps])
        for index, candle in enumerate(completed):
            end_ms = opening + (index + 1) * interval
            candle["timestamp_ms"] = end_ms
            candle["end_ms"] = end_ms
            candle["time_pkt"] = _pkt_time(end_ms)
    elif horizon == "1d":
        step_ms = 4 * HOUR_MS
        elapsed_steps = int(max(
            0, min(len(original_candles), (int(now_ms) - opening) // step_ms)))
        completed = json_safe_copy(original_candles[:elapsed_steps])
        for index, candle in enumerate(completed):
            start_ms = opening + index * step_ms
            end_ms = min(start_ms + step_ms, closing)
            candle["timestamp_ms"] = start_ms
            candle["end_ms"] = end_ms
            candle["time_pkt"] = _pkt_time(start_ms)
    else:
        completed = [
            candle for candle in original_candles
            if int(candle.get("end_ms") or candle.get("timestamp_ms") or 0) <= now_ms
        ]
    forward_candles = forward.get("projected_candles") or []
    remaining_count = max(1, len(original_candles) - len(completed))
    completed_count = len(completed)
    distance_scale = math.sqrt(remaining_fraction)

    def transform(value: float) -> float:
        return spot + (float(value) - forward_origin) * distance_scale

    tail = []
    for index in range(remaining_count):
        source_index = completed_count + index if horizon in ("1h", "4h", "1d") else index
        source = (forward_candles[min(source_index, len(forward_candles) - 1)]
                  if forward_candles else {})
        if horizon in ("1h", "4h"):
            interval = HORIZONS[horizon].projected_candle_ms
            end_ms = opening + (completed_count + index + 1) * interval
            start_ms = end_ms - interval
        elif horizon == "1d":
            slot = original_candles[
                min(completed_count + index, len(original_candles) - 1)]
            start_ms = int(slot["timestamp_ms"])
            end_ms = int(slot.get("end_ms") or (start_ms + HORIZONS["1d"].projected_candle_ms))
        else:
            start_ms = int(now_ms + (closing - now_ms) * index / remaining_count)
            end_ms = int(now_ms + (closing - now_ms) * (index + 1) / remaining_count)
        if horizon in ("1h", "4h") and index == 0 and completed:
            open_price = float(completed[-1].get("close") or spot)
        elif horizon == "1d" and index == 0:
            open_price = float(
                (original_candles[completed_count].get("open") if completed_count
                 < len(original_candles) else source.get("open")) or spot)
        elif horizon in ("1h", "4h", "1d") and index > 0:
            open_price = float(tail[-1]["close"])
        else:
            open_price = transform(source.get("open", forward_origin))
        close_price = transform(source.get("close", forward_origin))
        source_open = float(source.get("open") or forward_origin)
        high_price = max(
            transform(source.get("high", forward_origin)) + open_price - transform(source_open),
            open_price, close_price)
        low_price = min(
            transform(source.get("low", forward_origin)) + open_price - transform(source_open),
            open_price, close_price)
        if horizon == "1d" and index == 0:
            high_price = max(high_price, spot)
            low_price = min(low_price, spot)
        source_sigma = float(source.get("step_sigma") or 0.0)
        source_baseline_sigma = float(source.get("baseline_sigma") or source_sigma)
        tail.append({
            **json_safe_copy(source),
            "timestamp_ms": start_ms if horizon == "1d" else end_ms,
            "end_ms": end_ms,
            "open": round(open_price, 2),
            "high": round(high_price, 2),
            "low": round(low_price, 2),
            "close": round(close_price, 2),
            "step_sigma": source_sigma * distance_scale,
            "baseline_sigma": source_baseline_sigma * distance_scale,
            "bullish": close_price >= open_price,
            "time_pkt": _pkt_time(start_ms if horizon == "1d" else end_ms,
                                  horizon in ("1w", "1M")),
        })

    candles = completed + tail
    original_high = float(
        (baseline.get("projected_high") or {}).get("price")
        or (original.get("projected_high") or {}).get("price") or spot)
    original_low = float(
        (baseline.get("projected_low") or {}).get("price")
        or (original.get("projected_low") or {}).get("price") or spot)
    projected_high = max(
        [spot, original_high, *[float(candle["high"]) for candle in candles]])
    projected_low = min(
        [spot, original_low, *[float(candle["low"]) for candle in candles]])
    high_candle = max(candles, key=lambda candle: float(candle["high"]))
    low_candle = min(candles, key=lambda candle: float(candle["low"]))
    original_high_time = int(
        (baseline.get("projected_high") or {}).get("t_ms")
        or (original.get("projected_high") or {}).get("t_ms") or closing)
    original_low_time = int(
        (baseline.get("projected_low") or {}).get("t_ms")
        or (original.get("projected_low") or {}).get("t_ms") or closing)
    high_time = (original_high_time if original_high >=
                 max(float(candle["high"]) for candle in candles)
                 else int(high_candle.get("high_time_ms")
                          or high_candle.get("end_ms") or closing))
    low_time = (original_low_time if original_low <=
                min(float(candle["low"]) for candle in candles)
                else int(low_candle.get("low_time_ms")
                         or low_candle.get("end_ms") or closing))
    forward_close = float(
        (forward.get("projected_close") or {}).get("price") or spot)
    projected_close = spot + remaining_fraction * (forward_close - spot)
    projected_close = min(max(projected_close, projected_low), projected_high)
    for key in ("trajectory", "band68_low", "band68_high", "band95_low",
                "band95_high", "band997_low", "band997_high"):
        initial_values = list(original.get(key) or [])
        forward_values = list(forward.get(key) or [])
        if not initial_values or not forward_values:
            continue
        for index in range(completed_count, len(initial_values)):
            forward_index = min(index - completed_count, len(forward_values) - 1)
            initial_values[index] = round(transform(forward_values[forward_index]), 2)
        original[key] = initial_values
    for key in ("timestamps", "step_timestamps"):
        initial_times = list(original.get(key) or [])
        if initial_times:
            future_times = [int(candle.get("end_ms") or closing) for candle in tail]
            original[key] = initial_times[:completed_count] + future_times
    for key in ("range_68", "range_95", "range997"):
        initial_range = list(original.get(key) or [])
        forward_range = list(forward.get(key) or [])
        if len(initial_range) < 2 or len(forward_range) < 2:
            continue
        live_range = [transform(forward_range[0]), transform(forward_range[1])]
        original[key] = [
            round(min(float(initial_range[0]), *live_range, projected_low), 2),
            round(max(float(initial_range[1]), *live_range, projected_high), 2),
        ]

    original.update({
        "live_origin": round(spot, 2),
        "live_forward_projection": True,
        "live_projection_now_ms": int(now_ms),
        "remaining_time_fraction": remaining_fraction,
        "projected_candles": candles,
        "projected_high": {
            **(original.get("projected_high") or {}),
            "price": round(projected_high, 2),
            "t_ms": high_time,
        },
        "projected_low": {
            **(original.get("projected_low") or {}),
            "price": round(projected_low, 2),
            "t_ms": low_time,
        },
        "projected_close": {
            **(original.get("projected_close") or {}),
            "price": round(projected_close, 2),
            "t_ms": closing,
        },
    })
    for key in ("velocity_ratio", "velocity_side", "velocity_expansion_factor",
                "velocity_elasticity", "align_score", "effective_sigma_mult",
                "rho_live", "htf_clamp_weight", "sigma_per_bar", "step_sigmas",
                "step_timestamps", "volatility_schedule", "step_breakdown",
                "active_sigma_band", "primary_target_side", "primary_target_price",
                "net_drift", "directional_regime", "higher_timeframe_bias",
                "higher_tf_alignment", "momentum_persistence",
                "follow_through_discount", "z_follow_through",
                "drift_bias_adjustment", "sigma_calibration_multiplier",
                "invalidation"):
        if key in forward:
            original[key] = json_safe_copy(forward[key])
    if horizon in ("1h", "4h", "1d"):
        fixed_times = [int(candle.get("end_ms") or closing) for candle in candles]
        original["timestamps"] = fixed_times
        original["step_timestamps"] = fixed_times
    _sync_horizon_outputs(original)
    if horizon in ("1h", "4h"):
        _precommit_scenarios(original)
        projected_close = float(
            (original.get("projected_close") or {}).get("price") or spot)
    else:
        projected_close = float(
            (original.get("projected_close") or {}).get("price") or spot)
    if horizon == "1d":
        _sync_session_windows(original)
    original["range_68"] = list(original.get("range_68") or [projected_low, projected_high])
    original["range_95"] = list(original.get("range_95") or [projected_low, projected_high])
    original["range997"] = list(original.get("range997") or [projected_low, projected_high])
    original["sigma1_dn"], original["sigma1_up"] = original["range_68"]
    original["sigma2_dn"], original["sigma2_up"] = original["range_95"]
    original["sigma3_dn"], original["sigma3_up"] = original["range997"]
    original["step_breakdown"] = _step_breakdown(
        horizon, candles, original.get("volatility_schedule") or {})
    original["path_sequence"] = _path_sequence(
        original["projected_high"], original["projected_low"], projected_close,
        horizon, original.get("primary_target_side") or original.get("velocity_side"))
    _sync_primary_target(original)
    _sync_secondary_target(original)
    for key, value in locked_levels.items():
        original[key] = value
    locked_close = (locked_levels.get("projected_close") or {}).get("price")
    if locked_close is not None:
        projected_close = float(locked_close)
    original["projected_close"]["price"] = round(projected_close, 2)
    scenario_b = original.get("scenario_b_plan") or {}
    b_target = scenario_b.get("target") or {}
    if b_target.get("price") is not None:
        b_target["price"] = round(float(b_target["price"]), 2)
        scenario_b["primary_target_price"] = b_target["price"]
        scenario_b["expected_close"] = b_target["price"]
        original["scenario_b_close"] = b_target["price"]
        original["scenario_b_target"] = json_safe_copy(b_target)
    _set_path_invalidation_status(original)
    original["contract_violations"] = validate_ab_contract(original)
    if original["contract_violations"]:
        log.warning(
            "QF %s continuation violates the A/B contract: %s",
            horizon, "; ".join(original["contract_violations"]))
    original["live_origin"] = round(spot, 2)
    original["live_forward_origin"] = round(forward_origin, 2)
    original["three_line_directive"] = _three_line_directive(original)
    for candle in original.get("projected_candles") or []:
        candle_time = int(candle.get("timestamp_ms") or candle.get("end_ms") or 0)
        if candle_time:
            candle["time_pkt"] = _pkt_time(
                candle_time, horizon in ("1w", "1M"))
    return original


def build_horizon_bundle(m, now_ms: int, daily_plan: dict | None = None,
                         existing_horizons: dict[str, dict] | None = None,
                         store=None,
                         continuation_horizons: set[str] | None = None) -> dict[str, dict]:
    """Build five independent QF horizons; cross-horizon data is descriptive only."""
    bundle: dict[str, dict] = {}
    newly_built: set[str] = set()
    locked_horizons: set[str] = set()
    continuations = set(continuation_horizons or ())
    for horizon in ("1M", "1w", "1d", "4h", "1h"):
        existing = (existing_horizons or {}).get(horizon)
        context = {}
        if existing and existing.get("window_open_ms") is not None \
                and existing.get("window_close_ms") is not None:
            expected_open, expected_close = window_bounds(horizon, now_ms)
            if (int(existing["window_open_ms"]) != expected_open
                    or int(existing["window_close_ms"]) != expected_close
                    or not expected_open <= int(now_ms) < expected_close):
                existing = None
        if existing and existing.get("available"):
            status = str(existing.get("plan_status") or existing.get("status") or "")
            if status.upper() == "SUPERSEDED":
                if horizon in ("1w", "1M"):
                    bundle[horizon] = json_safe_copy(existing)
                    locked_horizons.add(horizon)
                    continue
                continuations.add(horizon)
            else:
                bundle[horizon] = json_safe_copy(existing)
                if status:
                    apply_active_scenario(bundle[horizon], status, context)
                locked_horizons.add(horizon)
                continue
        sim = build_horizon(horizon, m, now_ms, daily_plan=daily_plan,
                            higher_tf_context=context, store=store,
                            continuation=horizon in continuations)
        bundle[horizon] = sim
        newly_built.add(horizon)
    directions = {key: str(value.get("directional_regime") or "neutral").lower()
                  for key, value in bundle.items() if value.get("available")}
    arrows = {"bullish": "↑", "bearish": "↓", "neutral": "↔"}
    correlation = " · ".join(
        f"{key.upper()} {arrows.get(directions[key], '↔')}" if key in directions
        else f"{key.upper()} unavailable"
        for key in ("1M", "1w", "1d", "4h", "1h"))
    for horizon, sim in bundle.items():
        if horizon not in locked_horizons:
            sim["cross_horizon_correlation"] = correlation
    for horizon, sim in bundle.items():
        if horizon in locked_horizons:
            continue
        sim["higher_tf_alignment"] = "Independent horizon; no higher-timeframe input"
        sim["higher_tf_drift_scale"] = 1.0
        candles = sim.get("projected_candles") or []
        if candles and not sim.get("continuation"):
            new_times = _anchor_projected_candle_times(horizon, candles, now_ms)
            interval = HORIZONS[horizon].projected_candle_ms
            _, window_end = window_bounds(horizon, now_ms)
            end_times = [min(time_ms + interval if horizon == "1d" else time_ms,
                             window_end) for time_ms in new_times]
            for key in ("timestamps", "step_timestamps"):
                old_stamps = sim.get(key) or []
                if old_stamps:
                    sim[key] = end_times[:len(old_stamps)]
            schedule = sim.get("volatility_schedule") or {}
            for key in ("prime_window", "pivot_window"):
                marker = schedule.get(key) or {}
                if marker.get("ms") is not None:
                    marker["pkt"] = datetime.fromtimestamp(
                        int(marker["ms"]) / 1000 + 5 * 60 * 60, timezone.utc).strftime("%H:%M")
                    marker["text"] = f"{marker['pkt']} PKT"
                marker.pop("utc", None)
            for index, candle in enumerate(candles):
                candle["timestamp_ms"] = new_times[index]
                candle["end_ms"] = (new_times[index] + interval
                                    if horizon == "1d" else new_times[index])
                candle["time_pkt"] = _pkt_time(
                    int(candle.get("timestamp_ms") or 0), horizon in ("1w", "1M"))
                candle.pop("time_utc_pkt", None)
            _sync_horizon_outputs(sim)
            previous = float(sim["projected_close"]["price"])
            sim["market_structure"] = _market_structure(
                float(sim.get("origin") or previous), previous,
                sim.get("range_68") or [previous, previous])
            sim["path_sequence"] = _path_sequence(
                sim.get("projected_high") or {}, sim.get("projected_low") or {}, previous,
                horizon, sim.get("primary_target_side") or sim.get("velocity_side"))
            _sync_primary_target(sim)
            _sync_secondary_target(sim)
        sim["three_line_directive"] = _three_line_directive(sim)
    _reconcile_horizon_bundle(bundle, now_ms, newly_built)
    for horizon in ("1M", "1w", "1d", "4h", "1h"):
        sim = bundle.get(horizon) or {}
        if not sim.get("available"):
            continue
        spot = getattr(getattr(m, "spot", None), "last", None)
        if spot is not None:
            sim["live_origin"] = round(float(spot), 2)
            sim["current_price"] = round(float(spot), 2)
            sim["live_projection_now_ms"] = int(now_ms)
            if horizon in ("1d", "4h", "1h"):
                sim["origin_ms"] = int(now_ms)
                sim["origin_price"] = round(float(spot), 2)
                sim["live_origin_ms"] = int(now_ms)
                sim["live_origin_price"] = round(float(spot), 2)
        apply_active_scenario(
            sim, str(sim.get("plan_status") or sim.get("status") or "SCENARIO A ACTIVE"),
            {})
        sim["contract_violations"] = validate_ab_contract(sim)
        if sim["contract_violations"]:
            log.warning(
                "QF %s bundle violates the A/B contract: %s",
                horizon, "; ".join(sim["contract_violations"]))
    return bundle


def _decision_confluence_weights(store) -> dict[str, float]:
    if store is None or not hasattr(store, "qf_daily_decisions"):
        return {}
    wins: dict[str, int] = {}
    samples: dict[str, int] = {}
    for row in store.qf_daily_decisions(limit=365, scored_only=True):
        outcome = row.get("outcome") or {}
        success = bool(outcome.get("call_hit"))
        for item in row.get("confluences") or []:
            key = str(item.get("key") or "")
            if not key:
                continue
            samples[key] = samples.get(key, 0) + 1
            wins[key] = wins.get(key, 0) + int(success)
    return {
        key: round(0.5 + (wins.get(key, 0) + 3) / (count + 6), 4)
        for key, count in samples.items()
    }


def build_daily_decision(bundle: dict[str, dict], market, store,
                         now_ms: int) -> dict:
    """Create the plain-language daily call from the locked top-down horizon plans."""
    daily_open, daily_close = window_bounds("1d", now_ms)
    spot = float(getattr(getattr(market, "spot", None), "last", None) or 0.0)
    vote_weights = {"1M": 3.0, "1w": 2.5, "1d": 2.0, "4h": 1.5, "1h": 0.75}
    weighted_bias = 0.0
    available_weight = 0.0
    for horizon, weight in vote_weights.items():
        payload = bundle.get(horizon) or {}
        if not payload.get("available"):
            continue
        direction = _context_direction(payload)
        sign = 1.0 if direction == "bullish" else -1.0 if direction == "bearish" else 0.0
        weighted_bias += weight * sign
        available_weight += weight
    base_score = weighted_bias / available_weight if available_weight else 0.0

    confluence_weights = _decision_confluence_weights(store)
    confluences: list[dict] = []
    gamma = _gamma(market, "intraday")
    call_wall = (gamma or {}).get("call_wall")
    put_wall = (gamma or {}).get("put_wall")
    if (call_wall is not None and float(call_wall) > 0) or (
            put_wall is not None and float(put_wall) > 0):
        walls = []
        if put_wall is not None and float(put_wall) > 0:
            walls.append(f"floor ${float(put_wall):,.0f}")
        if call_wall is not None and float(call_wall) > 0:
            walls.append(f"ceiling ${float(call_wall):,.0f}")
        confluences.append({
            "key": "dealer_walls",
            "label": "Options price barriers",
            "detail": " and ".join(walls),
            "supporting_direction": "range-bound",
        })

    liquidation_snapshot = getattr(market, "liq_levels", None)
    clusters = []
    if getattr(liquidation_snapshot, "available", False):
        for name, items in (("below", getattr(liquidation_snapshot, "longs", [])),
                            ("above", getattr(liquidation_snapshot, "shorts", []))):
            nearest = min(
                (item for item in items if float(getattr(item, "price", 0.0)) > 0),
                key=lambda item: abs(float(item.price) - spot),
                default=None,
            )
            if nearest is not None:
                clusters.append(f"${float(nearest.price):,.0f} {name}")
    else:
        for horizon in ("1h", "4h", "1d"):
            zones = (bundle.get(horizon) or {}).get("liquidation_zones") or []
            if zones:
                closest = min(
                    (zone for zone in zones if zone.get("low") is not None
                     and zone.get("high") is not None),
                    key=lambda zone: abs(
                        (float(zone["low"]) + float(zone["high"])) / 2.0 - spot),
                    default=None,
                )
                if closest is not None:
                    clusters.append(
                        f"${float(closest['low']):,.0f}–${float(closest['high']):,.0f}")
                    break
    if clusters:
        confluences.append({
            "key": "liquidation_clusters",
            "label": "Likely forced-order zones",
            "detail": " and ".join(clusters),
            "supporting_direction": "range-bound",
        })

    active_traps = (store.traps(status="active", limit=10)
                    if store is not None and hasattr(store, "traps") else [])
    book = (store.book_report(now_ms=now_ms, spot=spot)
            if store is not None and hasattr(store, "book_report") else None)
    depth = (book or {}).get("depth") or {}
    book_bias = None
    try:
        imbalance = float(depth.get("imbalance_025")) if depth.get("imbalance_025") is not None else None
    except (TypeError, ValueError):
        imbalance = None
    if imbalance is not None:
        book_time = int((book or {}).get("as_of_ms") or 0)
        if -1.0 <= imbalance <= 1.0 and 0 <= int(now_ms) - book_time <= 10 * 60_000:
            book_bias = ("bullish" if imbalance >= 0.10 else
                         "bearish" if imbalance <= -0.10 else "range-bound")
    trap_sides = [str(item.get("side") or "").lower() for item in active_traps]
    trap_bias = ("bearish" if any("bull" in side for side in trap_sides)
                 else "bullish" if any("bear" in side for side in trap_sides)
                 else None)
    pressure_bias = book_bias or trap_bias or "range-bound"
    if active_traps or book_bias is not None:
        details = []
        if active_traps:
            trap = active_traps[0]
            details.append(
                f"{str(trap.get('side') or 'active trap').replace('_', ' ')} near "
                f"${float(trap.get('level') or 0):,.0f} ({str(trap.get('timeframe') or '').upper()})"
            )
        if book_bias is not None:
            details.append(f"recent order flow leans {book_bias}")
        confluences.append({
            "key": "trap_orderbook_bias",
            "label": "Stop-run warning and nearby buying/selling pressure",
            "detail": "; ".join(details),
            "supporting_direction": pressure_bias,
        })

    confluences = confluences[:3]
    for item in confluences:
        item["learned_weight"] = confluence_weights.get(item["key"], 1.0)
    directional_confluences = [
        item for item in confluences
        if item.get("supporting_direction") in ("bullish", "bearish")
    ]
    directional_weight = sum(float(item["learned_weight"]) for item in directional_confluences)
    confluence_score = 0.0
    if directional_weight:
        confluence_score = sum(
            float(item["learned_weight"])
            * (1.0 if item["supporting_direction"] == "bullish" else -1.0)
            for item in directional_confluences
        ) / directional_weight
    score = 0.85 * base_score + 0.15 * confluence_score
    predicted = (
        "bullish" if score >= 0.15 else
        "bearish" if score <= -0.15 else
        "range-bound"
    )
    reliability = (
        sum(float(item["learned_weight"]) for item in confluences) / len(confluences)
        if confluences else 1.0
    )
    confidence = min(0.95, (0.50 + 0.45 * abs(score)) * reliability)

    parents = {name: bundle[name] for name in ("1w", "1M") if name in bundle}
    active_horizon = next(
        (name for name in ("1h", "4h", "1d")
         if (bundle.get(name) or {}).get("available")),
        None,
    )
    active_payload = bundle.get(active_horizon) or {} if active_horizon else {}
    active_copy = json_safe_copy(active_payload)
    apply_active_scenario(
        active_copy,
        str(active_payload.get("plan_status") or "SCENARIO A ACTIVE"),
        parents,
    )
    active = active_copy.get("active_scenario_view") or {}
    active_direction = str(active.get("direction") or predicted).lower()
    active_target = (active.get("target") or {}).get("price")
    bridge = active.get("higher_tf_bridge") or {}
    cap = bridge.get("cap_zone") or {}
    roadmap_target = bridge.get("clamped_target_price", active_target)
    invalidation = active.get("invalidation") or {}
    invalidation_side, invalidation_value = next(iter(invalidation.items()), (None, None))
    expiry = int(active_payload.get("window_close_ms") or daily_close)
    safe_direction = "above" if invalidation_side == "below" else (
        "below" if invalidation_side == "above" else None)
    money = lambda value: f"${float(value):,.0f}" if value is not None else None
    expiry_text = _pkt_time(expiry)
    active_name = active_horizon or "1d"
    if roadmap_target is not None:
        roadmap = (
            f"A {active_direction} move is active from now until {expiry_text} toward "
            f"{money(roadmap_target)}."
        )
    else:
        roadmap = f"The next locked {active_name.upper()} price destination is unavailable."
    if active_direction != predicted:
        roadmap += f" The broader day remains {predicted}."
    if cap.get("price") is not None:
        roadmap += (
            f" The move may stall in the locked {cap.get('horizon', '').upper()} "
            f"zone at {money(cap['low'])}–{money(cap['high'])}; rejection there favors "
            f"the broader {bridge.get('parent_direction', predicted).lower()} direction."
        )
    if invalidation_value is not None:
        roadmap += (
            f" The near-term move fails on a confirmed close "
            f"{invalidation_side} {money(invalidation_value)}."
        )
    if predicted == "range-bound":
        overall_text = "Range-Bound"
    else:
        overall_text = predicted.title()
    active_levels = {
        "horizon": active_name,
        "direction": active_direction,
        "origin": active_payload.get("origin"),
        "target_price": float(active_target) if active_target is not None else None,
        "roadmap_target_price": (
            float(roadmap_target) if roadmap_target is not None else None),
        "target_time_ms": (active.get("target") or {}).get("t_ms"),
        "invalidation": json_safe_copy(invalidation),
        "safe_direction": safe_direction,
        "safe_price": float(invalidation_value) if invalidation_value is not None else None,
        "higher_timeframe_cap": json_safe_copy(cap) if cap else None,
        "higher_timeframe_bridge": json_safe_copy(bridge) if bridge else None,
        "trade_zone": json_safe_copy(active.get("trade_zone") or {}),
    }
    return {
        "window_open_ms": daily_open,
        "window_close_ms": daily_close,
        "created_ms": int(now_ms),
        "predicted_direction": predicted,
        "overall_bias": overall_text,
        "directional_confidence": round(confidence, 3),
        "time_window": f"{_pkt_time(daily_open)}–{_pkt_time(daily_close)}",
        "target_price": active_levels["target_price"],
        "invalidation_price": active_levels["safe_price"],
        "origin": active_levels["origin"],
        "range_68": json_safe_copy((bundle.get("1d") or {}).get("range_68") or []),
        "expected_range": (
            float((bundle.get("1d") or {}).get("range_68", [0.0, 0.0])[1])
            - float((bundle.get("1d") or {}).get("range_68", [0.0, 0.0])[0])
            if len((bundle.get("1d") or {}).get("range_68") or []) >= 2 else None
        ),
        "active_levels": active_levels,
        "horizon_bias": {
            horizon: _context_direction(payload)
            for horizon, payload in bundle.items() if payload.get("available")
        },
        "confluences": confluences,
        "roadmap": roadmap,
        "safe_danger_levels": {
            "safe_direction": safe_direction,
            "safe_price": active_levels["safe_price"],
            "danger_direction": invalidation_side,
            "danger_price": active_levels["safe_price"],
            "higher_timeframe_cap": active_levels["higher_timeframe_cap"],
        },
    }


def build_horizon(horizon: str, m, now_ms: int, daily_plan: dict | None = None,
                  higher_tf_context: dict[str, dict] | None = None, store=None,
                  continuation: bool = False) -> dict:
    """Build one horizon independently with the shared Monte Carlo engine."""
    if horizon not in HORIZONS:
        raise KeyError(f"unknown horizon {horizon}")
    m = sanitize_spot_tick(m, now_ms)
    higher_tf_context = {}
    if not has_perp_market_data(m):
        return {
            "available": False,
            "horizon": horizon,
            "reason": "Quant Forecast requires Gate.io BTC_USDT perpetual candles and price.",
        }
    from core.qf_selfaudit import (
        effective_sigma_calibration,
        get_horizon_build_calibration,
    )
    calibration = get_horizon_build_calibration(store, horizon)
    calibration_multiplier = float(calibration["sigma_multiplier"])
    velocity_elasticity = float(calibration.get("velocity_elasticity") or 0.65)
    drift_bias_adjustment = float(calibration["drift_bias_adjustment"])
    spec = HORIZONS[horizon]
    df = _frame(m, horizon)
    if df is None or len(df) < 3:
        return {"available": False, "horizon": horizon, "reason":
                f"needs at least 3 {spec.base_candle} candles"}
    spot = _perp_price(m, float(df["close"].iloc[-1]))
    if spot is None:
        return {"available": False, "horizon": horizon,
                "reason": "BTC_USDT perpetual live price is unavailable."}
    window_open_ms, window_close_ms = window_bounds(horizon, now_ms)
    origin = (spot if continuation
              else _window_open_price(df, window_open_ms, spec.bar_ms))
    if not math.isfinite(origin) or origin <= 0.0:
        return {
            "available": False,
            "horizon": horizon,
            "reason": f"no candle close or open is available at the locked {horizon} anchor",
        }
    closes = df["close"].astype(float).to_numpy()
    sigmas, garch_meta = _garch_sigmas(df, spec)
    if not sigmas:
        return {"available": False, "horizon": horizon, "reason": garch_meta.get("reason", "volatility unavailable")}

    iv_atm, iv_skew = _iv_from_m(m)
    iv_ann = iv_atm / 100.0 if iv_atm is not None else None
    rv_ann = garch_meta.get("rv_ann")
    velocity = _velocity_metrics(df, spec, rv_ann, iv_ann)
    top_down_velocity = {}
    velocity_parents = {
        "1w": ("1M",), "1d": ("1w",), "4h": ("1d",),
        "1h": ("4h", "1d"),
    }.get(horizon, ())
    parent_labels = {"1M": "monthly", "1w": "weekly", "1d": "daily", "4h": "four_hour"}
    for parent_horizon in velocity_parents:
        parent = (higher_tf_context or {}).get(parent_horizon) or {}
        if not parent.get("available"):
            continue
        parent_ratio = float(parent.get("velocity_ratio") or 1.0)
        local_log_velocity = math.log(max(float(velocity["velocity_ratio"]), 1e-6))
        parent_log_velocity = math.log(max(parent_ratio, 1e-6))
        parent_weight = 0.25 * (1.0 + math.tanh(parent_log_velocity))
        velocity["velocity_ratio"] = math.exp(
            (1.0 - parent_weight) * local_log_velocity
            + parent_weight * parent_log_velocity)
        label = parent_labels[parent_horizon]
        top_down_velocity[f"{label}_velocity_ratio"] = parent_ratio
        top_down_velocity[f"{label}_velocity_expansion_factor"] = float(
            parent.get("velocity_expansion_factor") or 1.0)
        top_down_velocity[f"{label}_velocity_weight"] = parent_weight
    if iv_ann is not None:
        iv_bar_var = iv_ann ** 2 / ((365 * DAY_MS) / spec.projected_candle_ms)
        sigmas = [
            math.sqrt((1.0 - spec.iv_weight) * s * s + spec.iv_weight * iv_bar_var)
            for s in sigmas
        ]

    gamma_desk = "intraday" if horizon == "4h" else spec.gamma_desk
    gamma = _perp_adjusted_gamma(m, gamma_desk)
    locked_parent = _nearest_locked_parent(horizon, higher_tf_context)
    parent_payload = locked_parent[1] if locked_parent else {}
    inherited_gamma_regime = parent_payload.get("gamma_regime")
    inherited_gamma_scale = parent_payload.get("gamma_scale")
    if inherited_gamma_regime:
        gamma["regime"] = inherited_gamma_regime
    gamma_scale = (
        float(inherited_gamma_scale)
        if inherited_gamma_scale is not None else
        0.88 if gamma.get("available") and gamma.get("regime") == "positive" else
        1.12 if gamma.get("available") and gamma.get("regime") == "negative" else 1.0
    )
    sigmas = [s * gamma_scale for s in sigmas]
    baseline_sigmas = list(sigmas)
    base_terminal_sigma = math.sqrt(sum(s * s for s in sigmas))
    expected_projected_range = spot * (
        math.exp(min(base_terminal_sigma, 20.0))
        - math.exp(-min(base_terminal_sigma, 20.0)))
    live_calibration = effective_sigma_calibration(
        store, horizon, m, now_ms, expected_projected_range)
    calibration_multiplier = float(live_calibration["effective_sigma_mult"])
    velocity_elasticity = float(live_calibration["velocity_elasticity"])
    drift_bias_adjustment = float(
        live_calibration["effective_drift_bias_adjustment"])
    if locked_parent:
        inherited_drift = parent_payload.get(
            "calibration_drift_bias", parent_payload.get("drift_bias_adjustment"))
        if inherited_drift is not None:
            drift_bias_adjustment = float(inherited_drift)
    sigmas = [s * calibration_multiplier for s in sigmas]

    skew_tail = _clip((iv_skew or 0.0) / 40.0, -0.25, 0.25)
    terminal_sigma = math.sqrt(sum(s * s for s in sigmas))
    profile_frame = df if "volume" in df.columns else df.assign(volume=0.0)
    vp = volume_profile(profile_frame, lookback=min(200, len(df)))
    factors = _factor_scores(
        df, m, spec, iv_skew, vp,
        calibration.get("factor_weight_multipliers") or {}, gamma)
    factor_net_score = sum(f["contribution"] for f in factors.values())
    clipped_factor_score = _clip(factor_net_score)
    factor_clip_adjustment = clipped_factor_score - factor_net_score
    higher_bias = _higher_bias_direction(higher_tf_context, horizon)
    if higher_bias == "bearish" and drift_bias_adjustment > 0.0:
        drift_bias_adjustment = 0.0
    drift_bias_used = _clip(drift_bias_adjustment, DRIFT_MIN, DRIFT_MAX)
    net_score = _clip(clipped_factor_score + drift_bias_used)
    calibration_drift_contribution = net_score - clipped_factor_score
    velocity_direction = "bullish" if velocity["velocity_side"] == "UP" else "bearish"
    log_velocity = math.log(max(float(velocity["velocity_ratio"]), 1e-6))
    velocity_activation = max(0.0, math.tanh(log_velocity))
    counter_trend_pullback = (
        horizon != "1M" and higher_bias is not None
        and velocity_direction != higher_bias
        and velocity_activation > 0.0
    )
    realized_sigma_ann = _annualized_rv(closes, spec.bar_ms)
    realized_sigma_ann = realized_sigma_ann if realized_sigma_ann is not None else rv_ann
    sigma_log_ratio = math.log(max(
        float(realized_sigma_ann or 0.0) / max(float(rv_ann or 0.0), 1e-6), 1e-6))
    align_score = _continuous_alignment_score(
        velocity["velocity_side"], iv_skew, higher_tf_context, sigma_log_ratio,
        horizon=horizon)
    velocity_expansion_factor, velocity_sigma_signal, _ = (
        _velocity_tail_scaling(
            float(velocity["velocity_ratio"]),
            float(realized_sigma_ann or 0.0), float(rv_ann or 0.0),
            align_score, velocity_elasticity)
    )
    if top_down_velocity:
        for parent_horizon in velocity_parents:
            label = parent_labels[parent_horizon]
            expansion = top_down_velocity.get(
                f"{label}_velocity_expansion_factor")
            weight = top_down_velocity.get(f"{label}_velocity_weight")
            if expansion is not None and weight is not None:
                velocity_expansion_factor = math.exp(
                    (1.0 - weight) * math.log(max(velocity_expansion_factor, 1e-6))
                    + weight * math.log(max(float(expansion), 1e-6)))
    htf_clamp_adjustment = 0.0
    velocity_drift_adjustment = 0.0
    strong_consensus_override = False
    alignment, drift_scale = "Independent horizon; no higher-timeframe input", 1.0
    raw_net_score = net_score
    locked_net_score = raw_net_score
    regime = _direction_from_drift(net_score)
    primary_side = "UP" if regime == "bullish" else "DOWN" if regime == "bearish" else "NEUTRAL"
    drift = np.zeros(len(sigmas))
    drift = (net_score * drift_scale * velocity_expansion_factor * 0.45
             * np.asarray(sigmas))
    context_order = {
        "1h": ("4h", "1d", "1w", "1M"),
        "4h": ("1d", "1w", "1M"), "1d": ("1w", "1M"),
        "1w": ("1M",), "1M": (),
    }[horizon]
    parent_contexts = [
        (higher_tf_context or {}).get(name) or {} for name in context_order
    ]
    dealer_call_wall = gamma.get("call_wall")
    dealer_put_wall = gamma.get("put_wall")
    if dealer_call_wall is None:
        dealer_call_wall = next(
            (parent.get("dealer_call_wall") or
             (parent.get("gamma") or {}).get("call_wall")
             for parent in parent_contexts
             if parent.get("dealer_call_wall") is not None
             or (parent.get("gamma") or {}).get("call_wall") is not None),
            None)
    if dealer_put_wall is None:
        dealer_put_wall = next(
            (parent.get("dealer_put_wall") or
             (parent.get("gamma") or {}).get("put_wall")
             for parent in parent_contexts
             if parent.get("dealer_put_wall") is not None
             or (parent.get("gamma") or {}).get("put_wall") is not None),
            None)
    wall = dealer_call_wall if primary_side == "UP" else dealer_put_wall
    if wall is not None and float(wall) > 0 and terminal_sigma > 0:
        wall_direction = 1.0 if float(wall) >= origin else -1.0
        if wall_direction * net_score > 0:
            wall_distance = abs(math.log(float(wall) / origin))
            wall_proximity = math.exp(-0.5 * (wall_distance / terminal_sigma) ** 2)
            drift *= 1.0 - 0.35 * wall_proximity

    rng = np.random.default_rng(SEED)
    steps = spec.projected_steps
    if horizon == "1M":
        from datetime import datetime, timezone
        d = datetime.fromtimestamp(now_ms / 1000, timezone.utc)
        if d.month == 12:
            next_month = datetime(d.year + 1, 1, 1, tzinfo=timezone.utc)
        else:
            next_month = datetime(d.year, d.month + 1, 1, tzinfo=timezone.utc)
        days = max(28, (next_month - d.replace(day=1)).days)
        steps = max(4, min(5, int(math.ceil(days / 7.0))))
    if continuation:
        remaining_steps = max(
            1, int(math.ceil(max(window_close_ms - int(now_ms), 1)
                             / spec.projected_candle_ms)))
        steps = min(steps, remaining_steps)
    substeps = spec.substeps
    total_substeps = steps * substeps
    repeated = np.repeat(np.asarray(sigmas[:steps]) / math.sqrt(substeps), substeps)
    drift_full = drift[:steps]
    mu = np.repeat(drift_full / substeps, substeps)

    student = rng.standard_t(STUDENT_DF, (PATHS, total_substeps))
    student /= math.sqrt(STUDENT_DF / (STUDENT_DF - 2.0))
    z = _centered_skewed_innovations(student, skew_tail)

    funding_stretched = abs(factors["Funding"]["score"]) >= 0.60
    oi_stretched = abs(factors["Open Interest"]["score"]) >= 0.60
    macro_events = _macro_events_in_window(m, now_ms,
                                           now_ms + steps * spec.projected_candle_ms)
    jump_trigger = (
        (gamma.get("available") and gamma.get("regime") == "negative")
        or funding_stretched
        or oi_stretched
        or bool(macro_events)
    )
    jump = np.zeros((PATHS, total_substeps), dtype=float)
    if jump_trigger:
        jump_mask = rng.random((PATHS, total_substeps)) < 0.015
        jump_sign = rng.choice(np.array([-1.0, 1.0]), size=(PATHS, total_substeps),
                               p=[0.50, 0.50])
        if net_score < 0:
            jump_sign = np.where(jump_sign < 0, jump_sign, rng.choice([-1.0, 1.0],
                                                                       size=(PATHS, total_substeps)))
        jump = jump_mask * jump_sign * rng.uniform(2.5, 4.5,
                                                   size=(PATHS, total_substeps))
    log_moves = z * repeated[None, :] + mu[None, :] + jump * repeated[None, :]
    log_path = np.concatenate([np.zeros((PATHS, 1)), np.cumsum(log_moves, axis=1)], axis=1)
    prices = origin * np.exp(log_path)

    projection_start_ms = int(now_ms) if continuation else window_open_ms
    timestamp_steps = [projection_start_ms]
    for step in range(steps):
        step_start = projection_start_ms + step * spec.projected_candle_ms
        step_end = min(step_start + spec.projected_candle_ms, window_close_ms)
        if step_end <= step_start:
            step_end = step_start + spec.projected_candle_ms
        timestamp_steps.extend(
            np.linspace(step_start, step_end, substeps + 1, dtype=np.int64)[1:].tolist())
    timestamps = np.asarray(timestamp_steps, dtype=np.int64)
    endpoint_cols = np.arange(substeps, total_substeps + 1, substeps)
    endpoints = prices[:, endpoint_cols]
    running_high = prices.max(axis=1)
    running_low = prices.min(axis=1)
    median_endpoint = float(np.percentile(endpoints[:, -1], 50.0))
    regime, conviction_status = _direction_with_mc_agreement(
        raw_net_score, origin, median_endpoint)
    primary_side = (
        "UP" if regime == "bullish" else
        "DOWN" if regime == "bearish" else "NEUTRAL"
    )
    high_extreme = float(np.percentile(running_high, 84.0))
    low_extreme = float(np.percentile(running_low, 16.0))
    target_log_move = math.log(median_endpoint / origin)
    candidate_log_paths = np.log(prices / origin)
    candidate_scales = np.divide(
        target_log_move,
        candidate_log_paths[:, -1],
        out=np.zeros(len(prices), dtype=float),
        where=np.abs(candidate_log_paths[:, -1]) > 1e-12,
    )
    candidate_scales = np.clip(candidate_scales, -20.0, 20.0)
    candidate_prices = origin * np.exp(
        np.clip(candidate_log_paths * candidate_scales[:, None], -20.0, 20.0))
    candidate_max_excursion = np.max(
        np.abs(candidate_prices[:, endpoint_cols] - origin), axis=1)
    candidate_final_excursion = np.abs(candidate_prices[:, -1] - origin)
    persistence_shortfall = np.maximum(
        0.0, 0.25 * candidate_max_excursion - candidate_final_excursion)
    endpoint_scale = max(float(np.std(endpoints[:, -1])), origin * 0.001)
    high_scale = max(high_extreme - float(np.percentile(running_high, 50.0)), origin * 0.001)
    low_scale = max(float(np.percentile(running_low, 50.0)) - low_extreme, origin * 0.001)
    representative_score = (
        3.0 * np.abs(endpoints[:, -1] - median_endpoint) / endpoint_scale
        + np.abs(running_high - high_extreme) / high_scale
        + np.abs(running_low - low_extreme) / low_scale
        + 100.0 * persistence_shortfall / origin
    )
    representative_index = int(np.argmin(representative_score))
    representative_log_path = candidate_log_paths[representative_index]
    path_scale = candidate_scales[representative_index]
    representative_prices = origin * np.exp(
        np.clip(representative_log_path * path_scale, -20.0, 20.0))
    trajectory = representative_prices[endpoint_cols]
    band68_low = np.percentile(endpoints, BAND_LOW, axis=0)
    band68_high = np.percentile(endpoints, BAND_HIGH, axis=0)
    band95_low = np.percentile(endpoints, 2.5, axis=0)
    band95_high = np.percentile(endpoints, 97.5, axis=0)
    band997_low = np.percentile(endpoints, 0.15, axis=0)
    band997_high = np.percentile(endpoints, 99.85, axis=0)
    path_times = timestamps[endpoint_cols]

    projected_high = float(np.median(running_high))
    projected_low = float(np.median(running_low))
    hi_idx = int(np.median(np.argmax(prices, axis=1)))
    lo_idx = int(np.median(np.argmin(prices, axis=1)))
    hi_t = int(timestamps[max(0, min(len(timestamps) - 1, hi_idx))])
    lo_t = int(timestamps[max(0, min(len(timestamps) - 1, lo_idx))])

    forecast_vol_ann = math.sqrt(float(np.mean(np.square(sigmas)))) * math.sqrt(
        (365 * DAY_MS) / spec.projected_candle_ms)
    tier_frame = df
    tier_bar_ms = spec.bar_ms
    if horizon == "4h":
        hourly = (getattr(getattr(m, "spot", None), "frames", None) or {}).get("1h")
        if hourly is not None and not hourly.empty:
            tier_frame = hourly
            tier_bar_ms = HOUR_MS
    volatility_tier_thresholds = _realized_horizon_tier_thresholds(
        tier_frame, spec, bar_ms=tier_bar_ms)
    vol_tier = _plain_volatility_tier(
        forecast_vol_ann, horizon=horizon, thresholds=volatility_tier_thresholds)
    squeeze = _squeeze_tag(gamma, net_score,
                           float(np.mean(sigmas) / max(float(np.std(closes[-min(50, len(closes)):], ddof=1)), 1e-9)))
    schedule_probe = {"rv_ann": rv_ann, "iv_ann": iv_ann, "iv_weight": spec.iv_weight,
                      "volatility_tier": vol_tier,
                      "volatility_tier_thresholds": volatility_tier_thresholds,
                      "step_sigmas": [float(x) for x in sigmas[:steps]],
                      "step_timestamps": [int(x) for x in path_times],
                      "projected_high": {"price": round(projected_high, 2), "t_ms": hi_t},
                      "projected_low": {"price": round(projected_low, 2), "t_ms": lo_t}}
    schedule = volatility_schedule(horizon, m, schedule_probe, now_ms)

    projected_candles = []
    candle_open = origin
    for k in range(steps):
        representative_seg = representative_prices[
            k * substeps:(k + 1) * substeps + 1]
        representative_times = timestamps[k * substeps:(k + 1) * substeps + 1]
        t_ms = int(path_times[k])
        candle_time_ms = (t_ms - spec.projected_candle_ms
                          if horizon == "1d" else t_ms)
        candle_close = float(trajectory[k])
        path_high = float(np.max(representative_seg))
        path_low = float(np.min(representative_seg))
        high_index = int(np.argmax(representative_seg))
        low_index = int(np.argmin(representative_seg))
        min_wick = max(0.35 * float(sigmas[k]) * abs(candle_close), 0.01)
        open_r, close_r = round(candle_open, 2), round(candle_close, 2)
        candle_high = round(max(path_high, max(open_r, close_r) + min_wick), 2)
        candle_low = round(min(path_low, min(open_r, close_r) - min_wick), 2)
        candle_formation = _candle_formation(
            open_r, candle_high, candle_low, close_r)
        prime_t = (schedule.get("prime_window") or {}).get("ms")
        pivot_t = (schedule.get("pivot_window") or {}).get("ms")
        is_prime = prime_t is not None and abs(t_ms - int(prime_t)) <= spec.projected_candle_ms
        is_pivot = abs(t_ms - hi_t) <= spec.projected_candle_ms or abs(t_ms - lo_t) <= spec.projected_candle_ms
        projected_candles.append({
            "timestamp_ms": candle_time_ms,
            "open": open_r,
            "end_ms": t_ms,
            "high": candle_high,
            "low": candle_low,
            "close": close_r,
            "high_time_ms": int(representative_times[high_index]),
            "low_time_ms": int(representative_times[low_index]),
            "high_time_pkt": _pkt_time(
                int(representative_times[high_index]), horizon in ("1w", "1M")),
            "low_time_pkt": _pkt_time(
                int(representative_times[low_index]), horizon in ("1w", "1M")),
            "step_sigma": float(sigmas[k]),
            "baseline_sigma": float(baseline_sigmas[k]),
            "bullish": bool(close_r >= open_r),
            "vol_label": vol_tier,
            "formation": candle_formation,
            "projected_close_label": f"Close ~${close_r:,.0f}",
            "time_pkt": _pkt_time(candle_time_ms, horizon in ("1w", "1M")),
            "is_prime_window": bool(is_prime),
            "is_pivot_window": bool(is_pivot),
        })
        candle_open = close_r

    for candle in projected_candles:
        min_wick = max(0.35 * float(candle["step_sigma"]) * abs(float(candle["close"])), 0.01)
        candle["high"] = round(max(
            float(candle["high"]), max(float(candle["open"]), float(candle["close"])) + min_wick), 2)
        candle["low"] = round(min(
            float(candle["low"]), min(float(candle["open"]), float(candle["close"])) - min_wick), 2)

    projected_high_candle = max(projected_candles, key=lambda candle: candle["high"])
    projected_low_candle = min(projected_candles, key=lambda candle: candle["low"])
    projected_high = float(projected_high_candle["high"])
    projected_low = float(projected_low_candle["low"])
    hi_t = int(projected_high_candle["end_ms"])
    lo_t = int(projected_low_candle["end_ms"])
    projected_close_price = float(projected_candles[-1]["close"])
    projected_close_time = int(projected_candles[-1]["end_ms"])

    volatility_buffer = 1.5 * abs(origin) * math.sqrt(sum(s * s for s in sigmas[:steps]))
    if horizon == "1h":
        step_sigma = float(velocity.get("expected_step_sigma") or 0.0)
        volatility_buffer = max(volatility_buffer, abs(origin) * max(0.0025, 2.5 * step_sigma))
    if primary_side == "UP":
        invalidation = {"below": round(origin - volatility_buffer, 2)}
    else:
        invalidation = {"above": round(origin + volatility_buffer, 2)}
    if not invalidation or next(iter(invalidation.values()), None) is None:
        invalidation = {"above": round(origin + max(origin * 0.005, 0.01), 2)}
    levels: list[dict] = []
    gamma_wall_pin = (
        dealer_call_wall is not None and dealer_put_wall is not None
        and round(float(dealer_call_wall), 2) == round(float(dealer_put_wall), 2)
    )
    if gamma_wall_pin:
        levels.append(_level_odds(
            "Gamma Pin (Call/Put Wall)", float(dealer_call_wall), spot,
            running_high, running_low))
    for label, key in (
        ("Call Wall", "call_wall"), ("Put Wall", "put_wall"),
        ("Zero Gamma Flip", "zero_gamma_level")
    ):
        if gamma_wall_pin and key in ("call_wall", "put_wall"):
            continue
        value = gamma.get(key) if gamma.get("available") else None
        if value:
            levels.append(_level_odds(label, float(value), spot, running_high, running_low))
    if getattr(vp, "available", False):
        for label, value in (
            ("Volume POC", vp.poc), ("Value Area High", vp.value_area_high),
            ("Value Area Low", vp.value_area_low),
        ):
            if value:
                levels.append(_level_odds(label, float(value), spot, running_high, running_low))
    from core.quant_forecast import estimated_liquidation_zones
    flow_for_liquidations = _flow_frame(m, spec)
    liquidation_zones = estimated_liquidation_zones(profile_frame, flow_for_liquidations)

    end = prices[:, -1]
    for label, band in (("±1σ", band68_high), ("±2σ", band95_high)):
        levels.append(_level_odds(f"{label} Upper", float(band[-1]), spot, running_high, running_low))
    for label, band in (("±1σ", band68_low), ("±2σ", band95_low)):
        levels.append(_level_odds(f"{label} Lower", float(band[-1]), spot, running_high, running_low))

    iv_rv_spread = iv_ann - rv_ann if iv_ann is not None and rv_ann is not None else None
    end_low68, end_high68 = float(np.percentile(end, BAND_LOW)), float(np.percentile(end, BAND_HIGH))
    end_low95, end_high95 = float(np.percentile(end, 2.5)), float(np.percentile(end, 97.5))
    end_low997, end_high997 = float(np.percentile(end, 0.15)), float(np.percentile(end, 99.85))
    sigma_prices = {
        "1σ": (end_low68, end_high68),
        "2σ": (end_low95, end_high95),
        "3σ": (end_low997, end_high997),
    }
    one_low, one_high = sigma_prices["1σ"]
    three_low, three_high = sigma_prices["3σ"]
    active_sigma_level = _active_sigma_level(
        str(velocity.get("active_sigma_band") or "1σ"))
    if primary_side == "UP":
        primary_price = {
            1: one_high,
            2: end_high95,
            3: end_high997,
        }[active_sigma_level]
    elif primary_side == "DOWN":
        primary_price = {
            1: one_low,
            2: end_low95,
            3: end_low997,
        }[active_sigma_level]
    else:
        primary_price = projected_close_price
    monthly_context = (higher_tf_context or {}).get("1M") or {}
    derivatives_metrics = _perp_derivatives_metrics(m, spec)
    inherited_levels = {}
    if dealer_call_wall is not None:
        inherited_levels["dealer_call_wall"] = float(dealer_call_wall)
    if dealer_put_wall is not None:
        inherited_levels["dealer_put_wall"] = float(dealer_put_wall)
    result = {
        "available": True,
        "horizon": horizon,
        "horizon_label": spec.label,
        "base_candle": spec.base_candle,
        "projected_candle": (
            "15m" if horizon == "1h" else "1h" if horizon == "4h" else
            "4h" if horizon == "1d" else "1d" if horizon == "1w" else "1w"),
        "created_ms": int(now_ms),
        "version": 0,
        "ab_contract_version": 1,
        "continuation": bool(continuation),
        "initial_audit_baseline": {
            "origin": round(origin, 2),
            "window_open_ms": window_open_ms,
            "window_close_ms": window_close_ms,
            "projected_high": {"price": round(projected_high, 2), "t_ms": hi_t},
            "projected_low": {"price": round(projected_low, 2), "t_ms": lo_t},
        },
        "window_open_ms": window_open_ms,
        "window_close_ms": window_close_ms,
        "origin": round(origin, 2),
        "live_price": round(spot, 2),
        "method": "3,000 deterministic Monte Carlo paths; GARCH/IV variance blend",
        "expected_range": round(expected_projected_range, 2),
        "perp_mark_price": gamma.get("perp_mark_price"),
        "deribit_index_spot": gamma.get("deribit_index_spot"),
        "perp_basis": gamma.get("perp_basis"),
        **derivatives_metrics,
        "rv_ann": rv_ann,
        "iv_ann": iv_ann,
        "iv_atm": iv_atm,
        "iv_skew": iv_skew,
        "iv_rv_spread": iv_rv_spread,
        "volatility_regime": _regime(iv_ann, rv_ann, iv_skew),
        "forecast_vol_ann": forecast_vol_ann,
        "volatility_tier": vol_tier,
        "volatility_tier_thresholds": volatility_tier_thresholds,
        "plain_volatility": vol_tier,
        "squeeze_state": squeeze,
        "jump_diffusion_triggered": bool(jump_trigger),
        "volatility_schedule": schedule,
        "step_breakdown": _step_breakdown(horizon, projected_candles, schedule),
        "garch": garch_meta,
        "iv_weight": spec.iv_weight,
        "gamma_regime": gamma.get("regime"),
        "gamma_scale": gamma_scale,
        "gamma_wall_pin": gamma_wall_pin,
        "gamma_pin_strike": (
            round(float(dealer_call_wall), 2) if gamma_wall_pin else None),
        "htf_clamp_weight": drift_scale,
        "calibration_drift_bias": drift_bias_adjustment,
        "locked_parent_horizon": locked_parent[0] if locked_parent else None,
        "directional_lock": None,
        "directional_lock_exempt": False,
        "sigma_calibration_multiplier": calibration_multiplier,
        "historical_sigma_multiplier": float(live_calibration["sigma_multiplier"]),
        "effective_sigma_mult": calibration_multiplier,
        "rho_live": round(float(live_calibration["rho_live"]), 6),
        "realized_range_so_far": round(
            float(live_calibration["realized_range_so_far"]), 6),
        "expected_range_elapsed": round(
            float(live_calibration["expected_range_elapsed"]), 6),
        "z_follow_through": float(live_calibration["z_follow_through"]),
        "follow_through_discount": float(
            live_calibration["follow_through_discount"]),
        "expected_step_sigma": float(velocity["expected_step_sigma"]),
        "momentum_persistence": math.tanh(
            abs(math.tanh(math.log(max(float(velocity["velocity_ratio"]), 1e-6))))
            * align_score),
        "baseline_sigma_per_bar": [round(s, 8) for s in baseline_sigmas],
        "projected_candle_ms": spec.projected_candle_ms,
        "velocity_elasticity": velocity_elasticity,
        "velocity_expansion_factor": velocity_expansion_factor,
        "top_down_velocity_context": top_down_velocity,
        "velocity_sigma_signal": velocity_sigma_signal,
        "velocity_sigma_log_ratio": sigma_log_ratio,
        "align_score": align_score,
        "drift_bias_adjustment": drift_bias_adjustment,
        "higher_timeframe_levels": inherited_levels,
        "monthly_structure_drift": float(monthly_context.get("net_drift") or 0.0),
        "gamma": gamma,
        **velocity,
        "primary_target_side": primary_side,
        "primary_target_price": round(primary_price, 2),
        "mc_median_close": round(median_endpoint, 2),
        "conviction_status": conviction_status,
        "exact_target_price": round(projected_close_price, 2),
        "exact_target_time_ms": projected_close_time,
        "exact_target_time_pkt": _pkt_time(projected_close_time, horizon == "1w"),
        "expected_close": round(projected_close_price, 2),
        "projected_close": {
            "price": round(projected_close_price, 2), "t_ms": projected_close_time},
        "dealer_call_wall": dealer_call_wall,
        "dealer_put_wall": dealer_put_wall,
        "scenario_b": "Counter-trend pullback" if counter_trend_pullback else None,
        "sigma_per_bar": [round(s, 8) for s in sigmas],
        "trajectory": [round(float(v), 2) for v in trajectory],
        "timestamps": [int(v) for v in path_times],
        "band68_low": [round(float(v), 2) for v in band68_low],
        "band68_high": [round(float(v), 2) for v in band68_high],
        "band95_low": [round(float(v), 2) for v in band95_low],
        "band95_high": [round(float(v), 2) for v in band95_high],
        "band997_low": [round(float(v), 2) for v in band997_low],
        "band997_high": [round(float(v), 2) for v in band997_high],
        "range_68": [round(end_low68, 2), round(end_high68, 2)],
        "range_95": [round(end_low95, 2), round(end_high95, 2)],
        "range997": [round(end_low997, 2), round(end_high997, 2)],
        "sigma1_dn": round(end_low68, 2),
        "sigma1_up": round(end_high68, 2),
        "sigma2_dn": round(end_low95, 2),
        "sigma2_up": round(end_high95, 2),
        "sigma3_dn": round(end_low997, 2),
        "sigma3_up": round(end_high997, 2),
        "projected_candles": projected_candles,
        "projected_high": {"price": round(projected_high, 2), "t_ms": hi_t},
        "projected_low": {"price": round(projected_low, 2), "t_ms": lo_t},
        "invalidation": invalidation,
        "net_drift": round(net_score, 3),
        "directional_regime": regime,
        "higher_tf_alignment": alignment,
        "higher_timeframe_bias": higher_bias or "neutral",
        "higher_tf_drift_scale": drift_scale,
        "factor_attribution": {
            "net_score": round(net_score, 3),
            "raw_net_score": round(raw_net_score, 3),
            "locked_net_score": round(locked_net_score, 3),
            "lock_action": "disabled",
            "regime": regime,
            "weights": {
                name: float(factor.get("weight", FACTOR_WEIGHTS.get(name, 0.0)))
                for name, factor in factors.items()
            },
            "weight_multipliers": {
                name: float(factor.get("weight_multiplier", 1.0))
                for name, factor in factors.items()
            },
            "adjustments": {
                "factor_clipping": factor_clip_adjustment,
                "calibration_drift_bias": calibration_drift_contribution,
                "higher_timeframe_clamp": htf_clamp_adjustment,
                "velocity": velocity_drift_adjustment,
                "strong_consensus_override": strong_consensus_override,
            },
            "factors": factors,
        },
        "level_odds": levels,
        "liquidation_zones": liquidation_zones,
        "touch_probabilities": {lv["label"]: lv["p_touch"] for lv in levels},
    }
    _sync_horizon_outputs(result)
    _enforce_projected_wicks(result.get("projected_candles") or [])
    _sync_horizon_outputs(result)
    if horizon == "1h":
        if primary_side == "UP" and result["invalidation"].get("below") is not None:
            result["invalidation"]["below"] = round(min(
                float(result["invalidation"]["below"]), origin - volatility_buffer), 2)
        elif primary_side == "DOWN" and result["invalidation"].get("above") is not None:
            result["invalidation"]["above"] = round(max(
                float(result["invalidation"]["above"]), origin + volatility_buffer), 2)
    _set_path_invalidation_status(result)
    invalidation = result["invalidation"]
    if horizon == "1w":
        _weekly_velocity_blocks(result, now_ms)
    elif horizon == "1d":
        weekly = (higher_tf_context or {}).get("1w") or {}
        blocks = weekly.get("daily_velocity_blocks") or []
        week_open, _ = window_bounds("1w", now_ms)
        day_open, _ = window_bounds("1d", now_ms)
        block_index = max(0, min(len(blocks) - 1, (day_open - week_open) // DAY_MS))
        if blocks:
            result["weekly_velocity_block"] = json_safe_copy(blocks[block_index])
            result["weekly_velocity_confluence"] = {
                "allocated_level": blocks[block_index].get("exact_level"),
                "daily_garch_sigma": float((result.get("garch") or {}).get("rv_ann") or 0.0),
                "daily_deribit_iv": result.get("iv_ann"),
                "daily_expected_step_sigma": result.get("expected_step_sigma"),
            }
        _sync_session_windows(result)
    elif horizon == "4h":
        daily = (higher_tf_context or {}).get("1d") or {}
        result["daily_velocity_block"] = json_safe_copy(
            daily.get("weekly_velocity_block") or {})
    result["initial_audit_baseline"]["projected_high"] = json_safe_copy(
        result.get("projected_high") or {})
    result["initial_audit_baseline"]["projected_low"] = json_safe_copy(
        result.get("projected_low") or {})
    result["initial_audit_baseline"]["projected_close"] = json_safe_copy(
        result.get("projected_close") or {})
    result["initial_audit_baseline"]["exact_target_price"] = result.get("exact_target_price")
    result["initial_audit_baseline"]["exact_target_time_ms"] = result.get("exact_target_time_ms")
    final_close = float(result["projected_close"]["price"])
    result["path_sequence"] = _path_sequence(
        result["projected_high"], result["projected_low"], final_close, horizon,
        result["primary_target_side"])
    _sync_primary_target(result)
    _sync_secondary_target(result)
    result["trade_zones"] = _trade_zones(
        result["projected_high"], result["projected_low"], invalidation,
        float(end_high68 - end_low68))
    if horizon == "1w":
        result["weekly_invalidation"] = json_safe_copy(invalidation)
    result["market_structure"] = _market_structure(
        origin, final_close, [end_low68, end_high68])
    result["structural_zones"] = _structural_zones(
        m, horizon, spot, float(end_high68 - end_low68))
    _sync_reversal_zones(result)
    _precommit_scenarios(result)
    result["three_line_directive"] = _three_line_directive(result)
    result["contract_violations"] = validate_ab_contract(result)
    if result["contract_violations"]:
        log.warning(
            "QF %s forecast violates the A/B contract: %s",
            horizon, "; ".join(result["contract_violations"]))
    return json_safe_copy(result)


def _level_odds(label: str, price: float, spot: float,
                running_high: np.ndarray, running_low: np.ndarray) -> dict:
    hit = running_high >= price if price > spot else running_low <= price
    side = "above" if price > spot else "below"
    return {
        "label": label,
        "price": round(price, 2),
        "side": side,
        "distance_pct": round((price / spot - 1.0) * 100.0, 3) if spot else 0.0,
        "p_touch": float(np.mean(hit)),
    }


def recalibrate_on_double_failure(store, m, row: dict, outcome: dict,
                                  now_ms: int, daily_plan: dict | None = None,
                                  *, manual_admin_recovery: bool = False) -> dict:
    """Re-anchor an active short horizon after both committed invalidations fail."""
    horizon = str(row.get("horizon") or "")
    if horizon not in HORIZONS:
        raise ValueError(f"unknown horizon {horizon!r} for double-failure recalibration")
    if not has_perp_market_data(m):
        raise ValueError("Double-failure recalibration requires BTC_USDT perpetual data.")

    payload = row.get("payload") or {}
    opened = int(row.get("window_open_ms") or payload.get("window_open_ms") or 0)
    closed = int(row.get("window_close_ms") or payload.get("window_close_ms") or 0)
    duration = max(closed - opened, 1)
    recalibration = payload.get("auto_recovery") or {}
    recalibration_count = int(recalibration.get("recalibration_count") or
                              (1 if recalibration else 0))
    max_recalibrations = {"1h": 1, "4h": 1, "1d": 2, "1w": 1, "1M": 1}[horizon]
    final_quarter_start = closed - duration // 4
    if recalibration_count and now_ms >= final_quarter_start:
        return {
            "state": "STAND ASIDE",
            "recalibration_count": recalibration_count,
            "max_recalibrations": max_recalibrations,
        }
    if recalibration_count >= max_recalibrations:
        return {
            "state": "RECALIBRATION CAP REACHED",
            "recalibration_count": recalibration_count,
            "max_recalibrations": max_recalibrations,
        }

    min_remaining_window = max(
        60_000, min(HORIZONS[horizon].projected_candle_ms, duration * 0.05))
    if int(now_ms) >= closed - min_remaining_window:
        return {
            "state": "WINDOW CLOSING",
            "recalibration_count": recalibration_count,
            "max_recalibrations": max_recalibrations,
        }
    if not manual_admin_recovery:
        return {
            "state": "STAND ASIDE",
            "recalibration_count": recalibration_count,
            "max_recalibrations": max_recalibrations,
            "reason": "automatic re-anchoring is disabled; use explicit admin recovery",
        }
    from core.framework_lock import require_unlocked
    require_unlocked("Manual double-failure horizon recovery")

    actual_high = _finite(outcome.get("actual_high"))
    actual_low = _finite(outcome.get("actual_low"))
    realized_range = (
        actual_high - actual_low
        if actual_high is not None and actual_low is not None else 0.0
    )
    expected_range = _finite(payload.get("expected_range"))
    if expected_range is None:
        high = _finite((payload.get("projected_high") or {}).get("price"))
        low = _finite((payload.get("projected_low") or {}).get("price"))
        expected_range = high - low if high is not None and low is not None else 0.0
    invalidation_a = outcome.get("invalidation_a") or payload.get("invalidation_a") or {}
    invalidation_b = outcome.get("invalidation_b") or payload.get("invalidation_b") or {}
    both_breached = bool(
        outcome.get("scenario_a_breach_ms") is not None
        and outcome.get("scenario_b_breach_ms") is not None
    )
    if not both_breached and actual_high is not None and actual_low is not None:
        both_breached = bool(
            (invalidation_a.get("below") is not None
             and actual_low <= float(invalidation_a["below"])
             or invalidation_a.get("above") is not None
             and actual_high >= float(invalidation_a["above"]))
            and
            (invalidation_b.get("below") is not None
             and actual_low <= float(invalidation_b["below"])
             or invalidation_b.get("above") is not None
             and actual_high >= float(invalidation_b["above"]))
        )
    if expected_range > 0 and realized_range > 1.25 * expected_range:
        failure_classification = "volatility_expansion_sweep"
    elif both_breached:
        failure_classification = "whipsaw_reversal"
    else:
        failure_classification = "double_invalidation"

    from core import qf_selfaudit
    prior_calibration = qf_selfaudit.get_calibrated_sigma_multiplier(store, horizon)
    sigma_multiplier = min(float(prior_calibration["sigma_multiplier"]) * 1.25, 1.50)
    calibration_state = store.qf_calibration_state(horizon)
    factor_multipliers = (
        (calibration_state or {}).get("factor_multipliers")
        or {name: 1.0 for name in FACTOR_WEIGHTS}
    )
    velocity_elasticity = float(
        (calibration_state or {}).get("velocity_elasticity")
        or prior_calibration.get("velocity_elasticity") or 1.0
    )
    # Audit-only policy: this recovery may re-anchor the forecast row, but it
    # must never mutate persisted qf_calibration_state automatically.

    spec = HORIZONS[horizon]
    frame = _frame(m, horizon)
    recent_closes = (
        frame["close"].astype(float).tail(8)
        if frame is not None and "close" in frame else pd.Series(dtype=float)
    )
    momentum = (
        float(recent_closes.iloc[-1] / recent_closes.iloc[0] - 1.0)
        if len(recent_closes) > 1 and float(recent_closes.iloc[0]) > 0 else 0.0
    )
    flow_frame = _flow_frame(m, spec)
    recent_taker_delta = (
        float(flow_frame["delta"].astype(float).dropna().tail(8).sum())
        if flow_frame is not None and "delta" in flow_frame else 0.0
    )
    momentum_direction = "bullish" if momentum > 0 else "bearish" if momentum < 0 else "neutral"
    taker_direction = (
        "bullish" if recent_taker_delta > 0 else
        "bearish" if recent_taker_delta < 0 else "neutral"
    )
    recalibration_signal = {
        "bars": 8,
        "momentum_return": momentum,
        "perp_taker_delta": recent_taker_delta,
        "momentum_direction": momentum_direction,
        "perp_taker_direction": taker_direction,
    }

    existing_horizons = {}
    for parent in ("1M", "1w", "1d", "4h", "1h"):
        if parent == horizon:
            continue
        parent_open, _ = window_bounds(parent, now_ms)
        existing = store.qf_horizon_plan(parent, parent_open)
        if existing and (existing.get("payload") or {}).get("available"):
            existing_horizons[parent] = {
                **json_safe_copy(existing["payload"]),
                "plan_status": existing.get("status") or "SCENARIO A ACTIVE",
            }
    rebuilt = build_horizon_bundle(
        m, int(now_ms), daily_plan=daily_plan,
        existing_horizons=existing_horizons, store=store,
        continuation_horizons={horizon},
    )
    replacement = rebuilt.get(horizon) or {}
    if not replacement.get("available"):
        raise RuntimeError(
            f"Could not build the remaining {horizon} forecast: "
            f"{replacement.get('reason') or 'unavailable'}"
        )
    perp_price = _perp_price(m)
    if perp_price is None:
        raise RuntimeError("BTC_USDT perpetual price became unavailable during recalibration.")
    next_count = recalibration_count + 1
    replacement = json_safe_copy(replacement)
    replacement.update({
        "origin": round(perp_price, 2),
        "live_price": round(perp_price, 2),
        "window_open_ms": opened,
        "window_close_ms": closed,
        "version": int(row.get("version") or 0) + 1,
        "manual_admin_recovery": True,
        "plan_status": "RECALIBRATED · SCENARIO A ACTIVE",
        "recalibration_failure_classification": failure_classification,
        "recalibration_signal": recalibration_signal,
        "recalibrated_sigma_multiplier": sigma_multiplier,
        "auto_recovery": {
            "source": "horizon_double",
            "failed_version": int(row.get("version") or 0),
            "recovered_at_ms": int(now_ms),
            "recalibration_count": next_count,
            "max_recalibrations": max_recalibrations,
            "failure_classification": failure_classification,
            "breach_timestamps": outcome.get("breach_timestamps") or {},
            "recent_momentum": momentum,
            "recent_perp_taker_delta": recent_taker_delta,
        },
    })
    violations = validate_ab_contract(
        replacement, allow_admin_recovery=True,
        row_version=int(replacement.get("version") or 0))
    if violations:
        raise RuntimeError(
            f"Refusing manual double-failure recovery: {'; '.join(violations)}")
    return {
        "state": "RECALIBRATED",
        "payload": replacement,
        "version": int(row.get("version") or 0) + 1,
        "recalibration_count": next_count,
        "max_recalibrations": max_recalibrations,
        "failure_classification": failure_classification,
        "mu_recal": sigma_multiplier,
        "recalibration_signal": recalibration_signal,
    }


def projected_candles(sim: dict) -> list[dict]:
    """JSON-safe projected OHLC candles, already computed from all Monte Carlo paths."""
    return [dict(c) for c in (sim or {}).get("projected_candles") or []]
