"""Deribit public options book -> max pain, put/call ratios, ATM IV, IV skew."""
from __future__ import annotations

import logging
import time
from collections import defaultdict
from datetime import datetime

import httpx

from core.config import SYMBOLS
from core.data.types import OptionsSnapshot

log = logging.getLogger(__name__)
BASE = "https://www.deribit.com/api/v2/public"
OPTIONS_TIMEOUT = httpx.Timeout(4.0, connect=2.0)
_last_good_deribit: OptionsSnapshot | None = None


def reset_options_cache() -> None:
    global _last_good_deribit
    _last_good_deribit = None


def _good_gamma_snapshot(snapshot: OptionsSnapshot) -> bool:
    gamma = snapshot.gamma or {}
    return bool(snapshot.available and gamma.get("available"))


def _last_good_or_unavailable(reason: str) -> OptionsSnapshot:
    if _last_good_deribit is None:
        return OptionsSnapshot(
            available=False,
            source="deribit,okx",
            error=reason,
            gamma={"available": False, "regime": "unknown", "note": reason},
        )
    snapshot = _last_good_deribit.model_copy(deep=True)
    snapshot.error = f"{reason}; serving last good Deribit options snapshot"
    return snapshot


def parse_instrument(name: str) -> tuple[str, float, str]:
    # BTC-25SEP26-105000-C
    _, exp, strike, kind = name.split("-")
    expiry = datetime.strptime(exp, "%d%b%y").date().isoformat()
    return expiry, float(strike), kind


def compute_max_pain(rows: list[dict]) -> float:
    strikes = sorted({r["strike"] for r in rows})
    best, best_pain = strikes[0], float("inf")
    for k in strikes:
        pain = 0.0
        for r in rows:
            if r["kind"] == "C":
                pain += r["oi"] * max(0.0, k - r["strike"])
            else:
                pain += r["oi"] * max(0.0, r["strike"] - k)
        if pain < best_pain:
            best, best_pain = k, pain
    return best


def parse_book_summary(payload: dict) -> OptionsSnapshot:
    items = payload["result"]
    by_exp: dict[str, list[dict]] = defaultdict(list)
    underlying = None
    call_oi = put_oi = call_vol = put_vol = 0.0
    for it in items:
        expiry, strike, kind = parse_instrument(it["instrument_name"])
        oi = float(it.get("open_interest") or 0.0)
        row = {"strike": strike, "kind": kind, "oi": oi, "iv": it.get("mark_iv"), "vol_usd": float(it.get("volume_usd") or 0.0)}
        by_exp[expiry].append(row)
        if underlying is None and it.get("underlying_price"):
            underlying = float(it["underlying_price"])
        if kind == "C":
            call_oi += oi
            call_vol += row["vol_usd"]
        else:
            put_oi += oi
            put_vol += row["vol_usd"]

    expiries = []
    for expiry, rows in sorted(by_exp.items()):
        c = sum(r["oi"] for r in rows if r["kind"] == "C")
        p = sum(r["oi"] for r in rows if r["kind"] == "P")
        if c + p < 50:  # ignore illiquid expiries
            continue
        expiries.append({"expiry": expiry, "max_pain": compute_max_pain(rows), "call_oi": c, "put_oi": p})

    # primary expiry = largest total OI (usually the quarterly)
    primary = max(expiries, key=lambda e: e["call_oi"] + e["put_oi"]) if expiries else None
    iv_atm = iv_skew = None
    if primary and underlying:
        rows = by_exp[primary["expiry"]]
        with_iv = [r for r in rows if r["iv"]]
        if with_iv:
            atm = min(with_iv, key=lambda r: abs(r["strike"] - underlying))
            atm_rows = [r for r in with_iv if r["strike"] == atm["strike"]]
            iv_atm = sum(r["iv"] for r in atm_rows) / len(atm_rows)
            otm_puts = [r["iv"] for r in with_iv if r["kind"] == "P" and 0.85 * underlying <= r["strike"] <= 0.95 * underlying]
            otm_calls = [r["iv"] for r in with_iv if r["kind"] == "C" and 1.05 * underlying <= r["strike"] <= 1.15 * underlying]
            if otm_puts and otm_calls:
                iv_skew = sum(otm_puts) / len(otm_puts) - sum(otm_calls) / len(otm_calls)

    return OptionsSnapshot(
        gamma=gamma_regime(payload),
        gamma_by_desk=gamma_by_desk(payload),
        source="deribit",
        underlying_price=underlying,
        max_pain=primary["max_pain"] if primary else None,
        max_pain_expiry=primary["expiry"] if primary else None,
        put_call_oi_ratio=(put_oi / call_oi) if call_oi else None,
        put_call_volume_ratio=(put_vol / call_vol) if call_vol else None,
        iv_atm=iv_atm,
        iv_skew=iv_skew,
        total_call_oi=call_oi,
        total_put_oi=put_oi,
        expiries=expiries,
    )


def gamma_regime(payload: dict) -> dict:
    """The dealer gamma regime, timed from the moment Deribit quoted the chain (its own usOut, in
    microseconds) and priced at the index the options settle against. A failure here is reported in the
    result and never takes max pain or the ratios down with it."""
    return _gamma(payload, desks=False)


def gamma_by_desk(payload: dict) -> dict:
    """The same regime per desk, each built from only the expiries inside that desk's window."""
    return _gamma(payload, desks=True)


def _gamma(payload: dict, desks: bool) -> dict:
    from core.indicators.gamma import desk_profiles, profile
    try:
        items = payload["result"]
        spot = next((float(it["estimated_delivery_price"]) for it in items if it.get("estimated_delivery_price")), None)
        now_ms = int(payload["usOut"]) // 1000 if payload.get("usOut") else int(time.time() * 1000)
        return desk_profiles(items, spot, now_ms) if desks else profile(items, spot, now_ms).to_state()
    except Exception as e:  # noqa: BLE001 - the regime is an addition, the rest of the book must survive it
        log.error("gamma profile failed: %s", e)
        failed = {"available": False, "regime": "unknown", "note": f"gamma profile failed: {e}"}
        return {} if desks else failed


async def fetch_options(client: httpx.AsyncClient) -> OptionsSnapshot:
    global _last_good_deribit
    try:
        r = await client.get(f"{BASE}/get_book_summary_by_currency",
                             params={"currency": SYMBOLS["deribit"], "kind": "option"},
                             timeout=OPTIONS_TIMEOUT)
        r.raise_for_status()
        payload = r.json()
        if not isinstance(payload, dict) or not isinstance(payload.get("result"), list) or not payload["result"]:
            raise ValueError("Deribit returned an empty options chain")
        snapshot = parse_book_summary(payload)
        if _good_gamma_snapshot(snapshot):
            _last_good_deribit = snapshot.model_copy(deep=True)
            return snapshot
        primary_reason = "Deribit returned an incomplete gamma profile"
    except Exception as primary_error:  # noqa: BLE001 - provider boundary
        primary_reason = _error_text(primary_error)
        log.warning("deribit options unavailable; trying OKX: %s", primary_reason)

    from core.data import blocklist
    if blocklist.blocked("okx_options"):
        fallback_reason = blocklist.skipped("okx_options")
        return _last_good_or_unavailable(
            f"deribit: {primary_reason}; {fallback_reason}")

    from core.data.okx_options import fetch_okx_options
    try:
        fallback = await fetch_okx_options(client)
        if fallback.available and (
            (fallback.gamma or {}).get("available") or _last_good_deribit is None):
            fallback.error = f"Deribit failed ({primary_reason}); OKX succeeded"
            return fallback
        fallback_reason = fallback.error or "no usable option inputs"
    except Exception as e:  # noqa: BLE001 - provider boundary
        fallback_reason = _error_text(e)

    reason = f"deribit: {primary_reason}; okx: {fallback_reason}"
    log.error("options unavailable from all providers: %s", reason)
    return _last_good_or_unavailable(reason)


def _error_text(error: Exception) -> str:
    detail = str(error).strip()
    return f"{type(error).__name__}: {detail}" if detail else type(error).__name__
