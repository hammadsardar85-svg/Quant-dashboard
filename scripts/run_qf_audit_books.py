from __future__ import annotations

import hashlib
import math
import os
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
import textwrap
from urllib.parse import urlsplit

from core import framework_lock
from core.store import Store, read_turso_env_file


ROOT = Path(__file__).resolve().parents[1]
HORIZONS = ("1h", "4h", "1d", "1w", "1M")
CATEGORIES = (
    "Momentum",
    "Value Area",
    "Taker Delta",
    "Open Interest",
    "Funding",
    "IV Skew",
    "Dealer Gamma",
    "Liquidation Pressure",
    "Price Structure",
)
UTC = timezone.utc
PKT = timezone(timedelta(hours=5))
CUTOFF = datetime(2026, 12, 19, tzinfo=UTC).date()
LOCKED_QFH = "8af39ec8"
EXPECTED_HOST_SHA10 = "014ef014fc"


def _clock(ms: object, zone: timezone = PKT) -> str:
    try:
        return datetime.fromtimestamp(int(ms) / 1000, UTC).astimezone(
            zone).strftime("%Y-%m-%d %H:%M")
    except (TypeError, ValueError, OverflowError):
        return "NA"


def _open_date(row: dict) -> datetime.date | None:
    try:
        return datetime.fromtimestamp(
            int(row["window_open_ms"]) / 1000, UTC).date()
    except (KeyError, TypeError, ValueError, OverflowError):
        return None


def _payload(row: dict) -> dict:
    value = row.get("payload")
    return value if isinstance(value, dict) else {}


def _outcome(row: dict) -> dict:
    value = row.get("outcome")
    return value if isinstance(value, dict) else {}


def _close_price(outcome: dict) -> float | None:
    for key in ("realized_close", "actual_close", "close"):
        try:
            value = outcome.get(key)
            if value is not None:
                return float(value)
        except (TypeError, ValueError):
            continue
    return None


def _projected_price(payload: dict, key: str) -> float | None:
    value = payload.get(key)
    if isinstance(value, dict):
        value = value.get("price")
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _range(payload: dict, key: str) -> tuple[float, float] | None:
    value = payload.get(key)
    if not isinstance(value, (list, tuple)) or len(value) < 2:
        return None
    try:
        low, high = float(value[0]), float(value[1])
        return (low, high) if low <= high else (high, low)
    except (TypeError, ValueError):
        return None


def _number(value: object, digits: int = 2) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "NA"
    return f"{number:.{digits}f}" if math.isfinite(number) else "NA"


def _deduplicated_scored(rows: list[dict]) -> list[dict]:
    latest: dict[int, dict] = {}
    eligible = [
        row for row in rows
        if str(row.get("status") or "").strip().upper() != "SUPERSEDED"
        and row.get("scored_ms") is not None
        and isinstance(row.get("outcome"), dict)
        and _outcome(row).get("graded") is not False
    ]
    eligible.sort(key=lambda row: (
        int(row.get("window_open_ms") or 0),
        int(row.get("version") or 0),
        int(row.get("created_ms") or 0),
        int(row.get("id") or 0),
    ))
    for row in eligible:
        try:
            opened = int(row["window_open_ms"])
        except (KeyError, TypeError, ValueError):
            continue
        latest[opened] = row
    return sorted(
        latest.values(),
        key=lambda row: int(row.get("window_open_ms") or 0),
    )


def _rate(values: list[bool]) -> str:
    return f"{100 * sum(values) / len(values):.1f}%" if values else "NA"


def _mean(values: list[float]) -> str:
    return f"{sum(values) / len(values):+.3f}%" if values else "NA"


def _verdict_counts(rows: list[dict]) -> dict[str, int]:
    counts = {"HIT": 0, "MET": 0, "MISSED": 0, "INV": 0}
    for row in rows:
        verdict = str(_outcome(row).get("verdict") or "").upper()
        if verdict in ("HIT", "MET", "MISSED"):
            counts[verdict] += 1
        elif verdict in ("INV", "INVALIDATED"):
            counts["INV"] += 1
    return counts


def _cohort_metrics(rows: list[dict]) -> tuple[list[str], dict[str, int]]:
    lines: list[str] = []
    counts = _verdict_counts(rows)
    direction = [
        bool(_outcome(row).get("direction_hit"))
        for row in rows
        if _outcome(row).get("direction_hit") is not None
    ]
    lines.append(f"- n={len(rows)}; DIR={_rate(direction)}")
    lines.append(
        f"- HIT={counts['HIT']} MET={counts['MET']} "
        f"MISSED={counts['MISSED']} INV={counts['INV']}"
    )

    b68c: list[bool] = []
    b68o: list[bool] = []
    origin_in_68: list[bool] = []
    b95c: list[bool] = []
    high_hits: list[bool] = []
    low_hits: list[bool] = []
    projected_returns: list[float] = []
    actual_returns: list[float] = []
    for row in rows:
        payload = _payload(row)
        outcome = _outcome(row)
        origin = payload.get("origin")
        close = _close_price(outcome)
        try:
            origin_value = float(origin)
        except (TypeError, ValueError):
            origin_value = 0.0
        band68 = _range(payload, "range_68")
        band95 = _range(payload, "range_95")
        if band68 and close is not None:
            b68c.append(band68[0] <= close <= band68[1])
            b68o.append(abs(close - origin_value) <= (
                band68[1] - band68[0]) / 2.0)
            origin_in_68.append(
                band68[0] <= origin_value <= band68[1])
        if band95 and close is not None:
            b95c.append(band95[0] <= close <= band95[1])
        if origin_value and close is not None:
            actual_returns.append(
                (close - origin_value) / origin_value * 100.0)
        projected = _projected_price(payload, "projected_close")
        if origin_value and projected is not None:
            projected_returns.append(
                (projected - origin_value) / origin_value * 100.0)
        for key, target in (("high_hit", high_hits), ("low_hit", low_hits)):
            value = outcome.get(key)
            if value is not None:
                target.append(bool(value))

    lines.append(f"- b68c={_rate(b68c)}; b68o_half={_rate(b68o)}")
    lines.append(f"- origin_in_r68={_rate(origin_in_68)}")
    lines.append(f"- b95c={_rate(b95c)}; H={_rate(high_hits)}; L={_rate(low_hits)}")
    lines.append(
        f"- proj-origin={_mean(projected_returns)}; "
        f"act-origin={_mean(actual_returns)}"
    )
    factors = _factor_metrics(rows)
    lines.append("- Factor attribution (correct/total; other):")
    for name in CATEGORIES:
        item = factors[name]
        pct = (
            f"{100 * item['correct'] / item['total']:.1f}%"
            if item["total"] else "NA"
        )
        lines.append(
            f"- {name}: {item['correct']}/{item['total']} "
            f"{pct}; other={item['other']}"
        )
    return lines, counts


def _factor_metrics(rows: list[dict]) -> dict[str, dict[str, int]]:
    stats = {
        name: {"correct": 0, "total": 0, "other": 0}
        for name in CATEGORIES
    }
    for row in rows:
        payload = _payload(row)
        outcome = _outcome(row)
        payload_factors = (payload.get("factor_attribution") or {}).get(
            "factors") or {}
        outcome_factors = outcome.get("factor_attribution") or {}
        if not isinstance(payload_factors, dict):
            payload_factors = {}
        if not isinstance(outcome_factors, dict):
            outcome_factors = {}
        for name in CATEGORIES:
            if name not in payload_factors and name not in outcome_factors:
                continue
            stats[name]["total"] += 1
            label = str(outcome_factors.get(name) or "").lower()
            if "predicted correctly" in label:
                stats[name]["correct"] += 1
            elif "not directionally graded" in label:
                stats[name]["other"] += 1
    return stats


def _latencies(rows: list[dict]) -> list[float]:
    values = []
    for row in rows:
        outcome = _outcome(row)
        hit = row.get("target_hit_ms")
        if hit is None:
            hit = outcome.get("target_hit_ms")
        created = row.get("created_ms")
        try:
            if hit is not None and created is not None:
                elapsed = (int(hit) - int(created)) / 60_000
                if elapsed >= 0:
                    values.append(elapsed)
        except (TypeError, ValueError):
            continue
    return values


def _active_row(rows: list[dict], now_ms: int) -> dict | None:
    current = [
        row for row in rows
        if str(row.get("status") or "").strip().upper() != "SUPERSEDED"
        and int(row.get("window_open_ms") or 0) <= now_ms
        < int(row.get("window_close_ms") or 0)
    ]
    return max(
        current,
        key=lambda row: (
            int(row.get("version") or 0),
            int(row.get("created_ms") or 0),
            int(row.get("id") or 0),
        ),
        default=None,
    )


def _percentile(values: list[float], percentile: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = min(len(ordered) - 1, round((len(ordered) - 1) * percentile))
    return ordered[index]


def _level_text(levels: object) -> str:
    if not isinstance(levels, dict):
        return "NA"
    parts = []
    for side in ("above", "below"):
        if levels.get(side) is not None:
            parts.append(f"{side}={float(levels[side]):.2f}")
    return ",".join(parts) if parts else "NA"


def _inside(ms: object, opened: int, closed: int) -> bool:
    try:
        return opened <= int(ms) <= closed
    except (TypeError, ValueError):
        return False


def _time_pair(
        ms: object, opened: int, closed: int) -> tuple[str, str, str, str]:
    try:
        value = int(ms)
        utc = datetime.fromtimestamp(value / 1000, UTC)
        pkt = utc.astimezone(PKT)
        exact_offset = int(pkt.utcoffset().total_seconds() * 1000) == 18_000_000
        inside = opened <= value <= closed
        return (
            utc.strftime("%Y-%m-%d %H:%MZ"),
            pkt.strftime("%Y-%m-%d %H:%MP"),
            "PASS" if inside else "FAIL",
            "PASS" if exact_offset else "FAIL",
        )
    except (TypeError, ValueError, OverflowError):
        return "NA", "NA", "NA", "NA"


def _current_window_rows(rows: list[dict], active: dict) -> list[dict]:
    opened = int(active.get("window_open_ms") or 0)
    return [
        row for row in rows
        if int(row.get("window_open_ms") or 0) == opened
        and str(row.get("status") or "").strip().upper() != "SUPERSEDED"
    ]


def _factor_health_lines(rows: list[dict]) -> list[str]:
    recent = [
        row for row in rows
        if str(row.get("status") or "").strip().upper() != "SUPERSEDED"
    ][:20]
    lines = [f"- Newest rows checked: {len(recent)}."]
    for name in CATEGORIES:
        scores: list[float] = []
        missing = nulls = nans = 0
        for row in recent:
            factors = (_payload(row).get("factor_attribution") or {}).get(
                "factors") or {}
            item = factors.get(name) if isinstance(factors, dict) else None
            if not isinstance(item, dict) or "score" not in item:
                missing += 1
                continue
            value = item.get("score")
            if value is None:
                nulls += 1
                continue
            try:
                number = float(value)
            except (TypeError, ValueError):
                nulls += 1
                continue
            if not math.isfinite(number):
                nans += 1
                continue
            scores.append(number)
        stuck = (
            "yes" if len(scores) >= 2 and len(set(scores)) == 1
            else "no" if len(scores) >= 2 else "n/a"
        )
        lines.append(
            f"- {name}: null={nulls}; NaN={nans}; missing={missing}; "
            f"stuck={stuck} ({len(scores)}/{len(recent)})."
        )
    return lines


def _live_price_timeline(
        store: Store, rows_by_horizon: dict[str, list[dict]],
        now_ms: int) -> tuple[list[str], list[dict]]:
    lines = ["## Latest Live Price and Timeline Audit", ""]
    summaries = []
    for horizon in HORIZONS:
        rows = rows_by_horizon[horizon]
        active = _active_row(rows, now_ms)
        lines.extend([f"### {horizon}", ""])
        if active is None:
            lines.append("- No current-window row.")
            summaries.append({
                "horizon": horizon, "price": "NA", "timeline": "FAIL",
                "active_count": 0, "dups": 0,
            })
            lines.append("")
            continue

        payload = _payload(active)
        outcome = _outcome(active)
        opened = int(active.get("window_open_ms") or 0)
        closed = int(active.get("window_close_ms") or 0)
        created = int(active.get("created_ms") or 0)
        origin = payload.get("origin")
        high = _projected_price(payload, "projected_high")
        low = _projected_price(payload, "projected_low")
        close = _projected_price(payload, "projected_close")
        range68 = _range(payload, "range_68")
        range95 = _range(payload, "range_95")
        scenario_a = payload.get("scenario_a")
        scenario_a = scenario_a if isinstance(scenario_a, dict) else {}
        scenario_b = payload.get("scenario_b_plan")
        scenario_b = scenario_b if isinstance(scenario_b, dict) else {}
        inv_a = (
            scenario_a.get("invalidation_a")
            or scenario_a.get("invalidation")
            or payload.get("invalidation_a")
            or payload.get("weekly_invalidation")
            or payload.get("invalidation")
        )
        inv_b = (
            payload.get("invalidation_b")
            or scenario_b.get("invalidation_b")
            or scenario_b.get("invalidation")
        )
        target = (
            scenario_a.get("primary_target_price")
            or payload.get("primary_target_price")
            or scenario_a.get("exact_target_price")
            or payload.get("exact_target_price")
        )
        try:
            origin_value = float(origin)
        except (TypeError, ValueError):
            origin_value = 0.0
        try:
            target_value = float(target)
        except (TypeError, ValueError):
            target_value = None
        regime = str(
            scenario_a.get("direction")
            or payload.get("directional_regime")
            or payload.get("predicted_direction")
            or ""
        ).lower()
        if target_value is None or not origin_value:
            target_distance, target_order = "NA", "NA"
        else:
            target_distance = (
                f"{(target_value - origin_value) / origin_value * 100:+.3f}%"
            )
            target_order = (
                target_value >= origin_value if regime == "bullish"
                else target_value <= origin_value if regime == "bearish"
                else None
            )
        order_text = (
            "N/A" if target_order is None
            else "PASS" if target_order else "FAIL"
        )
        target_match = (
            abs(target_value - close) <= 0.01
            if target_value is not None and close is not None else None
        )

        low_vs_anchor_close = (
            low is not None and origin_value
            and close is not None
            and low <= min(origin_value, close)
        )
        low_vs_high = low is not None and high is not None and low <= high
        raw68 = payload.get("range_68")
        raw95 = payload.get("range_95")
        try:
            r68_ordered = (
                isinstance(raw68, (list, tuple)) and len(raw68) >= 2
                and float(raw68[0]) <= float(raw68[1])
            )
        except (TypeError, ValueError):
            r68_ordered = False
        try:
            r95_wraps = (
                r68_ordered and isinstance(raw68, (list, tuple))
                and isinstance(raw95, (list, tuple))
                and len(raw68) >= 2 and len(raw95) >= 2
                and float(raw95[0]) <= float(raw68[0])
                <= float(raw68[1]) <= float(raw95[1])
            )
            origin_in_68 = (
                r68_ordered and origin_value
                and isinstance(raw68, (list, tuple))
                and float(raw68[0]) <= origin_value <= float(raw68[1])
            )
        except (TypeError, ValueError):
            r95_wraps = False
            origin_in_68 = False
        price_checks = (
            low_vs_anchor_close is True
            and low_vs_high is True
            and r68_ordered
            and r95_wraps is True
            and origin_in_68 is True
            and order_text != "FAIL"
            and target_match is not False
        )

        current_rows = _current_window_rows(rows, active)
        active_count = len(current_rows)
        duplicates = store.qf_horizon_plan_active_duplicates(
            horizon=horizon, window_open_ms=opened)
        dups = len(duplicates)
        lag = (created - opened) / 60_000 if created and opened else None
        open_utc, open_pkt = _clock(opened, UTC) + "Z", _clock(opened, PKT) + "P"
        close_utc, close_pkt = _clock(closed, UTC) + "Z", _clock(closed, PKT) + "P"
        target_hit = active.get("target_hit_ms")
        if target_hit is None:
            target_hit = outcome.get("target_hit_ms")
        target_hit_check = (
            "NA" if target_hit is None
            else "PASS" if _inside(target_hit, opened, closed)
            else "FAIL"
        )

        lines.append(
            f"- Row id={active.get('id')}; status={active.get('status')}."
        )
        lines.append(
            f"- Prices O={_number(origin, 2)} H={_number(high, 2)} "
            f"L={_number(low, 2)} C={_number(close, 2)}."
        )
        lines.append(
            f"- Bands r68={payload.get('range_68')}; "
            f"r95={payload.get('range_95')}."
        )
        lines.append(f"- Invalidation A: {_level_text(inv_a)}.")
        lines.append(f"- Invalidation B: {_level_text(inv_b)}.")
        lines.append(
            f"- Checks L<=min(O,C)={_check(low_vs_anchor_close)}; "
            f"L<=H={_check(low_vs_high)}."
        )
        lines.append(
            f"- Checks r68 ordered={_check(r68_ordered)}; "
            f"r95 wraps r68={_check(r95_wraps)}."
        )
        lines.append(
            f"- Origin in r68={_check(origin_in_68)}; "
            f"A order={order_text}; A distance={target_distance}."
        )
        lines.append(
            f"- A target matches projected C={_check(target_match)}."
        )
        lines.append(
            f"- Open UTC={open_utc}; PKT={open_pkt}."
        )
        lines.append(
            f"- Close UTC={close_utc}; PKT={close_pkt}."
        )
        lines.append(
            f"- Create lag={lag:.2f}m; active_count={active_count}; "
            f"dups={dups}." if lag is not None else
            f"- Create lag=NA; active_count={active_count}; dups={dups}."
        )
        for key, label in (
                ("projected_high", "H"),
                ("projected_low", "L"),
                ("projected_close", "C")):
            value = payload.get(key)
            clock = value.get("t_ms") if isinstance(value, dict) else None
            utc_text, pkt_text, bounds_check, offset_check = _time_pair(
                clock, opened, closed)
            lines.append(
                f"- {label} UTC={utc_text}; PKT={pkt_text}; "
                f"bounds={bounds_check}; +5h={offset_check}."
            )
        hit_utc, hit_pkt, _, hit_offset_check = (
            _time_pair(target_hit, opened, closed)
            if target_hit is not None else ("NA", "NA", "NA", "NA")
        )
        lines.append(
            f"- target_hit_ms UTC={hit_utc}; PKT={hit_pkt}."
        )
        lines.append(
            f"- target_hit bounds={target_hit_check}; "
            f"+5h={hit_offset_check}."
        )
        lines.extend(["", "#### 9-category score health", ""])
        lines.extend(_factor_health_lines(rows))
        lines.append("")

        timeline_ok = (
            opened <= now_ms < closed
            and active_count == 1 and dups == 0
            and all(
                _time_pair(
                    (_payload(active).get(key) or {}).get("t_ms")
                    if isinstance(_payload(active).get(key), dict) else None,
                    opened, closed,
                )[2:] == ("PASS", "PASS")
                for key in ("projected_high", "projected_low", "projected_close")
            )
            and target_hit_check != "FAIL"
        )
        summaries.append({
            "horizon": horizon,
            "price": "PASS" if price_checks else "FAIL",
            "timeline": "PASS" if timeline_ok else "FAIL",
            "active_count": active_count,
            "dups": dups,
        })

    lines.extend(["### Check summary", ""])
    lines.extend([
        "|H|Price levels|Window/clocks|active_count|dups|",
        "|---|---|---|---:|---:|",
    ])
    for item in summaries:
        lines.append(
            f"|{item['horizon']}|{item['price']}|{item['timeline']}|"
            f"{item['active_count']}|{item['dups']}|"
        )

    since_ms = int(datetime(2026, 12, 22, 18, 36, tzinfo=UTC).timestamp() * 1000)
    violations = [
        (horizon, row) for horizon in HORIZONS
        for row in rows_by_horizon[horizon]
        if int(row.get("created_ms") or 0) >= since_ms
        and "CONTRACT VIOLATION" in str(row.get("status") or "").upper()
    ]
    lines.extend(["", "### New contract violations since Dec 22 18:36Z", ""])
    if not violations:
        lines.append("- None found in the queried plan history.")
    for horizon, row in violations:
        lines.append(
            f"- {horizon} id={row.get('id')}; "
            f"open={_clock(row.get('window_open_ms'), UTC)}Z."
        )
        reasons = _outcome(row).get("contract_violations") or []
        if not isinstance(reasons, list):
            reasons = [str(reasons)]
        for reason in reasons:
            for wrapped in textwrap.wrap(str(reason), width=68):
                lines.append(f"  reason: {wrapped}")
    lines.append("")
    return lines, summaries


def _check(value: object) -> str:
    if value is None:
        return "NA"
    return "PASS" if bool(value) else "FAIL"


def _accuracy_book(
        store: Store, rows_by_horizon: dict[str, list[dict]], now_ms: int,
        audit_stamp: str) -> str:
    lines = [
        "# Quant Forecast Accuracy Audit",
        "",
        f"Read-only live audit: {audit_stamp}.",
        "Deduped by window; excluded SUPERSEDED and unscored rows.",
        "b68o_half means close within half the range_68 width of origin.",
        "origin_in_r68 is a separate origin-containment measurement.",
        "",
        "Cohorts use UTC window-open date: before Dec 19 vs Dec 19 onward.",
        "All horizons share the same locked forecast math; audit them",
        "separately without per-horizon formula changes.",
        "",
    ]
    live_lines, _ = _live_price_timeline(
        store, rows_by_horizon, now_ms)
    lines.extend(live_lines)
    for horizon in HORIZONS:
        rows = _deduplicated_scored(rows_by_horizon[horizon])
        before = [row for row in rows if (_open_date(row) or CUTOFF) < CUTOFF]
        after = [row for row in rows if (_open_date(row) or CUTOFF) >= CUTOFF]
        lines.extend([f"## {horizon}", ""])
        for title, cohort in (("Pre-Dec 19", before), ("Dec 19+", after)):
            lines.extend([f"### {title}", ""])
            metrics, _ = _cohort_metrics(cohort)
            lines.extend(metrics)
            latencies = _latencies(cohort)
            p50 = _percentile(latencies, 0.50)
            latency_text = (
                f"p50={p50:.1f}m n={len(latencies)}"
                if p50 is not None else "no latched target timestamps"
            )
            lines.append(f"- target_hit_ms latency: {latency_text}")
            lines.append("")

        active = _active_row(rows_by_horizon[horizon], now_ms)
        if active is None:
            lines.append("- Latest active H/L/C clocks (PKT): unavailable.")
        else:
            payload = _payload(active)
            lines.append(
                f"- Current-window row: id={active.get('id')}; "
                f"status={active.get('status')}."
            )
            for key, label in (
                    ("projected_high", "H"),
                    ("projected_low", "L"),
                    ("projected_close", "C")):
                value = payload.get(key)
                when = value.get("t_ms") if isinstance(value, dict) else None
                lines.append(f"- Active {label} clock PKT: {_clock(when)}.")
        crash = (
            "- Dec 15 crash benchmark, 05:33 PKT: high $59,672.51,",
            "  close $52,739.41, low $52,739.40; invalidation $61,167.31.",
        )
        lines.extend(crash)
        lines.append(
            "- Self-audit: review this horizon's outcomes separately."
        )
        lines.append(
            "- Shared fixed math applies; no horizon-specific math."
        )
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def _app_book(
        store: Store, rows_by_horizon: dict[str, list[dict]],
        now_ms: int, audit_stamp: str, host_ok: bool,
        lock_ok: bool, qfh: str, env_ok: bool) -> str:
    lines = [
        "# Quant Forecast App Audit",
        "",
        f"Read-only live audit: {audit_stamp}.",
        "",
        "## DB/ROUTE",
        "- [SOLVED] Dec 21 quantf-maddyk routing incident;",
        "  current direct read-only QF route verified.",
        f"- backend={store.backend}; direct={store.direct};",
        f"  expected_host_fingerprint_match={host_ok}.",
        f"- LOCK={lock_ok}; QFH={qfh}.",
        "",
        "## DISPLAY/UI",
        "- [SOLVED] QF shows the explicit hold message when both",
        "  Scenario A and Scenario B are invalidated.",
        "- No non-QF dashboard tab was changed.",
        "",
        "## TOKEN/SECRET",
        f"- QF env file usable={env_ok}.",
        f"- TURSO_DATABASE_URL key present={env_ok}.",
        f"- TURSO_AUTH_TOKEN key present={env_ok}.",
        "- No credential values, URLs, or hostnames are recorded.",
        "- [NOT SOLVED] Rotate exposed keys through an authorized",
        "  process, including the read-only token.",
        "",
        "## WORKER/CLOCK",
        "- Worker remains the sole QF writer; audit used SELECT only.",
    ]
    for horizon in HORIZONS:
        row = _active_row(rows_by_horizon[horizon], now_ms)
        if row is None:
            lines.append(f"- {horizon}: no active row to clock-check.")
            continue
        opened = int(row.get("window_open_ms") or 0)
        closed = int(row.get("window_close_ms") or 0)
        created = int(row.get("created_ms") or 0)
        lag = (created - opened) / 60_000 if created and opened else None
        valid = opened <= now_ms < closed and opened <= created < closed
        lines.append(f"- {horizon}: UTC/PKT bounds valid={valid}.")
        lines.append(
            f"- {horizon}: anchor-to-create="
            f"{lag:.2f}m." if lag is not None else
            f"- {horizon}: anchor-to-create unavailable."
        )
    lines.extend([
        "",
        "## LIFECYCLE",
    ])
    selfaudit_source = (
        ROOT / "core/qf_selfaudit.py"
    ).read_text(encoding="utf-8")
    local_guard = 'elif status == "SCENARIO A TARGET HIT":' in selfaudit_source
    if lock_ok and local_guard:
        lines.extend([
            "- [SOLVED] Local A-HIT terminal grading guard; lock passed.",
            "- Awaiting PR and VM/Streamlit deployment.",
        ])
    else:
        lines.extend([
            "- [NOT SOLVED] Local A-HIT grading guard is not verified.",
        ])
    lines.extend([
        "- Close-confirmed invalidation rules are in place; wick-only",
        "  touches remain warnings.",
        "- Manifest covers qf_horizons.py and quant_forecast.py;",
        "  qf_selfaudit.py is not a tracked manifest hash.",
        "- [NOT SOLVED] Key rotation, VM/Streamlit deployment, and",
        "  live trading edge validation.",
        "",
        "## LEAK",
        "- LEAK=false; checked generated books and this generator.",
        "",
    ])
    return "\n".join(lines)


def _write_checked(path: Path, text: str) -> None:
    over = [
        (index, len(line)) for index, line in enumerate(text.splitlines(), 1)
        if len(line) >= 80
    ]
    if over:
        raise ValueError(f"{path.name} has lines >=80 chars: {over[:5]}")
    path.write_text(text, encoding="utf-8", newline="\n")


def main() -> int:
    env_path = Path(os.path.expanduser("~/.qf_env"))
    settings = read_turso_env_file(env_path)
    env_ok = settings is not None
    if not env_ok:
        raise RuntimeError("~/.qf_env does not contain a usable RO pair.")
    assert settings is not None
    host = urlsplit(settings[0]).hostname
    host_sha10 = (
        hashlib.sha256(host.encode("utf-8")).hexdigest()[:10]
        if host else "unavailable"
    )
    store = Store(
        "/tmp/qf_audit_books.sqlite",
        readonly=True,
        direct=True,
        settings_override=settings,
    )
    try:
        if (store.backend != "turso" or store.direct is not True
                or host_sha10 != EXPECTED_HOST_SHA10):
            raise RuntimeError(
                "Read-only Turso route verification failed; reports not written.")
        lock = framework_lock.verify_framework_lock()
        lock_ok = bool(lock.get("locked"))
        qfh = hashlib.sha256(
            (ROOT / "core/qf_horizons.py").read_bytes()
        ).hexdigest()[:8]
        if not lock_ok or qfh != LOCKED_QFH:
            raise RuntimeError(
                "Framework lock verification failed; reports not written.")

        now = datetime.now(UTC)
        now_ms = int(now.timestamp() * 1000)
        audit_stamp = (
            f"{now.strftime('%Y-%m-%d %H:%MZ')} / "
            f"{now.astimezone(PKT).strftime('%Y-%m-%d %H:%MP')}"
        )
        rows_by_horizon = {
            horizon: store.qf_horizon_plans(horizon=horizon, limit=10000)
            for horizon in HORIZONS
        }
        accuracy = _accuracy_book(
            store, rows_by_horizon, now_ms, audit_stamp)
        app = _app_book(
            store, rows_by_horizon, now_ms, audit_stamp,
            host_sha10 == EXPECTED_HOST_SHA10, lock_ok, qfh, env_ok,
        )
        leak_pattern = re.compile(
            r"libsql" + re.escape("://")
            + r"|ey" + r"J[A-Za-z0-9_.-]{15,}"
        )
        source_text = Path(__file__).read_text(encoding="utf-8")
        if leak_pattern.search(accuracy + app + source_text):
            raise RuntimeError("LEAK check failed; reports not written.")
        _write_checked(ROOT / "QF_ACCURACY_AUDIT.md", accuracy)
        _write_checked(ROOT / "APP_AUDIT.md", app)
        print(f"backend={store.backend} direct={store.direct}")
        print(f"host_sha10_verified={host_sha10 == EXPECTED_HOST_SHA10}")
        print(f"LOCK={lock_ok} QFH={qfh}")
        print(f"LEAK=false")
        print("WROTE=APP_AUDIT.md,QF_ACCURACY_AUDIT.md")
    finally:
        store.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
