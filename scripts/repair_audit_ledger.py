#!/usr/bin/env python3
"""Audit and repair persisted Quant Forecast and Papu scoring ledgers."""
from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

HORIZONS = ("1h", "4h", "1d", "1w", "1M")
PERIODS = (("10d", 10), ("30d", 30), ("all-time", None))
ACTIVE_HORIZON_STATUSES = {
    "ACTIVE", "ON-TRACK", "SCENARIO A ACTIVE", "SCENARIO B ACTIVE",
}


def _float(value) -> float | None:
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return result if math.isfinite(result) else None


def _int(value, default: int = 0) -> int:
    parsed = _float(value)
    return int(parsed) if parsed is not None else default


def _value(mapping: dict, *names: str):
    for name in names:
        value = mapping.get(name)
        if value is not None:
            return value
    return None


def _dict(value) -> dict:
    return value if isinstance(value, dict) else {}


def _price(mapping: dict, key: str) -> float | None:
    value = mapping.get(key)
    if isinstance(value, dict):
        value = value.get("price")
    return _float(value)


def _invalidation(*values) -> dict[str, float]:
    result = {}
    for candidate in values:
        for side, value in _dict(candidate).items():
            if side in ("below", "above"):
                parsed = _float(value)
                if parsed is not None:
                    result[side] = parsed
    return result


def _origin(payload: dict, outcome: dict) -> float | None:
    baseline = _dict(payload.get("initial_audit_baseline"))
    return _float(_value(outcome, "origin") or
                  _value(baseline, "origin") or payload.get("origin"))


def _target(payload: dict, outcome: dict) -> float | None:
    exact = _value(outcome, "exact_target_price", "locked_exact_target")
    if exact is None:
        exact = payload.get("exact_target_price")
    if exact is None:
        close = payload.get("projected_close")
        exact = close.get("price") if isinstance(close, dict) else close
    return _float(exact)


def _outcome_is_win(outcome: dict) -> bool:
    return bool(
        outcome.get("target_hit") or outcome.get("target_hit_ms")
        or outcome.get("exact_target_touch_ms") or outcome.get("scenario_a_hit")
        or outcome.get("call_hit") or outcome.get("scenario_a_right")
        or outcome.get("verdict") in ("HIT", "MET")
    )


def _reconcile_outcome(payload: dict, outcome: dict) -> dict | None:
    """Correct contradictions only when the stored outcome has actual realized values."""
    payload, outcome = _dict(payload), _dict(outcome)
    if not isinstance(outcome, dict):
        return None
    actual_close = _float(_value(outcome, "actual_close", "realized_close", "close"))
    high = _float(_value(outcome, "actual_high", "realized_high", "high"))
    low = _float(_value(outcome, "actual_low", "realized_low", "low"))
    origin = _origin(payload, outcome)
    if actual_close is None or high is None or low is None or origin is None or low > high:
        return None

    fixed = dict(outcome)
    predicted = str(_value(outcome, "predicted_direction", "predicted_bias") or
                    payload.get("directional_regime") or payload.get("regime") or "").lower()
    neutral = predicted in ("neutral", "range", "range-bound", "sideways")
    drift = _float(payload.get("net_drift"))
    if not neutral and drift is not None and abs(drift) < 0.05:
        neutral = True
    if neutral:
        range68 = payload.get("range_68") or ()
        projected_high = _price(payload, "projected_high")
        projected_low = _price(payload, "projected_low")
        if isinstance(range68, (list, tuple)) and len(range68) >= 2:
            projected_low = _float(range68[0]) if projected_low is None else projected_low
            projected_high = _float(range68[1]) if projected_high is None else projected_high
        direction_hit = bool(
            projected_low is not None and projected_high is not None
            and projected_low <= actual_close <= projected_high)
        actual_direction = "RANGE"
    else:
        actual_direction = "BULLISH" if actual_close > origin else (
            "BEARISH" if actual_close < origin else "RANGE")
        predicted_direction = {
            "UP": "BULLISH", "DOWN": "BEARISH",
        }.get(predicted.upper(), predicted.upper())
        direction_hit = predicted_direction == actual_direction
    fixed["actual_direction"] = actual_direction
    fixed["direction_hit"] = bool(direction_hit)

    invalidation = _invalidation(
        payload.get("weekly_invalidation"), payload.get("invalidation_a"),
        payload.get("invalidation"))
    invalidation_a_breached = bool(
        invalidation.get("below") is not None
        and actual_close <= float(invalidation["below"])
        or invalidation.get("above") is not None
        and actual_close >= float(invalidation["above"])
    )
    invalidation_wick_touched = bool(
        invalidation.get("below") is not None
        and low <= float(invalidation["below"])
        or invalidation.get("above") is not None
        and high >= float(invalidation["above"])
    )
    invalidation_held = not invalidation_a_breached
    fixed["invalidation_held"] = bool(invalidation_held)
    fixed["invalidation_a_breached"] = invalidation_a_breached
    fixed["invalidation_wick_touched"] = invalidation_wick_touched

    target = _target(payload, outcome)
    target_hit = bool(outcome.get("target_hit") or outcome.get("target_hit_ms")
                      or outcome.get("exact_target_touch_ms")
                      or outcome.get("scenario_a_hit"))
    if target is not None:
        target_high = target >= origin
        target_hit = target_hit or (high >= target if target_high else low <= target)
        close_reference = payload.get("projected_close")
        if isinstance(close_reference, dict):
            close_reference = close_reference.get("price")
        close_reference = _float(close_reference)
        fixed["exact_target_price"] = target
        fixed["avg_price_error_usd"] = round(actual_close - target, 2)
        fixed["avg_price_error_pct"] = (
            round((actual_close - target) / close_reference * 100.0, 4)
            if close_reference not in (None, 0) else None)
    fixed["target_hit"] = bool(target_hit)
    fixed["graded"] = True
    fixed["audit_valid"] = True

    projected_high = _price(payload, "projected_high")
    projected_low = _price(payload, "projected_low")
    projected_close = payload.get("projected_close")
    if isinstance(projected_close, dict):
        projected_close = projected_close.get("price")
    projected_close = _float(projected_close)
    if projected_high and projected_low:
        fixed["high_hit"] = (
            abs(high - projected_high) / projected_high <= 0.005)
        fixed["low_hit"] = abs(low - projected_low) / projected_low <= 0.005
    issues = []
    if not direction_hit:
        issues.append("direction_miss")
    if fixed.get("high_hit") is False:
        issues.append("high_miss")
    if fixed.get("low_hit") is False:
        issues.append("low_miss")
    if not invalidation_held:
        issues.append("invalidation_breach")
    if fixed.get("sequence_evaluated") and not fixed.get("sequence_hit"):
        issues.append("sequence_miss")
    if fixed.get("volatility_tier_hit") is False:
        issues.append("volatility_tier_miss")
    if target_hit and invalidation_held:
        fixed["scenario_a_hit"] = True
        fixed["call_hit"] = True
        fixed["verdict"] = "HIT"
        fixed["status"] = "SCENARIO A TARGET HIT"
    else:
        fixed["call_hit"] = not issues
        fixed["verdict"] = (
            "INVALIDATED" if not invalidation_held or outcome.get("double_invalidated")
            else "MET" if not issues else "MISSED"
        )
    if projected_close not in (None, 0):
        fixed["close_error_usd"] = round(actual_close - projected_close, 2)
        fixed["close_error_pct"] = round(
            (actual_close - projected_close) / projected_close * 100.0, 4)
    return fixed


def _reconcile_day_outcome(payload: dict, outcome: dict) -> dict | None:
    payload, outcome = _dict(payload), _dict(outcome)
    if not isinstance(outcome, dict):
        return None
    actual_high = _float(_value(outcome, "actual_high", "high"))
    actual_low = _float(_value(outcome, "actual_low", "low"))
    actual_close = _float(_value(outcome, "actual_close", "close"))
    origin = _float(payload.get("origin"))
    projected_high = _price(payload, "projected_high")
    projected_low = _price(payload, "projected_low")
    if None in (actual_high, actual_low, actual_close, origin,
                projected_high, projected_low) or actual_low > actual_high \
            or projected_low >= projected_high:
        return None
    from core.quant_forecast import HIGH_LOW_TOL

    fixed = dict(outcome)
    regime = str(payload.get("regime") or outcome.get("regime") or "neutral").lower()
    invalidated = bool(outcome.get("invalidated"))
    direction_hit = (
        actual_close > origin if regime == "bullish" else
        actual_close < origin if regime == "bearish" else
        not invalidated
    )
    tolerance = HIGH_LOW_TOL * (projected_high - projected_low)
    high_hit = abs(actual_high - projected_high) <= tolerance
    low_hit = abs(actual_low - projected_low) <= tolerance
    fixed.update({
        "regime": regime,
        "direction_hit": bool(direction_hit),
        "high_hit": bool(high_hit),
        "low_hit": bool(low_hit),
        "scenario_a_right": bool(direction_hit and not invalidated),
        "audit_valid": True,
    })
    return fixed


def _anomalies(rows: list[dict], dataset: str, now_ms: int) -> list[dict]:
    found = []
    for row in rows:
        payload = _dict(row.get("payload"))
        outcome = _dict(row.get("outcome"))
        status = str(row.get("status") or "").upper()
        row_id = row.get("id")
        horizon = row.get("horizon") or "day_plans"
        opened = _int(row.get("window_open_ms") or row.get("day_ms"))
        closed = _int(row.get("window_close_ms") or row.get("end_ms"))
        def add(reason):
            found.append({
                "dataset": dataset, "horizon": horizon, "id": row_id,
                "window_open_ms": opened, "status": status, "reason": reason,
            })

        target_hit = bool(row.get("target_hit_ms") or outcome.get("target_hit")
                          or outcome.get("target_hit_ms")
                          or outcome.get("exact_target_touch_ms")
                          or outcome.get("scenario_a_hit"))
        if status == "SUPERSEDED" and target_hit:
            add("SUPERSEDED row has an intrawindow target hit")
        if closed and closed <= now_ms and (not outcome or row.get("scored_ms") is None):
            add("closed window has a missing outcome or score timestamp")
        origin = _origin(payload, outcome)
        actual_close = _float(_value(outcome, "actual_close", "realized_close", "close"))
        predicted = str(_value(outcome, "predicted_direction", "predicted_bias") or
                        payload.get("directional_regime") or payload.get("regime") or "").upper()
        if origin is not None and actual_close is not None and predicted in (
                "BULLISH", "BEARISH", "UP", "DOWN"):
            actual_direction = ("BULLISH" if actual_close > origin else
                                "BEARISH" if actual_close < origin else "RANGE")
            correct = predicted in (actual_direction, "UP" if actual_direction == "BULLISH"
                                    else "DOWN" if actual_direction == "BEARISH" else "RANGE")
            if outcome.get("direction_hit") is not None and bool(outcome["direction_hit"]) != correct:
                add("direction_hit contradicts actual_close - origin")

        actual_high = _float(_value(outcome, "actual_high", "realized_high", "high"))
        actual_low = _float(_value(outcome, "actual_low", "realized_low", "low"))
        invalidation = _invalidation(
            payload.get("weekly_invalidation"), payload.get("invalidation_a"),
            payload.get("invalidation"), outcome.get("invalidation"))
        if actual_high is not None and actual_low is not None and invalidation:
            wick_touched = (
                invalidation.get("below") is not None
                and actual_low <= float(invalidation["below"])
                or invalidation.get("above") is not None
                and actual_high >= float(invalidation["above"])
            )
            actual_close = _float(_value(outcome, "actual_close", "realized_close", "close"))
            hard_breached = actual_close is not None and (
                invalidation.get("below") is not None
                and actual_close <= float(invalidation["below"])
                or invalidation.get("above") is not None
                and actual_close >= float(invalidation["above"])
            )
            if (actual_close is not None
                    and outcome.get("invalidation_held") is not None
                    and bool(outcome["invalidation_held"]) == hard_breached):
                add("invalidation_held contradicts hard-close invalidation")
            if (outcome.get("invalidation_wick_touched") is not None
                    and bool(outcome["invalidation_wick_touched"]) != wick_touched):
                add("invalidation_wick_touched contradicts intrawindow high/low")
        attribution = _dict(payload.get("factor_attribution"))
        score = _float(attribution.get("net_score", payload.get("net_drift")))
        regime = str(attribution.get("regime") or "").lower()
        if score is not None:
            expected = "bullish" if score > 0 else "bearish" if score < 0 else "neutral"
            if regime and regime != expected:
                add("factor_attribution.regime sign mismatch")
    return found


def _metric_rows(day_rows: list[dict], horizon_rows: dict[str, list[dict]],
                 now_ms: int) -> dict[str, dict[str, dict]]:
    datasets = {"day_plans": day_rows, **horizon_rows}
    result = {}
    for dataset, rows in datasets.items():
        result[dataset] = {}
        for label, days in PERIODS:
            cutoff = now_ms - days * 86_400_000 if days is not None else None
            filtered = [
                row for row in rows
                if cutoff is None
                or _int(row.get("window_open_ms") or row.get("day_ms") or
                        row.get("created_ms")) >= cutoff
            ]
            scored = [row for row in filtered
                      if row.get("scored_ms") is not None
                      and isinstance(row.get("outcome"), dict)]
            wins = sum(
                bool(row.get("target_hit_ms")
                     or _outcome_is_win(_dict(row.get("outcome"))))
                for row in scored
            )
            misses = len(scored) - wins
            invalidated = sum(
                bool(_dict(row.get("outcome")).get("invalidation_a_breached"))
                for row in scored
            )
            price_errors = []
            percent_errors = []
            for row in scored:
                outcome = _dict(row.get("outcome"))
                payload = _dict(row.get("payload"))
                usd = _float(outcome.get("avg_price_error_usd"))
                pct = _float(outcome.get("avg_price_error_pct"))
                if usd is None:
                    actual = _float(_value(outcome, "actual_close", "realized_close", "close"))
                    target = _target(payload, outcome)
                    if actual is not None and target is not None:
                        usd = actual - target
                        projected = payload.get("projected_close")
                        if isinstance(projected, dict):
                            projected = projected.get("price")
                        projected = _float(projected)
                        if projected not in (None, 0):
                            pct = (actual - target) / projected * 100.0
                if usd is not None:
                    price_errors.append(abs(usd))
                if pct is not None:
                    percent_errors.append(abs(pct))
            statuses = [str(row.get("status") or "").upper() for row in filtered]
            result[dataset][label] = {
                "total": len(filtered),
                "active": sum(status in ("ACTIVE", "ON-TRACK", "SCENARIO A ACTIVE",
                                         "SCENARIO B ACTIVE") for status in statuses),
                "superseded": sum(status == "SUPERSEDED" for status in statuses),
                "target_hit": sum("TARGET HIT" in status or status == "TARGET HIT"
                                  for status in statuses),
                "invalidated": sum("INVALIDAT" in status for status in statuses),
                "wins": wins, "misses": misses,
                "hit_pct": wins / len(scored) * 100 if scored else None,
                "miss_pct": misses / len(scored) * 100 if scored else None,
                "invalidation_pct": invalidated / len(scored) * 100 if scored else None,
                "avg_error_usd": sum(price_errors) / len(price_errors) if price_errors else None,
                "avg_error_pct": sum(percent_errors) / len(percent_errors)
                if percent_errors else None,
            }
    return result


def _print_metrics(title: str, metrics: dict[str, dict[str, dict]]) -> None:
    print(f"\n## {title}\n")
    print("| Ledger | Period | Rows | Active | Superseded | Target hit | Invalidated | Wins | Misses | Hit % | Miss % | Invalid. % | Avg abs. error $ | Avg abs. error % |")
    print("|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for dataset, periods in metrics.items():
        for label, row in periods.items():
            def f(key, suffix=""):
                value = row.get(key)
                return "—" if value is None else f"{value:.2f}{suffix}" if isinstance(value, float) else str(value)
            print("| " + " | ".join((
                dataset, label, f("total"), f("active"), f("superseded"),
                f("target_hit"), f("invalidated"), f("wins"), f("misses"),
                f("hit_pct", "%"), f("miss_pct", "%"), f("invalidation_pct", "%"),
                f("avg_error_usd"), f("avg_error_pct", "%"),
            )) + " |")


def _repair_rows(store, day_rows: list[dict],
                 horizon_rows: dict[str, list[dict]], papu_memory,
                 apply: bool, now_ms: int) -> dict[str, int]:
    counts = {
        "day_plans": 0, "horizon_plans": 0, "selfaudits": 0,
        "papu_calls": 0, "papu_lessons": 0, "unrepairable_rows": 0,
        "horizon_rows_evaluated": 0, "duplicate_active_plans": 0,
    }
    for row in day_rows:
        payload, original = _dict(row.get("payload")), _dict(row.get("outcome"))
        corrected = _reconcile_day_outcome(payload, original)
        if corrected is None or corrected == original:
            if 0 < _int(row.get("end_ms")) <= now_ms and corrected is None:
                counts["unrepairable_rows"] += 1
            continue
        counts["day_plans"] += 1
        if apply:
            store.repair_qf_plan_audit(
                int(row["id"]), corrected, int(row.get("scored_ms") or now_ms))
    for horizon, rows in horizon_rows.items():
        existing_audits = {}
        if store is not None:
            existing_audits = {
                (int(audit.get("window_open_ms") or 0),
                 int(audit.get("version") or 0)): audit
                for audit in store.qf_selfaudits(horizon=horizon, limit=1_000_000)
                if audit.get("source") == "horizon"
            }
        for row in rows:
            closed_ms = _int(row.get("window_close_ms"))
            if closed_ms <= 0 or closed_ms > now_ms:
                continue
            payload, original = _dict(row.get("payload")), _dict(row.get("outcome"))
            corrected = _reconcile_outcome(payload, original)
            if corrected is None:
                counts["unrepairable_rows"] += 1
                continue
            counts["horizon_rows_evaluated"] += 1
            target_hit_ms = row.get("target_hit_ms") or corrected.get("target_hit_ms")
            if target_hit_ms is not None:
                corrected["target_hit"] = True
                corrected["target_hit_ms"] = target_hit_ms
            if corrected != original or target_hit_ms != row.get("target_hit_ms"):
                counts["horizon_plans"] += 1
                if apply:
                    prior_status = str(row.get("status") or "").upper()
                    repaired_status = (
                        "SUPERSEDED" if prior_status == "SUPERSEDED"
                        else str(corrected.get("status") or row.get("status") or "CLOSED")
                    )
                    store.update_qf_horizon_plan(
                        row["id"], repaired_status, now_ms,
                        corrected, score=(
                            row.get("scored_ms") is None
                            and bool(corrected.get("graded"))),
                        target_hit_ms=target_hit_ms)
            if row.get("scored_ms") is not None:
                lesson = str(corrected.get("lesson") or corrected.get("root_cause") or
                             "Reconciled scored horizon outcome")
                key = (int(row["window_open_ms"]), int(row.get("version") or 0))
                audit = existing_audits.get(key)
                if audit is not None and audit.get("outcome") != corrected:
                    if apply:
                        changed = store.repair_qf_selfaudit(
                            "horizon", horizon, key[0], key[1], corrected, lesson)
                        counts["selfaudits"] += int(changed)
                    else:
                        counts["selfaudits"] += 1
                elif audit is None:
                    if apply:
                        inserted = store.put_qf_selfaudit(
                            "horizon", horizon, int(row["window_open_ms"]),
                            int(row.get("version") or 0),
                            int(row.get("created_ms") or now_ms), corrected, lesson)
                        counts["selfaudits"] += int(inserted)
                        if inserted:
                            existing_audits[key] = {
                                "outcome": corrected, "source": "horizon"}
                    else:
                        counts["selfaudits"] += 1
    active_by_window = {}
    for horizon, rows in horizon_rows.items():
        for row in rows:
            opened = _int(row.get("window_open_ms"))
            closed = _int(row.get("window_close_ms"))
            status = str(row.get("status") or "").upper()
            if (opened <= now_ms < closed and status in ACTIVE_HORIZON_STATUSES):
                active_by_window.setdefault((horizon, opened), []).append(row)
    for (horizon, opened), active_rows in active_by_window.items():
        if len(active_rows) < 2:
            continue
        max_version = max(_int(row.get("version")) for row in active_rows)
        older_rows = [
            row for row in active_rows if _int(row.get("version")) < max_version
        ]
        if not older_rows:
            continue
        counts["duplicate_active_plans"] += len(older_rows)
        if apply and store is not None:
            store.supersede_qf_horizon_plan_versions(
                horizon, opened, max_version)
    if papu_memory is not None:
        with papu_memory._lock:
            calls = papu_memory._rows(papu_memory._conn.execute(
                "SELECT id,status,outcome_json FROM papu_calls"))
            valid_miss_calls = set()
            for call in calls:
                status = str(call.get("status") or "").upper()
                raw = call.get("outcome_json")
                try:
                    outcome = json.loads(raw) if raw else None
                except (TypeError, ValueError):
                    outcome = None
                if papu_memory._valid_graded_outcome(status, raw):
                    if status == "GRADED_MISSED" and outcome.get("invalidation_held") is True:
                        valid_miss_calls.add(call["id"])
                    if outcome.get("audit_valid") is not True:
                        outcome["audit_valid"] = True
                        counts["papu_calls"] += 1
                        if apply:
                            papu_memory._conn.execute(
                                "UPDATE papu_calls SET outcome_json=? WHERE id=?",
                                (papu_memory._json(outcome), call["id"]))
                elif status in ("GRADED_MET", "GRADED_MISSED"):
                    if status != "GRADED_INVALID" or outcome is None or outcome.get("audit_valid") is not False:
                        invalid_outcome = dict(outcome) if isinstance(outcome, dict) else {}
                        invalid_outcome["audit_valid"] = False
                        counts["papu_calls"] += 1
                        if apply:
                            papu_memory._conn.execute(
                                "UPDATE papu_calls SET status='GRADED_INVALID',outcome_json=? WHERE id=?",
                                (papu_memory._json(invalid_outcome), call["id"]))
            lessons = papu_memory._rows(papu_memory._conn.execute(
                "SELECT id,call_id FROM papu_lessons"))
            stale_lessons = [
                lesson for lesson in lessons
                if lesson.get("call_id") not in valid_miss_calls
            ]
            counts["papu_lessons"] = len(stale_lessons)
            if apply:
                papu_memory._conn.executemany(
                    "DELETE FROM papu_lessons WHERE id=?",
                    [(lesson["id"],) for lesson in stale_lessons])
                papu_memory._conn.commit()
                if counts["papu_calls"]:
                    papu_memory._conn.commit()
    if apply and store is not None:
        from core.qf_selfaudit import recompute_qf_calibration_state
        recompute_qf_calibration_state(store, now_ms)
    return counts


def _load_stores():
    import core.store as core_store
    from papu import memory as papu_module

    core_store._load_local_env()
    try:
        import streamlit as st
        secrets = dict(st.secrets)
    except Exception:
        secrets = {}
    for key, value in core_store.find_turso(secrets).items():
        os.environ.setdefault(key, value)
    core_url_ready = bool(core_store.turso_settings())
    core_path = Path(core_store.default_path())
    papu_settings = papu_module.resolve_turso_settings(secrets)
    papu_path = papu_module._default_path()

    store = None
    papu = None
    errors = []
    if core_url_ready or core_path.is_file():
        existed = core_path.is_file()
        try:
            candidate = core_store.Store()
            if core_url_ready and candidate.backend != "turso" and not existed:
                candidate.close()
                errors.append("Core Turso connection failed; refusing its empty SQLite fallback.")
            else:
                store = candidate
        except Exception as exc:
            errors.append(f"Core store: {type(exc).__name__}: {exc}")
    if papu_settings or papu_path.is_file():
        try:
            papu = papu_module.PapuMemory()
        except Exception as exc:
            errors.append(f"Papu store: {type(exc).__name__}: {exc}")
    missing = []
    if not core_url_ready:
        missing.extend(key for key in core_store.TURSO_KEYS if not os.environ.get(key, "").strip())
    if not papu_settings:
        shared_ready = bool(core_store.turso_settings())
        if not shared_ready:
            missing.extend(("PAPU_TURSO_DATABASE_URL or TURSO_DATABASE_URL",
                            "PAPU_TURSO_AUTH_TOKEN or TURSO_AUTH_TOKEN"))
    return store, papu, list(dict.fromkeys(missing)), errors


def main(argv: list[str] | None = None) -> int:
    from core.framework_lock import require_unlocked, verify_framework_lock

    verify_framework_lock(ROOT)
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true", help="report proposed repairs without writing")
    mode.add_argument("--apply", action="store_true", help="apply repairs and recompute calibration")
    args = parser.parse_args(argv)
    if args.apply:
        require_unlocked("Audit ledger repair", ROOT)
    now_ms = time.time_ns() // 1_000_000
    store = papu = None
    store, papu, missing, errors = _load_stores()
    for error in errors:
        print(f"Store unavailable: {error}")
    if store is None and papu is None:
        print("No audit database connection is available.")
        if missing:
            print("Missing credential key names (values intentionally not displayed):")
            for key in missing:
                print(f"- {key}")
        print("Checked default SQLite files: data/trap_intel.sqlite and papu_memory/papu.sqlite.")
        return 2

    day_rows = store.qf_plans(limit=1_000_000) if store is not None else []
    horizon_rows = {
        horizon: store.qf_horizon_plans(horizon=horizon, limit=1_000_000)
        for horizon in HORIZONS
    } if store is not None else {horizon: [] for horizon in HORIZONS}
    before = _metric_rows(day_rows, horizon_rows, now_ms)
    _print_metrics("BEFORE-FIX", before)
    anomalies = []
    if store is not None:
        anomalies.extend(_anomalies(day_rows, "day_plans", now_ms))
        for horizon, rows in horizon_rows.items():
            anomalies.extend(_anomalies(rows, horizon, now_ms))
        print("\n## BEFORE-FIX scoring anomalies\n")
        print(json.dumps(anomalies, indent=2, default=str) if anomalies else "None found.")
        print("\n## Current qf_calibration_state\n")
        for horizon in HORIZONS:
            print(json.dumps({"horizon": horizon,
                              "state": store.qf_calibration_state(horizon)}, default=str))
    if papu is not None:
        print("\n## Recent Papu audit rows\n")
        print("papu_calls:", json.dumps(papu.calls(limit=50), indent=2, default=str))
        print("papu_lessons:", json.dumps(papu.lessons(limit=50), indent=2, default=str))

    changes = _repair_rows(
        store, day_rows, horizon_rows, papu, args.apply, now_ms)
    print(f"\n{'Applied' if args.apply else 'Would apply'} repairs: "
          + json.dumps(changes, sort_keys=True))
    if args.apply:
        if store is not None:
            day_rows = store.qf_plans(limit=1_000_000)
            horizon_rows = {
                horizon: store.qf_horizon_plans(horizon=horizon, limit=1_000_000)
                for horizon in HORIZONS
            }
        after = _metric_rows(day_rows, horizon_rows, now_ms)
        _print_metrics("AFTER-FIX", after)
        print("\n## BEFORE vs AFTER ledger metrics\n")
        for dataset in before:
            print(f"### {dataset}")
            print("| Period | Before rows | After rows | Before hit % | After hit % | Before misses | After misses |")
            print("|---|---:|---:|---:|---:|---:|---:|")
            for label, _ in PERIODS:
                old, new = before[dataset][label], after[dataset][label]
                def fmt(value):
                    return "—" if value is None else f"{value:.2f}" if isinstance(value, float) else str(value)
                print(f"| {label} | {old['total']} | {new['total']} | "
                      f"{fmt(old['hit_pct'])} | {fmt(new['hit_pct'])} | "
                      f"{old['misses']} | {new['misses']} |")
    else:
        print("Dry run: no ledger or calibration rows were changed.")
    if missing:
        print("\nMissing optional live credential key names (values intentionally not displayed):")
        for key in missing:
            print(f"- {key}")
    if papu is not None:
        papu.close()
    if store is not None:
        store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
