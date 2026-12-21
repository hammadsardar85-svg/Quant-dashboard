from types import SimpleNamespace as NS

import pytest

from core import store as store_module
from core.store import (
    QF_TURSO_KEYS, Store, _TursoConnection, normalize_turso_settings,
    qf_turso_connection_metadata, qf_turso_route_warning, read_turso_env_file,
    resolve_qf_turso_settings,
    turso_settings_fingerprint,
)


def test_turso_store_cache_identity_changes_with_database_or_token():
    first = ("libsql://db-one", "token-one")
    assert turso_settings_fingerprint(first) == turso_settings_fingerprint(first)
    assert turso_settings_fingerprint(first) != turso_settings_fingerprint(
        ("libsql://db-two", "token-one"))
    assert turso_settings_fingerprint(first) != turso_settings_fingerprint(
        ("libsql://db-one", "token-two"))
    assert turso_settings_fingerprint(None) == "sqlite"
    assert "token-one" not in turso_settings_fingerprint(first)


def test_mapping_turso_settings_normalize_to_tuple_and_fingerprint_by_values():
    settings = normalize_turso_settings({
        "TURSO_DATABASE_URL": "libsql://db-one",
        "TURSO_AUTH_TOKEN": "token-one",
    })
    assert settings == ("libsql://db-one", "token-one")
    assert turso_settings_fingerprint(settings) != turso_settings_fingerprint(
        ("libsql://db-two", "token-one"))
    assert turso_settings_fingerprint(settings) != turso_settings_fingerprint(
        ("libsql://db-one", "token-two"))
    assert normalize_turso_settings(None) is None


def test_qf_turso_settings_resolve_dedicated_environment_and_ignore_shared(monkeypatch):
    monkeypatch.setenv(QF_TURSO_KEYS[0], "qf-url")
    monkeypatch.setenv(QF_TURSO_KEYS[1], "qf-token")
    monkeypatch.setenv("TURSO_DATABASE_URL", "dashboard-url")
    monkeypatch.setenv("TURSO_AUTH_TOKEN", "dashboard-token")

    assert resolve_qf_turso_settings() == ("qf-url", "qf-token")


def test_qf_turso_settings_resolve_workspace_env_and_streamlit_secrets(
    tmp_path, monkeypatch,
):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "QF_TURSO_DATABASE_URL=qf-workspace-url\n"
        "QF_TURSO_AUTH_TOKEN=qf-workspace-token\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(store_module, "_LOCAL_ENV_PATH", env_file)
    for key in (*QF_TURSO_KEYS, "TURSO_DATABASE_URL", "TURSO_AUTH_TOKEN"):
        monkeypatch.delenv(key, raising=False)

    assert resolve_qf_turso_settings() == (
        "qf-workspace-url", "qf-workspace-token")

    monkeypatch.setattr(store_module, "_LOCAL_ENV_PATH", tmp_path / "missing.env")
    for key in QF_TURSO_KEYS:
        monkeypatch.delenv(key, raising=False)
    assert resolve_qf_turso_settings({
        QF_TURSO_KEYS[0]: "qf-secret-url",
        "section": {QF_TURSO_KEYS[1]: "qf-secret-token"},
    }) == ("qf-secret-url", "qf-secret-token")


def test_qf_connection_metadata_contains_only_source_and_host_fingerprint():
    metadata = qf_turso_connection_metadata(
        ("libsql://qf-test-host.invalid/db", "dummy-token"),
        "QF_TURSO_*",
    )
    assert metadata == {
        "source": "QF_TURSO_*",
        "host_sha10": "5ccaaec8e2",
    }
    assert "host" not in metadata


@pytest.mark.parametrize(
    ("metadata", "expected"),
    [
        ({"source": "QF_TURSO_*", "host_sha10": "fe585cafc1"},
         "retired_database"),
        ({"source": "shared TURSO_* fallback", "host_sha10": "other"},
         "shared_fallback"),
        ({"source": "QF_TURSO_*", "host_sha10": "014ef014fc"}, None),
    ],
)
def test_qf_route_warning_flags_retired_and_shared_routes(metadata, expected):
    assert qf_turso_route_warning(metadata) == expected


def test_read_turso_env_file_parses_only_private_exported_credentials(tmp_path):
    assert read_turso_env_file(tmp_path / "missing.qf_env") is None
    env_file = tmp_path / ".qf_env"
    env_file.write_text(
        "export TURSO_DATABASE_URL='libsql://db.example'\n"
        "export TURSO_AUTH_TOKEN='not-a-real-token'\n"
        "echo ignored\n",
        encoding="utf-8",
    )
    env_file.chmod(0o600)

    assert read_turso_env_file(env_file) == (
        "libsql://db.example", "not-a-real-token")

    env_file.chmod(0o644)
    with pytest.raises(PermissionError):
        read_turso_env_file(env_file)


def test_readonly_direct_store_accepts_explicit_turso_settings(tmp_path, monkeypatch):
    seen = []

    class Connection:
        def close(self):
            pass

    def connect(*args, **kwargs):
        seen.append((args, kwargs))
        return Connection()

    monkeypatch.setattr(store_module, "libsql", NS(connect=connect))
    store = Store(
        tmp_path / "readonly.sqlite",
        readonly=True,
        direct=True,
        settings_override=("libsql://db.example", "not-a-real-token"),
    )
    try:
        assert store.backend == "turso"
        assert store.direct is True
        assert seen == [
            (("libsql://db.example",), {"auth_token": "not-a-real-token"})
        ]
    finally:
        store.close()


def test_turso_connection_reopens_and_retries_an_expired_stream(monkeypatch):
    class Cursor:
        description = [("answer",)]
        rowcount = 1
        lastrowid = None

        def fetchone(self):
            return (42,)

    class Connection:
        def __init__(self, fail=False):
            self.fail = fail
            self.closed = False
            self.calls = []

        def execute(self, sql, params):
            self.calls.append((sql, params))
            if self.fail:
                self.fail = False
                raise RuntimeError("HTTP 404: stream not found")
            return Cursor()

        def close(self):
            self.closed = True

    first, replacement = Connection(fail=True), Connection()
    opened = iter((first, replacement))
    connect_args = []

    def connect(*args, **kwargs):
        connect_args.append((args, kwargs))
        return next(opened)

    monkeypatch.setattr(store_module, "libsql", NS(connect=connect))
    connection = _TursoConnection(None, "libsql://db.test", "secret", direct=True)
    row = connection.execute("SELECT ?", (42,)).fetchone()

    assert row == {"answer": 42}
    assert first.closed
    assert first.calls == [("SELECT ?", (42,))]
    assert replacement.calls == [("SELECT ?", (42,))]
    assert connect_args == [
        (("libsql://db.test",), {"auth_token": "secret"}),
        (("libsql://db.test",), {"auth_token": "secret"}),
    ]


def test_a_replica_sync_can_be_throttled_but_never_on_the_worker():
    """Turso meters every page an embedded replica pulls (3 GB a month free, 9 Nov): a dashboard that re-runs on
    every click must not pull the same pages several times a minute; the worker's once-a-minute pull is unthrottled."""
    s = Store(":memory:")
    calls, real = [], s._conn
    s.backend, s._conn = "turso", NS(sync=lambda: calls.append(1))
    s.sync(min_gap_s=30)
    s.sync(min_gap_s=30)
    assert calls == [1], "a second pull inside the gap is skipped"
    s.sync()
    assert calls == [1, 1], "no gap given: always pulls"
    s.backend, s._conn = "sqlite", real
    s.sync(min_gap_s=30)
    assert calls == [1, 1], "a local file never syncs"
    s.close()


def test_anchor_round_trip_and_log(tmp_path):
    s = Store(tmp_path / "t.sqlite")
    assert s.get_anchor("live") is None
    s.set_anchor("live", {"direction": "BULLISH", "levels": [1.5, 2]}, since_ms=1000)
    a = s.get_anchor("live")
    assert a["payload"]["direction"] == "BULLISH" and a["since_ms"] == 1000
    s.set_anchor("live", {"direction": "BEARISH"}, since_ms=2000)
    assert s.get_anchor("live")["payload"]["direction"] == "BEARISH"
    s.log_anchor_change(2000, "live", "BULLISH", "BEARISH", 100.0, ["funding_flip", "oi_shift"])
    log = s.anchor_log()
    assert len(log) == 1 and log[0]["triggers"] == ["funding_flip", "oi_shift"] and log[0]["to_dir"] == "BEARISH"


def test_blank_anchor_payload_is_read_as_missing():
    s = Store(":memory:")
    with s._lock:
        s._conn.execute(
            "INSERT INTO anchors (category, payload, since_ms) VALUES (?, ?, ?)",
            ("live", " \n\t", 1000),
        )
    assert s.get_anchor("live") is None


def test_calls_due_and_scoring():
    s = Store(":memory:")
    cid = s.add_call(ts_ms=0, category="live", direction="BULLISH", confidence=0.6, price=100.0, sigma_pct=1.0, horizon_ms=60_000)
    assert s.due_calls(now_ms=59_999) == []
    due = s.due_calls(now_ms=60_000)
    assert len(due) == 1 and due[0]["id"] == cid
    s.score_call(cid, scored_ms=60_000, realised_pct=0.8, hit=True)
    assert s.due_calls(now_ms=100_000) == []
    scored = s.calls(scored_only=True)
    assert scored[0]["hit"] == 1 and scored[0]["realised_pct"] == 0.8


def test_reports_dedup_and_score():
    s = Store(":memory:")
    assert s.add_report("TIR-1", 0, "BULL_TRAP", 100.0, 1.2, "BEARISH") is True
    assert s.add_report("TIR-1", 5, "NO_TRAP", 101.0, 1.2, "BEARISH") is False
    row = s.reports()[0]
    assert row["classification"] == "BULL_TRAP" and row["hit_24h"] is None
    s.score_report(row["id"], "24h", -1.5, True)
    s.score_report(row["id"], "7d", 2.0, False)
    row = s.reports()[0]
    assert row["hit_24h"] == 1 and row["move_24h_pct"] == -1.5 and row["hit_7d"] == 0


def test_signals_last_before():
    s = Store(":memory:")
    s.add_signal(100, "weekly", 45, 1.0)
    s.add_signal(200, "weekly", 55, 1.0)
    s.add_signal(150, "live", 10, 1.0)
    assert s.last_signal("weekly")["squeeze_score"] == 55
    assert s.last_signal("weekly", before_ms=200)["squeeze_score"] == 45
    assert s.last_signal("monthly") is None


def test_a_report_body_is_kept_and_the_newest_of_each_pipeline_comes_back():
    """A report run in one browser was only ever in that browser's session: the other reader saw 'No report
    yet' and ran another. The body is kept on the row now."""
    s = Store(":memory:")
    assert s.add_report("TIR1-A", 10, "NO_TRAP", 1.0, 1.0, "NEUTRAL", mode="1-agent", payload='{"a": 1}')
    assert s.add_report("TIR1-B", 20, "NO_TRAP", 1.0, 1.0, "NEUTRAL", mode="1-agent", payload='{"b": 2}')
    assert s.add_report("TIR-C", 30, "NO_TRAP", 1.0, 1.0, "NEUTRAL", mode="15-agent", payload='{"c": 3}')
    assert s.add_report("TIR-OLD", 40, "NO_TRAP", 1.0, 1.0, "NEUTRAL")             # before bodies were kept
    latest = s.latest_report_payloads()
    assert {k: v["report_id"] for k, v in latest.items()} == {"1-agent": "TIR1-B", "15-agent": "TIR-C"}
    assert latest["1-agent"]["payload"] == '{"b": 2}'
    assert "payload" not in s.reports()[0], "the summary rows stay light"
    assert Store(":memory:").latest_report_payloads() == {}
