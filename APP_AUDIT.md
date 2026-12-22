# Quant Forecast App Audit

Read-only live audit: 2026-12-22 19:44Z / 2026-12-23 00:44P.

## DB/ROUTE
- [SOLVED] Dec 21 quantf-maddyk routing incident;
  current direct read-only QF route verified.
- backend=turso; direct=True;
  expected_host_fingerprint_match=True.
- LOCK=True; QFH=8af39ec8.

## DISPLAY/UI
- [SOLVED] QF shows the explicit hold message when both
  Scenario A and Scenario B are invalidated.
- No non-QF dashboard tab was changed.

## TOKEN/SECRET
- QF env file usable=True.
- TURSO_DATABASE_URL key present=True.
- TURSO_AUTH_TOKEN key present=True.
- No credential values, URLs, or hostnames are recorded.
- [NOT SOLVED] Rotate exposed keys through an authorized
  process, including the read-only token.

## WORKER/CLOCK
- Worker remains the sole QF writer; audit used SELECT only.
- 1h: UTC/PKT bounds valid=True.
- 1h: anchor-to-create=0.03m.
- 4h: UTC/PKT bounds valid=True.
- 4h: anchor-to-create=0.03m.
- 1d: UTC/PKT bounds valid=True.
- 1d: anchor-to-create=0.05m.
- 1w: UTC/PKT bounds valid=True.
- 1w: anchor-to-create=0.05m.
- 1M: UTC/PKT bounds valid=True.
- 1M: anchor-to-create=14002.88m.
- Projected close at window_close is valid; 1h/4h/1d/1w pass.
- 1M id=104 has 14002.88m lag; it is a legacy pre-Dec 18 row.

## LIFECYCLE
- [SOLVED] Local A-HIT terminal grading guard; lock passed.
- Awaiting PR and VM/Streamlit deployment.
- Close-confirmed invalidation rules are in place; wick-only
  touches remain warnings.
- Manifest covers qf_horizons.py and quant_forecast.py;
  qf_selfaudit.py is not a tracked manifest hash.
- [NOT SOLVED] Key rotation remains deferred by user.
- [NOT SOLVED] VM/Streamlit deployment and live trading edge.

## LEAK
- LEAK=false; checked generated books and this generator.

## Related Audits
- Tail and fee-net expectancy are in APPNOTES.md.
- Papu source and staleness review: PAPU_AUDIT.md.
