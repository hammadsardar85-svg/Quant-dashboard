#!/usr/bin/env python3
"""Report configured secret names and QF routing metadata without values."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.store import (
    QF_TURSO_KEYS,
    TURSO_KEYS,
    find_turso,
    qf_turso_connection_metadata,
    read_turso_env_file,
    resolve_qf_store_settings,
    resolve_qf_turso_settings,
    resolve_turso_settings,
)


KEY_NAMES = (
    *QF_TURSO_KEYS,
    *TURSO_KEYS,
    "PAPU_TURSO_DATABASE_URL",
    "PAPU_TURSO_AUTH_TOKEN",
    "OPENROUTER_API_KEY",
    "GEMINI_API_KEY",
    "PAPU_GEMINI_API_KEY",
    "TYPESAFE_API_KEY",
    "DISCORD_WEBHOOK_URL",
    "PAPU_DISCORD_WEBHOOK_URL",
    "TELEGRAM_BOT_TOKEN",
    "TELEGRAM_CHAT_ID",
    "UPSTREAM_SYNC_TOKEN",
    "LLM_PROVIDER",
    "SPECIALIST_MODEL",
    "DIRECTOR_MODEL",
    "LLM_MAX_CONCURRENCY",
    "PAPU_MEMORY_PATH",
    "PAPU_LOG_LEVEL",
    "TI_DATA_DIR",
)


def _streamlit_secrets() -> dict:
    try:
        import streamlit as st

        return dict(st.secrets)
    except Exception:
        return {}


def _secret_is_set(secrets: dict, key: str) -> bool:
    if str(secrets.get(key) or "").strip():
        return True
    return any(
        str(section.get(key) or "").strip()
        for section in secrets.values()
        if hasattr(section, "get")
    )


def main() -> None:
    secrets = _streamlit_secrets()
    qf_settings = resolve_qf_turso_settings(secrets)
    shared_settings = resolve_turso_settings(secrets)
    try:
        private_settings = read_turso_env_file(Path.home() / ".qf_env")
    except (OSError, ValueError):
        private_settings = None

    settings, source = resolve_qf_store_settings(
        qf_settings,
        lambda: private_settings,
        lambda: shared_settings,
    )
    metadata = qf_turso_connection_metadata(settings, source)

    for key in KEY_NAMES:
        present = bool(os.environ.get(key, "").strip()) or _secret_is_set(secrets, key)
        print(f"{key}={str(present).lower()}")
    print(f"QF_PRIVATE_ENV_CONFIGURED={str(private_settings is not None).lower()}")
    print(f"source={metadata['source']}")
    print(f"host_sha10={metadata['host_sha10']}")


if __name__ == "__main__":
    main()
