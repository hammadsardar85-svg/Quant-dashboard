# Papu Memory

## Status
- PARKED. No active focus right now; retain this context for later.
- Papu is separate from the locked Quant Forecast workflow.

## Last Code State
- Last Papu commit: `4dab4099` (2026-12-15).
- `tests/test_papu.py`: 22/22 passed at that checkpoint.
- Modules: `papu/quant_reader.py`, `papu/confluence_puzzle.py`,
  `papu/analyst_brain.py`, `papu/discord_voice.py`, `papu/panel.py`,
  `papu/memory.py`, `papu/audit_bridge.py`, `scripts/papu_runner.py`,
  `.github/workflows/papu_cloud.yml`.

## Known Technical Gaps
- `PAPU_TURSO_*` / `TURSO_*` routing differs from QF's `QF_TURSO_*` route.
- Silent fallback to local SQLite can isolate memory from the intended store.
- Recent `.github/workflows/papu_cloud.yml` Actions runs are unverified.
- Papu's stored QF contract predates the Dec 18 A-HIT terminal/hold rules.
- The hard five-window gate conflicts with the legacy `1M id=104` row.
- Neutral forecasts need a clear no-trade rule.

## External Context / Influencer Notes (Parked; Not QF Work)
- An influencer warned that a relief pump would arrive and a new trap was
  building around the `$47k` to `$49k+` escalation.
- The earlier monthly `$38.9k` trap thesis remained conditional.
- Keep these notes only for future Papu/trap-engine review. They do not
  override or modify locked Quant Forecast math.

## Future Revision Checklist
1. Resolve QF read-only routing explicitly; fail loudly instead of silently
   falling back to SQLite.
2. Reconcile Papu with the Dec 18-22 QF A-HIT terminal and hold contract.
3. Classify legacy `1M id=104` deliberately; do not treat it as a fresh window.
4. Add a plain first-line summary and an explicit no-trade rule on neutral.
5. Verify the Papu workflow's scheduled Actions runs.
