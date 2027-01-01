import json
from pathlib import Path
import runpy

import pandas as pd

from core import qf_horizons, qf_invalidation, qf_policy


ROOT = Path(__file__).resolve().parents[1]


def test_audit_only_policy_leaves_frozen_calibration_unchanged():
    from core import qf_audit_team, qf_selfaudit
    from core.store import Store

    assert qf_policy.AUTO_CALIBRATION_ENABLED is False
    assert qf_policy.RECTIFICATION_APPLY_MODE == "audit_only"
    assert qf_policy.LEGACY_SIGMA_CALIBRATION_APPLY is False
    assert qf_policy.MAGNITUDE_SCALER_APPLY is False

    store = Store(":memory:")
    frozen = {"Momentum": 1.17}
    store.put_qf_calibration_state(
        "1h", frozen, 1.12, -0.03, 123, "frozen fixture",
        velocity_elasticity=1.08)
    before = store.qf_calibration_state("1h")
    audit = qf_audit_team.rectify(
        store, "1h", {"factor_attribution": {"factors": {}}},
        {"actual_direction": "BULLISH", "close": 101.0,
         "actual_high": 102.0, "actual_low": 99.0},
        "HIT", 456)
    assert audit["proposed_rectification"]["applied"] is False
    assert "factor_multipliers" not in audit
    assert store.qf_calibration_state("1h") == before

    qf_selfaudit.recompute_qf_calibration_state(store, now_ms=789)
    assert store.qf_calibration_state("1h") == before
    store.close()


def test_shared_invalidation_ignores_single_wicks_and_unclosed_candles():
    rows = pd.DataFrame({
        "timestamp": [0, qf_invalidation.HOUR_MS],
        "open": [100.0, 100.0],
        "high": [101.0, 101.0],
        "low": [94.0, 94.0],
        "close": [100.0, 90.0],
    })
    result = qf_invalidation.evaluate(
        "4h", {"below": 95.0}, {"1h": rows},
        start_ms=0, now_ms=qf_invalidation.HOUR_MS + 1)
    assert result["breached"] is False
    assert result["wick_touched"] is True
    assert result["close_ms"] is None

    closed_pair = pd.DataFrame({
        "timestamp": [0, qf_invalidation.HOUR_MS],
        "open": [100.0, 94.0],
        "high": [101.0, 95.0],
        "low": [94.0, 93.0],
        "close": [94.0, 94.0],
    })
    confirmed = qf_invalidation.evaluate(
        "4h", {"below": 95.0}, {"1h": closed_pair},
        start_ms=0, now_ms=2 * qf_invalidation.HOUR_MS)
    assert confirmed["breached"] is True
    assert confirmed["basis"] == "2 hourly closes in a row"
    assert confirmed["close_ms"] == 2 * qf_invalidation.HOUR_MS
    assert confirmed["close"] == 94.0


def test_early_version_zero_plans_include_the_opening_invalidation_close():
    from core import qf_selfaudit

    cases = (
        ("1h", "1h", qf_invalidation.HOUR_MS),
        ("4h", "4h", 4 * qf_invalidation.HOUR_MS),
        ("1w", "1d", 24 * qf_invalidation.HOUR_MS),
    )
    for horizon, timeframe, bar_ms in cases:
        opened = (4 * qf_invalidation.DAY_MS
                  if horizon == "1w" else 0)
        row = {
            "version": 0,
            "window_open_ms": opened,
            "created_ms": opened + 3_000,
        }
        assert qf_selfaudit._effective_observation_start(
            row["window_open_ms"], row["created_ms"]) == opened

        candle = pd.DataFrame({
            "timestamp": [opened],
            "open": [100.0],
            "high": [101.0],
            "low": [90.0],
            "close": [90.0],
        })
        result = qf_invalidation.evaluate(
            horizon, {"below": 95.0}, {timeframe: candle},
            start_ms=qf_selfaudit._effective_observation_start(
                row["window_open_ms"], row["created_ms"]),
            now_ms=opened + bar_ms, end_ms=opened + bar_ms)
        assert result["breached"] is True


def test_late_plan_ignores_precreation_invalidation_candle():
    from core import qf_selfaudit

    opened = 0
    created = opened + 120_000
    frame = pd.DataFrame({
        "timestamp": [opened, opened + qf_invalidation.HOUR_MS],
        "open": [100.0, 90.0],
        "high": [101.0, 101.0],
        "low": [89.0, 99.0],
        "close": [90.0, 100.0],
    })
    old = qf_invalidation.evaluate(
        "1h", {"below": 95.0}, {"1h": frame},
        start_ms=opened, now_ms=2 * qf_invalidation.HOUR_MS,
        end_ms=2 * qf_invalidation.HOUR_MS)
    new_start = qf_selfaudit._effective_observation_start(opened, created)
    new = qf_invalidation.evaluate(
        "1h", {"below": 95.0}, {"1h": frame},
        start_ms=new_start, now_ms=2 * qf_invalidation.HOUR_MS,
        end_ms=2 * qf_invalidation.HOUR_MS)

    assert new_start == created
    assert old["breached"] is True
    assert new["breached"] is False


def test_scenario_b_invalidation_starts_at_scenario_a_breach():
    from core import qf_selfaudit

    opened = 0
    created = opened + 3_000
    a_breach_ms = 2 * qf_invalidation.HOUR_MS
    frame = pd.DataFrame({
        "timestamp": [
            opened, opened + qf_invalidation.HOUR_MS,
            a_breach_ms, a_breach_ms + qf_invalidation.HOUR_MS,
        ],
        "open": [100.0, 110.0, 110.0, 100.0],
        "high": [111.0, 111.0, 101.0, 101.0],
        "low": [99.0, 109.0, 99.0, 99.0],
        "close": [110.0, 110.0, 100.0, 100.0],
    })
    start = max(
        qf_selfaudit._effective_observation_start(opened, created),
        a_breach_ms)
    pre_breach = qf_invalidation.evaluate(
        "4h", {"above": 105.0}, {"1h": frame},
        start_ms=opened, now_ms=4 * qf_invalidation.HOUR_MS,
        end_ms=4 * qf_invalidation.HOUR_MS)
    scenario_b = qf_invalidation.evaluate(
        "4h", {"above": 105.0}, {"1h": frame},
        start_ms=start, now_ms=4 * qf_invalidation.HOUR_MS,
        end_ms=4 * qf_invalidation.HOUR_MS)

    assert pre_breach["breached"] is True
    assert scenario_b["breached"] is False


def test_horizon_grader_counts_early_version_zero_opening_close():
    from core import qf_selfaudit

    opened = 0
    hour = qf_invalidation.HOUR_MS
    quarter_hour = 15 * 60_000
    actual_15m = pd.DataFrame({
        "timestamp": [opened + index * quarter_hour for index in range(16)],
        "open": [100.0] * 16,
        "high": [101.0] * 16,
        "low": [99.0] * 16,
        "close": [100.0] * 16,
    })
    hourly = pd.DataFrame({
        "timestamp": [opened + index * hour for index in range(4)],
        "open": [100.0] * 4,
        "high": [101.0] * 4,
        "low": [99.0] * 4,
        "close": [100.0] * 4,
    })
    four_hour = pd.DataFrame({
        "timestamp": [opened],
        "open": [100.0],
        "high": [101.0],
        "low": [90.0],
        "close": [90.0],
    })
    payload = {
        "origin": 100.0,
        "directional_regime": "neutral",
        "projected_high": {"price": 110.0},
        "projected_low": {"price": 90.0},
        "range_68": [90.0, 110.0],
        "invalidation_a": {"below": 95.0},
    }

    outcome = qf_selfaudit.grade_horizon_forecast({
        "horizon": "4h",
        "window_open_ms": opened,
        "window_close_ms": opened + 4 * hour,
        "created_ms": opened + 3_000,
        "version": 0,
        "payload": payload,
    }, {"15m": actual_15m, "1h": hourly, "4h": four_hour})

    assert outcome is not None
    assert outcome["invalidation_a_breached"] is True
    assert outcome["invalidation_held"] is False


def test_monitor_observes_opening_wick_for_early_plan(monkeypatch):
    from types import SimpleNamespace

    from core import qf_horizons, qf_selfaudit

    opened = 0
    hour = qf_invalidation.HOUR_MS
    row = {
        "id": 1, "horizon": "4h", "window_open_ms": opened,
        "window_close_ms": 4 * hour, "created_ms": opened + 3_000,
        "version": 0, "status": "SCENARIO A ACTIVE", "outcome": {},
        "payload": {
            "origin": 100.0, "directional_regime": "bullish",
            "invalidation_a": {"below": 95.0},
            "primary_target_price": 200.0, "exact_target_price": 200.0,
        },
    }
    candles = pd.DataFrame({
        "timestamp": [opened, opened + hour],
        "open": [100.0, 100.0],
        "high": [101.0, 101.0],
        "low": [90.0, 99.0],
        "close": [100.0, 100.0],
    })
    market = SimpleNamespace(spot=SimpleNamespace(
        last=100.0, frames={"1h": candles}))

    class Store:
        def __init__(self):
            self.updates = []

        def update_qf_horizon_plan(self, _row_id, status, _now_ms, updates,
                                   **_kwargs):
            self.updates.append(updates)
            row["status"] = status
            row["outcome"].update(updates)

        def qf_horizon_plan(self, _horizon, _opened):
            return row

    store = Store()
    starts = []

    def evaluate(_horizon, _levels, _frames, start_ms, _now_ms, _end_ms):
        starts.append(start_ms)
        return {"breached": False, "wick_touched": True}

    monkeypatch.setattr(qf_horizons, "has_perp_market_data", lambda _m: True)
    monkeypatch.setattr(qf_horizons, "sanitize_spot_tick", lambda m, _now: m)
    monkeypatch.setattr(qf_selfaudit, "ensure_horizon_plan",
                        lambda *_args, **_kwargs: row)
    monkeypatch.setattr(qf_invalidation, "evaluate", evaluate)

    qf_selfaudit.monitor_horizon_plan(
        store, market, "4h", 2 * hour)

    assert starts == [opened]
    assert store.updates[0]["scenario_a_wick_warning_ms"] == hour


def test_monitor_scenario_b_breach_search_starts_at_a_breach(monkeypatch):
    from types import SimpleNamespace

    from core import qf_horizons, qf_selfaudit

    opened = 0
    hour = qf_invalidation.HOUR_MS
    a_breach_ms = 2 * hour
    row = {
        "id": 2, "horizon": "4h", "window_open_ms": opened,
        "window_close_ms": 5 * hour, "created_ms": opened + 3_000,
        "version": 0, "status": "SCENARIO B ACTIVE",
        "outcome": {"scenario_b_activated_ms": a_breach_ms},
        "payload": {
            "origin": 100.0, "directional_regime": "bearish",
            "invalidation_a": {"below": 95.0},
            "invalidation_b": {"above": 105.0},
        },
    }
    candles = pd.DataFrame({
        "timestamp": [opened + index * hour for index in range(4)],
        "open": [100.0, 110.0, 100.0, 100.0],
        "high": [111.0, 111.0, 101.0, 101.0],
        "low": [99.0, 109.0, 99.0, 99.0],
        "close": [110.0, 110.0, 100.0, 100.0],
    })
    market = SimpleNamespace(spot=SimpleNamespace(
        last=100.0, frames={"1h": candles}))
    starts = []

    def evaluate(_horizon, _levels, _frames, start_ms, _now_ms, _end_ms):
        starts.append(start_ms)
        return {"breached": False, "wick_touched": False}

    monkeypatch.setattr(qf_horizons, "has_perp_market_data", lambda _m: True)
    monkeypatch.setattr(qf_horizons, "sanitize_spot_tick", lambda m, _now: m)
    monkeypatch.setattr(qf_selfaudit, "ensure_horizon_plan",
                        lambda *_args, **_kwargs: row)
    monkeypatch.setattr(qf_selfaudit, "_queue_scenario_b_activation_alert",
                        lambda *_args, **_kwargs: None)
    monkeypatch.setattr(qf_invalidation, "evaluate", evaluate)

    qf_selfaudit.monitor_horizon_plan(
        object(), market, "4h", 4 * hour)

    assert starts == [a_breach_ms]


def test_all_horizon_scores_are_unclamped_and_independent():
    market_factory = runpy.run_path(str(ROOT / "tests" / "test_qf_horizons.py"))["_market"]
    market = market_factory()
    now_ms = 1_700_100_000_000
    parent = {"available": True, "directional_regime": "bearish",
              "net_drift": -0.8, "gamma_scale": 0.88,
              "gamma_regime": "negative", "velocity_ratio": 99.0}
    for horizon in ("1h", "4h", "1d", "1w", "1M"):
        ordinary = qf_horizons.build_horizon(horizon, market, now_ms)
        with_parent = qf_horizons.build_horizon(
            horizon, market, now_ms,
            higher_tf_context={"1d": parent, "1w": parent, "1M": parent,
                               "4h": parent})
        attribution = with_parent["factor_attribution"]
        assert attribution["raw_net_score"] == attribution["locked_net_score"]
        assert attribution["lock_action"] == "disabled"
        assert with_parent["net_drift"] == ordinary["net_drift"]
        assert with_parent["projected_close"] == ordinary["projected_close"]


def test_gamma_regime_follows_signed_gex_and_zero_gamma_side(monkeypatch):
    from core.indicators import gamma

    monkeypatch.setattr(
        gamma, "chain_rows",
        lambda *_args, **_kwargs: [
            {"strike": 100.0, "kind": "C", "expiry": "01JAN26"}])

    def profile_at(spot):
        def signed_gex(_rows, price):
            net = price - 100.0
            return net, {110.0: 1.0}, {90.0: 1.0}

        monkeypatch.setattr(gamma, "_gex", signed_gex)
        return gamma.profile([], spot, 0)

    positive = profile_at(110.0)
    negative = profile_at(90.0)
    assert positive.net_gex_usd > 0 and positive.regime == "positive"
    assert positive.spot > positive.zero_gamma
    assert negative.net_gex_usd < 0 and negative.regime == "negative"
    assert negative.spot < negative.zero_gamma


def test_scenario_b_active_view_has_no_scenario_a_levels_or_text():
    sim = {
        "horizon": "4h", "origin": 100.0,
        "scenario_a": {"direction": "BULLISH", "exact_target_price": 150.0,
                       "invalidation": {"below": 80.0}},
        "projected_high": {"price": 160.0},
        "projected_low": {"price": 70.0},
        "invalidation": {"below": 80.0},
        "scenario_b_plan": {
            "direction": "BEARISH", "target": {"price": 90.0},
            "expected_close": 92.0, "invalidation_b": {"above": 110.0},
        },
    }
    qf_horizons.apply_active_scenario(sim, "SCENARIO B ACTIVE")
    view = sim["active_scenario_view"]
    encoded = json.dumps(view)
    assert view["target"]["price"] == 90.0
    assert view["invalidation"] == {"above": 110.0}
    assert view["projected_high"]["price"] < 160.0
    assert view["projected_low"]["price"] > 70.0
    assert "A-only" not in encoded
    directive = "\n".join(sim["three_line_directive"])
    assert "$150" not in directive
    assert "Scenario A" not in directive
    assert view["higher_tf_bridge"] == {}


def test_memory_and_framework_lock_hashes_are_valid():
    memory = (ROOT / "MEMORY.md").read_text(encoding="utf-8")
    assert "Target Accuracy Benchmarks (Frozen-Math Build)" in memory
    assert "write_lag_ms < 10000" in memory
    manifest = json.loads((ROOT / "core/framework_lock.json").read_text(encoding="utf-8"))
    assert set(manifest["files"]) == {
        "core/qf_horizons.py", "core/quant_forecast.py"}
    from core.framework_lock import verify_framework_lock

    assert verify_framework_lock()["locked"] is True
