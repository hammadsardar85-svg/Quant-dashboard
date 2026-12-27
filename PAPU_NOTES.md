# PAPU_NOTES.md (Standalone Papu Notes)

Separate from Quant Forecast (QF). Do not edit QF math here.

## 2026-12-22 21:20Z / 2026-12-23 02:20P Status & Copy
- Copied from APPNOTES.md and PAPU_AUDIT.md (read-only audit).
- Last Papu commit: 4dab4099 (2026-12-15).
- Tests: tests/test_papu.py passes 22/22.
- quant_reader.py reads no env vars directly (read-only Store).
- papu_runner.py checks PAPU_TURSO_* / TURSO_* (not QF_TURSO_*).
- Local Turso pair resolution was False; falls back to SQLite.
- Workflow: .github/workflows/papu_cloud.yml (2h schedule).
- Cloud runs unverified (gh CLI unavailable in Codespace).
- Hard gate blocks briefing unless all 5 QF windows pass.

## Planned Revision Checklist (Not Yet Applied)
- 1. Read QF_TURSO_* read-only; fail loud, no SQLite fallback.
- 2. Sync with Dec 18-22 QF contract (A-HIT terminal, holds).
- 3. Treat legacy 1M id=104 (Dec 10 v1) as LEGACY/SKIP.
- 4. Add plain first-line summary and flat rule on neutral.
- 5. Verify papu_cloud.yml runs in GitHub Actions tab.
- Papu memory and parked external context: [PAPU_MEMORY.md](./PAPU_MEMORY.md).
