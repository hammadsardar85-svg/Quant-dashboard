from scripts.repair_audit_ledger import _metric_rows, _reconcile_outcome, _repair_rows


def test_reconcile_outcome_corrects_direction_invalidation_target_and_error():
    payload = {
        "origin": 100.0,
        "directional_regime": "bullish",
        "exact_target_price": 110.0,
        "projected_close": {"price": 108.0},
        "projected_high": {"price": 111.0},
        "projected_low": {"price": 95.0},
        "invalidation": {"below": 98.0},
    }
    original = {
        "actual_high": 111.0, "actual_low": 97.0, "actual_close": 99.0,
        "direction_hit": True, "invalidation_held": True,
        "target_hit": False, "verdict": "MET",
    }

    fixed = _reconcile_outcome(payload, original)

    assert fixed["direction_hit"] is False
    assert fixed["invalidation_held"] is True
    assert fixed["invalidation_a_breached"] is False
    assert fixed["invalidation_wick_touched"] is True
    assert fixed["target_hit"] is True
    assert fixed["avg_price_error_usd"] == -11.0
    assert fixed["avg_price_error_pct"] == round(-11 / 108 * 100, 4)
    assert fixed["verdict"] == "HIT"
    metrics = _metric_rows([], {"1w": [{
        "window_open_ms": 1_700_000_000_000, "scored_ms": 1_700_000_100_000,
        "status": "GRADED", "outcome": fixed,
    }]}, 1_700_000_200_000)
    assert metrics["1w"]["all-time"]["invalidation_pct"] == 0.0


def test_repair_is_idempotent_and_persists_horizon_selfaudit():
    from core.store import Store

    store = Store(":memory:")
    payload = {
        "origin": 100.0, "directional_regime": "bullish",
        "exact_target_price": 110.0, "projected_close": {"price": 108.0},
        "projected_high": {"price": 111.0}, "projected_low": {"price": 95.0},
        "invalidation": {"below": 98.0},
    }
    opened, closed = 1_700_000_000_000, 1_700_000_100_000
    plan_id = store.put_qf_horizon_plan(
        "4h", opened, closed, opened, 0, payload, status="SUPERSEDED")
    store.update_qf_horizon_plan(plan_id, "SUPERSEDED", closed, {
        "actual_high": 111.0, "actual_low": 97.0, "actual_close": 99.0,
        "direction_hit": True, "invalidation_held": True,
        "target_hit": False, "verdict": "MET",
    }, score=True)
    rows = store.qf_horizon_plans("4h", 10)

    first = _repair_rows(
        store, [], {"4h": rows, "1h": [], "1d": [], "1w": [], "1M": []},
        None, True, closed + 1)
    repaired = store.qf_horizon_plan("4h", opened)
    second = _repair_rows(
        store, [], {"4h": [repaired], "1h": [], "1d": [], "1w": [], "1M": []},
        None, True, closed + 2)

    assert first["horizon_plans"] == 1
    assert repaired["status"] == "SUPERSEDED"
    assert repaired["outcome"]["target_hit"] is True
    assert repaired["outcome"]["invalidation_held"] is True
    assert repaired["outcome"]["invalidation_a_breached"] is False
    assert repaired["outcome"]["verdict"] == "HIT"
    assert second["horizon_plans"] == 0
    assert second["selfaudits"] == 0
    store.close()


def test_repair_rescores_already_scored_target_hit_as_a_win():
    from core.store import Store

    store = Store(":memory:")
    opened, closed = 1_700_000_000_000, 1_700_000_100_000
    plan_id = store.put_qf_horizon_plan(
        "1w", opened, closed, opened, 0,
        {
            "origin": 100.0, "directional_regime": "bullish",
            "exact_target_price": 110.0, "projected_close": {"price": 108.0},
            "projected_high": {"price": 111.0}, "projected_low": {"price": 95.0},
            "invalidation": {"below": 90.0},
        },
        status="SCENARIO A TARGET HIT",
    )
    store.update_qf_horizon_plan(
        plan_id, "SCENARIO A TARGET HIT", closed,
        {
            "actual_high": 111.0, "actual_low": 94.0, "actual_close": 109.0,
            "projected_high": 111.0, "projected_low": 95.0,
            "direction_hit": False, "invalidation_held": True,
            "target_hit": True, "verdict": "MISSED", "call_hit": False,
        },
        score=True, target_hit_ms=closed - 1_000,
    )
    horizon_rows = {
        horizon: store.qf_horizon_plans(horizon, 10)
        for horizon in ("1h", "4h", "1d", "1w", "1M")
    }

    counts = _repair_rows(
        store, [], horizon_rows, None, True, closed + 1)
    repaired = store.qf_horizon_plan("1w", opened)
    metrics = _metric_rows(
        [], {horizon: store.qf_horizon_plans(horizon, 10)
             for horizon in ("1h", "4h", "1d", "1w", "1M")},
        closed + 1,
    )

    assert counts["horizon_rows_evaluated"] == 1
    assert counts["horizon_plans"] == 1
    assert repaired["outcome"]["target_hit"] is True
    assert repaired["outcome"]["verdict"] == "HIT"
    assert repaired["outcome"]["call_hit"] is True
    assert repaired["outcome"]["scenario_a_hit"] is True
    assert repaired["outcome"]["status"] == "SCENARIO A TARGET HIT"
    assert repaired["outcome"]["direction_hit"] is True
    assert repaired["target_hit_ms"] == closed - 1_000
    assert metrics["1w"]["all-time"]["wins"] == 1
    assert metrics["1w"]["all-time"]["misses"] == 0
    store.close()


def test_repair_deduplicates_open_active_versions_without_changing_audit_data():
    from core.store import Store

    store = Store(":memory:")
    opened, now_ms, closed = 1_700_000_000_000, 1_700_000_001_000, 1_700_000_100_000
    old_id = store.put_qf_horizon_plan(
        "1w", opened, closed, opened, 0, {"origin": 100.0}, status="ACTIVE")
    store.update_qf_horizon_plan(
        old_id, "ACTIVE", opened + 1,
        {"target_hit": True, "verdict": "MISSED"},
        target_hit_ms=opened + 2,
    )
    newest_id = store._conn.execute(
        "INSERT INTO qf_horizon_plans "
        "(horizon, window_open_ms, window_close_ms, created_ms, version, status, payload) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        ("1w", opened, closed, opened + 3, 1, "SCENARIO A ACTIVE",
         '{"origin":110.0}'),
    ).lastrowid
    store._conn.commit()
    horizon_rows = {
        horizon: store.qf_horizon_plans(horizon, 10)
        for horizon in ("1h", "4h", "1d", "1w", "1M")
    }

    dry_run = _repair_rows(store, [], horizon_rows, None, False, now_ms)
    assert dry_run["duplicate_active_plans"] == 1
    assert store.qf_horizon_plan("1w", opened)["version"] == 1
    assert next(row for row in store.qf_horizon_plans("1w", 10)
                if row["id"] == old_id)["status"] == "ACTIVE"

    applied = _repair_rows(store, [], horizon_rows, None, True, now_ms)
    versions = store.qf_horizon_plans("1w", 10)
    old = next(row for row in versions if row["id"] == old_id)
    newest = next(row for row in versions if row["id"] == newest_id)

    assert applied["duplicate_active_plans"] == 1
    assert old["status"] == "SUPERSEDED"
    assert old["target_hit_ms"] == opened + 2
    assert old["outcome"] == {"target_hit": True, "verdict": "MISSED"}
    assert newest["status"] == "SCENARIO A ACTIVE"
    store.close()


def test_metric_report_covers_three_periods_and_unscored_rows():
    rows = [{
        "day_ms": 1_700_000_000_000, "created_ms": 1_700_000_000_000,
        "status": "GRADED", "scored_ms": 1_700_000_100_000,
        "outcome": {"verdict": "MET", "avg_price_error_usd": 12.0,
                    "avg_price_error_pct": 0.1},
    }]
    metrics = _metric_rows(rows, {}, 1_700_000_200_000)

    assert list(metrics["day_plans"]) == ["10d", "30d", "all-time"]
    assert metrics["day_plans"]["all-time"]["wins"] == 1
    assert metrics["day_plans"]["all-time"]["avg_error_usd"] == 12.0
    assert metrics["day_plans"]["10d"]["total"] == 1
