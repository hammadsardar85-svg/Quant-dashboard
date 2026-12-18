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
    assert "$150" not in directive and "$80" not in directive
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
