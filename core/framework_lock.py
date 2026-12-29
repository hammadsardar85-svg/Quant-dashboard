"""Integrity and explicit-unlock checks for the Quant Forecast framework."""
from __future__ import annotations

import hashlib
import hmac
import json
import os
from pathlib import Path
import sys
from typing import Mapping

LOCKED_FILES = ("core/qf_horizons.py", "core/quant_forecast.py")
MANIFEST_PATH = Path(__file__).with_name("framework_lock.json")
_HOOKED_ROOTS: set[Path] = set()


class FrameworkLockError(RuntimeError):
    """Raised when protected framework files or mutation credentials are invalid."""


def _file_hashes(root: Path) -> dict[str, str]:
    hashes = {}
    for relative in LOCKED_FILES:
        target = root / relative
        if not target.is_file():
            raise FrameworkLockError(f"Locked framework file is missing: {relative}")
        hashes[relative] = hashlib.sha256(target.read_bytes()).hexdigest()
    return hashes


def _combined_hash(hashes: Mapping[str, str]) -> str:
    canonical = json.dumps(dict(hashes), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _manifest_hashes(root: Path) -> dict[str, str]:
    manifest = root / "core" / MANIFEST_PATH.name
    if not manifest.exists():
        hashes = _file_hashes(root)
        manifest.write_text(
            json.dumps(
                {"version": 1, "files": hashes, "combined_sha256": _combined_hash(hashes)},
                indent=2,
                sort_keys=True,
            ) + "\n",
            encoding="utf-8",
        )
        return hashes
    try:
        data = json.loads(manifest.read_text(encoding="utf-8"))
        hashes = data["files"]
    except (OSError, KeyError, TypeError, json.JSONDecodeError) as exc:
        raise FrameworkLockError("Framework lock manifest is invalid.") from exc
    if not isinstance(hashes, dict) or set(hashes) != set(LOCKED_FILES):
        raise FrameworkLockError("Framework lock manifest does not cover the protected files.")
    return {name: str(value).lower() for name, value in hashes.items()}


def _verify_unlock(environ: Mapping[str, str]) -> bool:
    phrase = environ.get("QF_UNLOCK_PASSPHRASE", "")
    expected = environ.get("QF_UNLOCK_PASSPHRASE_SHA256", "").strip().lower()
    if not phrase or len(expected) != 64:
        return False
    actual = hashlib.sha256(phrase.encode("utf-8")).hexdigest()
    return hmac.compare_digest(actual, expected)


def _install_write_guard(root: Path, environ: Mapping[str, str]) -> None:
    resolved_root = root.resolve()
    if resolved_root in _HOOKED_ROOTS:
        return
    protected = {(resolved_root / name).resolve() for name in LOCKED_FILES}

    def reject_protected_write(event: str, args: tuple) -> None:
        if not args:
            return
        candidates = args[:2] if event in ("os.rename", "os.replace", "os.link") else args[:1]
        try:
            targets = {Path(os.fsdecode(item)).resolve() for item in candidates}
        except (OSError, TypeError, ValueError):
            return
        if not protected.intersection(targets):
            return
        if event == "open":
            mode = args[1] if len(args) > 1 else None
            flags = args[2] if len(args) > 2 and isinstance(args[2], int) else 0
            writing = isinstance(mode, str) and any(char in mode for char in "wax+")
            writing = writing or bool(flags & (
                os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
            ))
        else:
            writing = event in (
                "os.rename", "os.replace", "os.remove", "os.unlink",
                "os.truncate", "os.link",
            )
        if writing and not _verify_unlock(environ):
            raise PermissionError(
                "Framework lock prevents modifying a protected Quant Forecast file "
                "without a verified unlock."
            )

    sys.addaudithook(reject_protected_write)
    _HOOKED_ROOTS.add(resolved_root)


def verify_framework_lock(
    root: Path | None = None,
    environ: dict[str, str] | None = None,
) -> dict[str, object]:
    """Verify the pinned SHA-256 values and mark the current process as framework-locked."""
    project_root = (root or Path(__file__).resolve().parent.parent).resolve()
    env = os.environ if environ is None else environ
    actual = _file_hashes(project_root)
    configured = env.get("QF_FRAMEWORK_LOCK_HASH", "").strip().lower()

    if configured:
        if configured.startswith("{"):
            try:
                expected_files = json.loads(configured)
            except json.JSONDecodeError as exc:
                raise FrameworkLockError("QF_FRAMEWORK_LOCK_HASH is not valid JSON.") from exc
            valid = isinstance(expected_files, dict) and all(
                hmac.compare_digest(str(expected_files.get(name, "")).lower(), digest)
                for name, digest in actual.items()
            )
            expected_hash = _combined_hash(actual)
        else:
            expected_hash = configured
            valid = len(configured) == 64 and hmac.compare_digest(
                configured, _combined_hash(actual))
    else:
        expected_files = _manifest_hashes(project_root)
        if not all(
            hmac.compare_digest(expected_files[name], digest)
            for name, digest in actual.items()
        ):
            raise FrameworkLockError(
                "Protected Quant Forecast files do not match core/framework_lock.json."
            )
        expected_hash = _combined_hash(expected_files)
        env["QF_FRAMEWORK_LOCK_HASH"] = expected_hash
        valid = True

    if not valid:
        raise FrameworkLockError(
            "Protected Quant Forecast SHA-256 integrity check failed."
        )
    env["FRAMEWORK_LOCKED"] = "true"
    if env is os.environ:
        _install_write_guard(project_root, env)
    return {"locked": True, "sha256": expected_hash, "files": actual}


def require_unlocked(
    action: str,
    root: Path | None = None,
    environ: dict[str, str] | None = None,
) -> None:
    """Require a separately provisioned passphrase verifier before framework mutation."""
    env = os.environ if environ is None else environ
    verify_framework_lock(root, env)
    if not _verify_unlock(env):
        raise FrameworkLockError(
            f"{action} is locked; configure a verified unlock passphrase "
            "with QF_UNLOCK_PASSPHRASE and QF_UNLOCK_PASSPHRASE_SHA256. "
            "Locked — ask Hammad or send this file to Hammad for rectification."
        )


def calibration_mutations_enabled(
    root: Path | None = None,
    environ: dict[str, str] | None = None,
) -> bool:
    """Return whether live calibration writes are explicitly enabled and unlocked."""
    env = os.environ if environ is None else environ
    if env.get("APPLY_LIVE_RECTIFICATION", "false").strip().lower() not in {
        "1", "true", "yes", "on"
    }:
        return False
    require_unlocked("Live calibration mutation", root, env)
    return True
