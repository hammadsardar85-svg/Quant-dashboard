"""Hard safety policy for Quant Forecast calibration and rectification."""
from __future__ import annotations

AUTO_CALIBRATION_ENABLED = False
RECTIFICATION_APPLY_MODE = "audit_only"
LEGACY_SIGMA_CALIBRATION_APPLY = False
MAGNITUDE_SCALER_APPLY = False


def calibration_writes_enabled() -> bool:
    """Calibration state is frozen; proposals remain audit-only."""
    return False


def shadow_proposal(proposal: dict) -> dict:
    """Return a proposal suitable for persistence without enabling application."""
    return {**proposal, "applied": False}
