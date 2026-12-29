import hashlib
import json
from pathlib import Path

import pytest

from core.framework_lock import (
    FrameworkLockError,
    calibration_mutations_enabled,
    require_unlocked,
    verify_framework_lock,
)


def _copy_framework(root):
    source = Path(__file__).resolve().parents[1]
    target = root / "core"
    target.mkdir(parents=True)
    for filename in ("qf_horizons.py", "quant_forecast.py"):
        (target / filename).write_bytes((source / "core" / filename).read_bytes())


def test_first_verification_creates_a_manifest_and_locks_files(tmp_path):
    _copy_framework(tmp_path)
    env = {}

    status = verify_framework_lock(tmp_path, env)

    manifest = json.loads((tmp_path / "core" / "framework_lock.json").read_text())
    assert status["locked"] is True
    assert env["FRAMEWORK_LOCKED"] == "true"
    assert manifest["files"]["core/qf_horizons.py"]
    assert manifest["files"]["core/quant_forecast.py"]


def test_integrity_mismatch_and_unverified_unlock_are_rejected(tmp_path):
    _copy_framework(tmp_path)
    env = {}
    verify_framework_lock(tmp_path, env)
    (tmp_path / "core" / "qf_horizons.py").write_text("# changed\n")

    with pytest.raises(FrameworkLockError, match="integrity check failed"):
        verify_framework_lock(tmp_path, env)

    clean_root = tmp_path / "clean"
    _copy_framework(clean_root)
    clean_env = {}
    verify_framework_lock(clean_root, clean_env)
    with pytest.raises(FrameworkLockError, match="passphrase") as error:
        require_unlocked("test mutation", clean_root, clean_env)
    assert (
        "Locked — ask Hammad or send this file to Hammad for rectification."
        in str(error.value)
    )

    phrase = "local-test-unlock"
    clean_env["QF_UNLOCK_PASSPHRASE"] = phrase
    clean_env["QF_UNLOCK_PASSPHRASE_SHA256"] = hashlib.sha256(
        phrase.encode("utf-8")
    ).hexdigest()
    require_unlocked("test mutation", clean_root, clean_env)


def test_live_rectification_is_off_by_default(tmp_path):
    _copy_framework(tmp_path)

    assert calibration_mutations_enabled(tmp_path, {}) is False


def test_python_cannot_open_a_locked_math_file_for_writing(monkeypatch):
    monkeypatch.delenv("QF_UNLOCK_PASSPHRASE", raising=False)
    monkeypatch.delenv("QF_UNLOCK_PASSPHRASE_SHA256", raising=False)
    verify_framework_lock()

    protected = Path(__file__).resolve().parents[1] / "core" / "qf_horizons.py"
    with pytest.raises(PermissionError, match="Framework lock"):
        protected.open("a", encoding="utf-8")
