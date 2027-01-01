# Architecture and Operations Notes

## Three Subsystems

- Quant Dashboard is the parent Streamlit app, assembled in `app.py`.
- Quant Forecast displays persisted plans for `1h`, `4h`, `1d`, `1w`,
  and `1M`. A Google VM worker is its sole writer.
- Papu is a separate market-behavior analyst with memory, study, and
  notification workflows.

## File and Module Map

- `app.py`: dashboard routing, settings, and screen assembly.
- `core/store.py`: shared Store, QF credential routing, DB fingerprint.
- `core/agents/`: provider settings, scheduled analysis, and judgments.
- `core/alerts.py`: Discord and Telegram alert dispatch.
- `core/qf_horizons.py`: locked forecast math and A/B plan contract.
- `core/qf_selfaudit.py`: locked QF persistence and grading.
- `core/qf_policy.py`: locked QF policy and calibration settings.
- `core/framework_lock.json`: hashes for protected QF files.
- `ui/`: Streamlit panels and charts.
- `papu/`: Papu memory, analysis, quant reader, and voice.
- `worker.py`: continuous Google VM Dashboard/QF worker.
- `scripts/papu_runner.py`: scheduled Papu job.
- `scripts/check_secret_routing.py`: value-free settings diagnostic.
- `.github/workflows/`: tests, main sync, and Papu schedule.

Locked QF files:
`core/qf_horizons.py`, `core/qf_selfaudit.py`, `core/qf_policy.py`,
and `core/framework_lock.json`. Verified math hash prefix: `8af39ec8`.
`AUTO_CALIBRATION_ENABLED=False`; keep calibration disabled unless
explicitly approved. Preserve the A/B contract for plan validation,
display, and grading.

## Database Identity Map

- `quant-ezzyeak`: live QF DB, host_sha10 `014ef014fc`.
  The Google VM worker is the sole QF writer; hosted UI access is RO.
- `quantf-maddyk`: retired QF DB and legacy shared QD DB,
  sha10 `fe585cafc1`.
- `papu-brain-maddyk`: dedicated Papu memory DB.

Never infer QF identity from shared `TURSO_*`. Compare only the
non-secret host fingerprint; do not log or paste database URLs.

## Secret Routing Matrix

- `TURSO_DATABASE_URL`, `TURSO_AUTH_TOKEN`: QD shared Store.
  Streamlit Cloud Secrets for hosted QD; Google VM environment for the
  worker; local `.env` for development. Papu GitHub Actions uses these
  only as its shared-store fallback.
- `QF_TURSO_DATABASE_URL`, `QF_TURSO_AUTH_TOKEN`: QF-specific hosted
  Streamlit Secrets. Local env or workspace `.env` is supported.
- `~/.qf_env`: private mode-600 Codespace fallback for QF. It is not
  available on Streamlit Cloud.
- `PAPU_TURSO_DATABASE_URL`, `PAPU_TURSO_AUTH_TOKEN`: Papu GitHub
  Actions Secrets, Papu UI Streamlit Secrets, or local runner env.
  Papu prefers these over shared `TURSO_*`.
- `GEMINI_API_KEY`, `OPENROUTER_API_KEY`, `TYPESAFE_API_KEY`:
  Streamlit Secrets and Google VM environment for app/worker features.
- `PAPU_GEMINI_API_KEY`: Papu GitHub Actions Secrets or local runner
  env; Papu falls back to `GEMINI_API_KEY`.
- `DISCORD_WEBHOOK_URL`, `PAPU_DISCORD_WEBHOOK_URL`: Streamlit Secrets,
  Google VM environment, and Papu GitHub Actions Secrets.
  Papu voice prefers its dedicated key; general alerts prefer shared.
- `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`: Streamlit Secrets and
  Google VM environment. The Papu workflow does not map these keys.
- `UPSTREAM_SYNC_TOKEN`: GitHub Actions Secrets for main synchronization.
- `OPENROUTER_API_KEY` and `TYPESAFE_API_KEY` are unused by Papu's
  scheduled workflow. Papu maps Gemini only.
- `LLM_PROVIDER`, `SPECIALIST_MODEL`, `DIRECTOR_MODEL`,
  `LLM_MAX_CONCURRENCY`: non-secret environment or Streamlit settings.
- `PAPU_MEMORY_PATH`, `PAPU_LOG_LEVEL`, `TI_DATA_DIR`: runtime settings,
  not credentials.

Rotate credentials exposed in chat. Do not rotate `UPSTREAM_SYNC_TOKEN`
for this incident; it was not pasted. Never put credential values in
this file, `MEMORY.md`, examples, logs, or chat.

## QF Credential Precedence

The QF screen resolves settings in this strict order:

1. `QF_TURSO_*` from process env, workspace `.env`, or Streamlit Secrets.
2. Private `~/.qf_env` for local Codespace auditing.
3. Shared `TURSO_*` only if both sources above are absent.

The shared fallback is risky: QD's shared DB may be retired for QF.
The screen shows source, backend, and host_sha10; a shared fallback or
retired DB hash raises a red warning. Hosted QF must use `QF_TURSO_*`
for `quant-ezzyeak` with a read-only token.

## Worker and Deploy Flow

The Google VM worker is the only QF writer. It runs continuously and
auto-deploys from `main` on a two-minute cadence. Do not add a second
worker timer. GitHub Actions forwards `origin/main` to `upstream/main`
when the sync secret is configured. Papu runs on its separate scheduled
GitHub Actions workflow.

## Missing-Plan Runbook

1. Read the QF route caption and confirm source, backend, and hash.
2. If the screen warns about shared fallback or retired identity, set
   hosted `QF_TURSO_*` in Streamlit Secrets to the live QF DB, read-only.
3. Restart/redeploy the hosted app and verify its route caption again.
4. Run `python scripts/check_secret_routing.py` for local key booleans,
   selected source, and host hash only.
5. If identity is correct, check worker health and current-window rows
   using read-only SELECT queries.
6. Treat Store/open/read errors as unknown, not as worker lateness.
   Never run `worker.py --once` or write to Turso when auditing.

At the start of future chats, paste this `APPNOTES.md` and the latest
section of `MEMORY.md`.

## Finalized Operational State (2026-12-22 05:04 PKT)
- PR #53 merged at dca9b77; hosted QF UI verified live on
  quant-ezzyeak (source=QF_TURSO_*, host_sha10=014ef014fc).
- Auto-recalibration remains LOCKED (no self-prompting).
- All math changes require human + analyst audit sign-off.
- Daily audit: bash ~/qf_boot.sh + /tmp/qf_full_audit.py (RO).
- Never save secrets in git, MEMORY.md, APPNOTES.md, or Turso.
- Next chat: paste APPNOTES.md + MEMORY.md tail + audit log.

## 2026-12-22 22:43P Live Turso Sync
- Live audit passed infra at 2026-12-22 17:43Z / 22:43P.
- Route quant-ezzyeak host_sha10=014ef014fc; direct Turso RO.
- `LOCK=True`, qf_horizons SHA-256 prefix `8af39ec8`, `LEAK=false`.
- 1d rollover write lag: 0.05m, fixed from 56.03m.
- `b68o` formula check remains pending for origin-distance semantics.
- `MEMORY.md` synced with the six-section live handover entry.

## 2026-12-22 18:10P Diagnostics Ledger
- [SOLVED] Live Turso route:
  backend=turso, direct=True, host_sha10=014ef014fc.
- [SOLVED] Framework lock:
  LOCK=True, 8af39ec8, with no locked-math edit.
- [NOT SOLVED] Accuracy: clean 1h/4h/1d remain below benchmark.
- [NOT SOLVED] Contract: 469, 461, 468, and 390 are RULE_BUG
  illegal-transition findings; not real anomaly grading.
- [NOT SOLVED] `b68o`: close-distance formula differs from true
  origin-containment; exact formula audit remains open.
- [SOLVED] UTC/PKT bounds: all five latest active rows pass,
  including 1d target_hit_ms inside its window.
- [SOLVED] `1d` lag: 0.05m fixed; next rollover
  2026-12-23 00:00Z/05:00P is watch only.
- [NOT SOLVED] Context fields:
  top-down/directional/liquidation LIVE_BLANK_BUG findings;
  gamma legacy; daily velocity optional.
- [NOT SOLVED] Exposed credential rotation, including the
  quant-ezzyeak RO JWT.
- [INITIATED] Separate 1w macro/correlation and SL-TP review.
- [NOT SOLVED] Automatic accuracy or contract remediation:
  audit-only governance remains enforced.

## 2026-12-22 18:23P Final Root-Cause Ledger
- [SOLVED] Live proof: Turso direct RO route and framework lock.
- [SOLVED] UTC/PKT bounds: latest five horizons pass.
- [NOT SOLVED] Contract transition: four RULE_BUG rows remain.
- [NOT SOLVED] Accuracy: clean 1h/4h/1d scored rows remain below
  their benchmark bands.
- [NOT SOLVED] `b68o`: close-distance formula remains distinct
  from true origin-containment.
- [INITIATED] Context-key investigation completed; remediation
  is not started.
- [NOT SOLVED] Key rotation for exposed credentials.
- [INITIATED] 4h watch for 2026-12-22 20:00Z/01:00P.
- [INITIATED] 1d rollover watch for 2026-12-23 00:00Z/05:00P.
- [SOLVED] No code, test, workflow, locked-math, or calibration
  changes were made.

## Side Notes (Under Discussion Only)
- Influencer Monday quant and confluence puzzle ideas are under
  discussion only.
- Possible signals include L/S ratio, order book, funding,
  relief-pump calls, and trap calls.
- A separate UI/Papu idea could show plain-English hourly puzzle
  summaries later.
- Dec 15 crash benchmark: 05:33 PKT screenshot recorded high
  $59,672.51, close $52,739.41, low $52,739.40,
  invalidation $61,167.31.
- Possible session blocks: Overnight, Asia, spot CVD, Europe,
  US cash, and post-event.
- Future Papu role: desk analyst reads locked QF 1h-1M and
  confluences to assess market behavior.
- Papu work is NOT started until base QF accuracy is fixed.
- This is NOT in development. Do NOT touch locked QF math.
- No implementation, calibration, or workflow change is approved.

## 2026-12-22 19:25Z / 2026-12-23 00:25P Audit
- [SOLVED] A-HIT grading guard is local; all 231 focused tests pass.
- [SOLVED] Framework lock remains true; QFH is 8af39ec8.
- [INITIATED] Prepare a PR for the lifecycle fix; b8b4c26 is an
  ancestor of 0ed9f6e.
- [NOT SOLVED] VM/Streamlit deployment and live trading validation.
- [NOT SOLVED] Accuracy: Dec 19+ DIR is 50.5/54.5/66.7% for
  1h/4h/1d; b68c is 73.6/77.3/66.7%.
- [NOT SOLVED] Strict clock audit: H/L are inside; projected C
  timestamps equal window close on all horizons.
- [NOT SOLVED] 1M row has 14002.88m create lag and target-order
  and target-match failures.
- [SOLVED] No new contract violations since 2026-12-22 18:36Z.
- [SOLVED] Nine factor categories have no null, NaN, or missing
  scores; the single 1M row cannot establish stuck values.
- [NOT SOLVED] Rotate exposed keys; deploy and verify live behavior.

## 2026-12-22 18:36Z / 23:36P Status Ledger
- [SOLVED] Live route and framework lock verified:
  direct Turso RO, host fingerprint, LOCK=True.
- [SOLVED] b68o discrepancy identified: persisted `b68o` measures
  close-to-origin within half band width, not origin containment.
- [NOT SOLVED] Correcting the b68o definition or reported metric.
- [SOLVED] Five blank keys classified in source; some are
  deliberately empty, others optional/sparse.
- [SOLVED] Prior LIVE_BLANK_BUG labels were superseded by code
  trace: parent context and directional lock are intentionally off.
- [SOLVED] Current 1h B target projection times are inside each
  window; earlier out-of-window UTC claim is not reproduced.
- [INITIATED] Ten-day cohorts show bearish projected drift
  concentrated Dec 13-18; Dec 22 1h/4h means improved.
- [NOT SOLVED] Drift/bias correction; design one shared math fix
  and test with walk-forward before implementation.
- [NOT SOLVED] A-HIT -> B grading lifecycle; monitor A-HIT is
  terminal, but grade can select Scenario B after invalidation.
- [NOT SOLVED] Accuracy and band coverage remain below target.
- [NOT SOLVED] Exposed credential rotation, including RO JWT.
- [NOT SOLVED] Documentation-only git commit and push.
- [INITIATED] Watch 4h 20:00Z/01:00P and 1d
  2026-12-23 00:00Z/05:00P rollovers.

## Finalized Governance and Two-Book Split
- Self-prompting is strictly NOT allowed.
- One fixed math and framework serves `1h`, `4h`, `1d`, `1w`,
  and `1M`; no per-horizon custom math.
- Audit each horizon separately in `QF_ACCURACY_AUDIT.md`.
- App/DB/UI/token bugs belong strictly in `APP_AUDIT.md`.
- Futures prep: A -> B needs a significant confirmed candle close,
  never a wick-only touch.
- Close rules: 1h uses 2 closed 15m or 1 closed 1h candle.
- Close rules: 4h uses 2 closed 1h or 1 closed 4h candle.
- Close rules: 1d uses 2 closed 1h or 1 closed 4h candle.
- Close rules: 1w uses 1 closed daily candle; 1M uses 1 closed
  weekly candle. Breaches use the exact level; no extra buffer.
- Both invalidated hold: "Both Scenario A and Scenario B are
  invalidated. No new trade levels until the anchor is reached,
  the next window issues fresh levels, or admin recalibrates."
- [SOLVED] Read-only generator and both audit books are in place.
- [SOLVED] QF-only hold notice is smoke-tested.
- [NOT SOLVED] A-HIT -> B grading lifecycle remains locked-core work.
- [NOT SOLVED] Exposed-key rotation remains open.
- [NOT SOLVED] Accuracy remediation awaits approved walk-forward tests.
- Preserve the [SOLVED]/[INITIATED]/[NOT SOLVED] ledger above.
- Preserve Side Notes: Papu, session blocks, and Dec 15 crash benchmark.

## 2026-12-22 19:44Z / 2026-12-23 00:44P Edge Audit
- [SOLVED] Close-boundary clocks now accept projected C at window_close.
- [SOLVED] 1h/4h/1d/1w timelines pass; 1M lag remains visible.
- [SOLVED] 1M id=104 is LEGACY_PRE_DEC18_ROW, not a live bug.
- It expires 2027-01-01 00:00Z/05:00P; status is A ACTIVE.
- Top-level target=49436.36; projected and exact close=38968.79.
- Nested A target=38968.79 BEARISH; B target=70044.09 BULLISH.
- `scenario_a_plan` is absent; stored plan is `scenario_a`.
- Current generator line 1147 sets A primary target from projected C.
- [SOLVED] A-HIT -> B is fixed locally, pending PR and deployment.
- [NOT SOLVED] Key rotation stays deferred by user.
- Tail rates use deduplicated non-SUPERSEDED scored rows only.
- Tail targets: 68% lower/upper near 16% each; 95% near 2.5% each.

|H|cohort|n|68lo/hi %|95lo/hi %|
|---|---|---:|---|---|
|1h|pre-Dec 19|225|6.7/55.1|1.3/17.3|
|1h|Dec 19+|91|13.2/13.2|3.3/5.5|
|4h|pre-Dec 19|91|5.5/53.8|0.0/22.0|
|4h|Dec 19+|22|13.6/9.1|0.0/4.5|
|1d|pre-Dec 19|16|6.2/62.5|0.0/18.8|
|1d|Dec 19+|3|0.0/33.3|0.0/0.0|

Fee-net uses projected direction and a 10 bps round-trip fee.
High-conviction thresholds are 0.30% for 1h/4h and 1.00% for 1d.
Table fields: ALL n/win%/mean bps/PF; HIGH n/DIR%/win%/mean/PF.

|H|cohort|ALL n/win/mean/PF|HIGH n/DIR/win/mean/PF|
|---|---|---|---|
|1h|pre-Dec 19|225/43.6/-5.4/.804|203/51.7/43.3/-5.2/.808|
|1h|Dec 19+|91/33.0/-14.3/.503|11/27.3/9.1/-30.4/.012|
|4h|pre-Dec 19|91/50.5/5.6/1.089|87/41.4/49.4/1.7/1.026|
|4h|Dec 19+|22/31.8/-23.0/.592|4/25.0/0.0/-78.8/0.000|
|1d|pre-Dec 19|16/50.0/68.4/1.487|16/43.8/50.0/68.4/1.487|
|1d|Dec 19+|3/33.3/-162.1/.206|0/NA/NA/NA/NA|

- Dec 19+ does not pass tradable net edge on any measured cohort.
- Papu source audit and test result: [PAPU_AUDIT.md](./PAPU_AUDIT.md).

## 2026-12-22 20:00Z / 2026-12-23 01:00P Audit
- Read-only live check captured at 20:09Z/01:09P; route and lock pass.
- 1h/4h rolled at 20:00Z with 0.06m lag; 1d/1w lag was 0.05m.
- All five horizons had one active row and zero duplicates.
- 1M id=104 remains active with its 14002.88m lag visible.
- No new contract violations since the 20:00Z rollover.
- Dec 19+ 1h neutral cohort: 23 rows, -26.0 gross bps.
- Skipping neutral leaves 69 rows at +2.6 gross bps, below fees.
- Dec 19+ 4h skip-neutral: 15 rows, +8.4 gross,
  +4.4 maker-net, -1.6 taker-net.
- Dec 19+ 1d has only three outcomes; directional conclusion is weak.
- Formula and factor details are in [MEMORY.md](./MEMORY.md).
- [SOLVED] Local lifecycle fix is `e9bb71f`; PR/deploy remain pending.
- [NOT SOLVED] Directional edge remains open; key rotation is deferred.
- Prior `papu_cloud.yml` check: `gh_unavailable=true`.

## Papu Notes (2026-12-22 21:20Z / 2026-12-23 02:20P)
- Dedicated notes file created: PAPU_NOTES.md (separate from QF).
- Last Papu commit: 4dab4099 (2026-12-15); 22/22 tests pass.
- Stale gaps: misses Dec 18-22 QF updates, reads PAPU_TURSO_*
  or TURSO_* (not QF_TURSO_*), and falls back to local SQLite.
- Cloud workflow papu_cloud.yml run status is unverified.
- Quant Forecast math/framework kept locked and undisturbed.

## 2026-12-22 23:13Z / 2026-12-23 04:13P QF Bounce Audit
- Read-only live audit completed; no QF code, math, or lock changes.
- Forecast results and full factor attribution are in [QF_ACCURACY_AUDIT.md](./QF_ACCURACY_AUDIT.md).
- QF handover and readiness are in [MEMORY.md](./MEMORY.md).
- Papu remains separate in [PAPU_NOTES.md](./PAPU_NOTES.md) and [PAPU_MEMORY.md](./PAPU_MEMORY.md).
- `LOCK=True`; `qf_horizons.py` SHA-256 prefix `8af39ec8`.

## 2026-12-22 23:26Z / 2026-12-23 04:26P QF Closeout
- File ownership is set: forensic detail in QF audit, handover in MEMORY, operations here, Papu context in its separate files.
- Live `1h`/`4h` QF direction trading is PAUSED; UI/DB chasing is paused.
- Tomorrow's three-item read-only-first queue is in [QF_ACCURACY_AUDIT.md](./QF_ACCURACY_AUDIT.md).
- Tomorrow's start checkpoint and rollover follow-up are in [MEMORY.md](./MEMORY.md).
- QF code, math, and lock remain unchanged: `LOCK=True`, SHA prefix `8af39ec8`.

## 2026-12-27 17:21Z / 22:21P Dec 23-27 Review & Next Step
- Live Turso (ro/direct), LOCK=T, QFH=8af39ec8, BTC=$49,916.
- Dec23-27: 1h 114/114, 4h 29/29, 1d 5/5; 0 miss/dup/viol.
- 1h skip maker4=-2.9 (hold); 4h n=37/40 (ex-483 +8.9 bps).
- Shadow vr>=1.10 over-widens calm rows; math stays locked.
- Next: run 1 low-credit Copilot pass (RO id=535/shock replay
  + display-only R95 BREAK->HTF MAGNET in app.py, skip 1M 104).
- Details in QF_ACCURACY_AUDIT.md / MEMORY.md. Papu parked.
- 17:30Z/22:30P update: Copilot verified qfh:766='*',
  drift_bias=0/145, 4h id=535 calm-start (vr=0.525), and
  shipped display-only R95 BREAK->HTF MAGNET in app.py
  (:22/:1682/:1749, smoke PASS, QFH=8af39ec8 untouched).

## 2026-12-29 18:45Z / 23:45P — QF Governance & Audit Note
- Live Turso ro=T/direct=T; QFH=8af39ec8; LOCK=True.
- GOVERNANCE: Auto-recalibration STRICTLY OFF. Only Hammad
  approves rectification; contributors audit/read only and
  must send proposals to Hammad (no auto-apply).
- Screenshot check: "Audit Team rectification" = unapplied
  Dec16 shadow proposals (0/341 live recalibrations; UI
  wording fix queued in ui/panels.py & audit formatter).
- Timeline/spot audit rule added: log level-at-time hour
  error + internet spot check (Dec21-29 matched ~$20-$50).
- Status: 1h PAUSE; 4h post-Dec19 n=46/40 PF4=1.470
  (WATCH/cautious, ex-483=+8.40); 1M 104 exp Jan1 05:00P.
- Cleanup: remove stray `1.0`. Details: MEMORY.md.

## 2026-12-29 19:20Z / Dec 30 00:20P — X+Y Audit Mandate
- origin/main=4c6ff25; QFH=8af39ec8; LOCK=True; ro=T.
- UI clock displays kept intact (zero revert needed).
- Auto-recal STRICTLY OFF; shadow research ONLY (Hammad).
- Separate X+Y form queued (macro->micro step grading,
  Y=+/-0.5%, X=+/-10-20m/30-60m/2-4h, joint 60-70% goal).
- Shadow study queued: 4h miss spillover (~30-120m decay)
  + first-passage time + UTC vol clock. Details: MEMORY.md.

## 2026-12-29 20:05Z / Dec 30 01:05P
- PR 4c6ff25 ready; QFH=8af39ec8; recal OFF.
- Audit fixed: spillover noise (p>=0.16);
  midpoint beats MC; Y caps 1h/4h X&Y.
- Bugs cleared: APPNOTES dup & 19:51Z leak.
- Silos kept separate; parked UI note saved.
- Next: 1 lean shadow test (drifted-BM +
  FPT + 90d vol-clock). See MEMORY.md.

## 2026-12-29 20:20Z / Dec 30 01:20P
- QFH=8af39ec8 LOCKED; auto-recal OFF.
- Bench done: BM/vol-clock fail random;
  drop UTC clock tweaks. Cond-IG cuts
  A_tgt MAE 54-60% (check proxy trap!).
- Verdicts: 1h PAUSE | 4h WATCH |
  1d->n=40 | 1w ANCHOR | 1M exp Jan1 05P.
- Focus next: 1 final RO check (IG vs
  early-const + 3x Step1 Low err). No
  math/UI edit. Details: MEMORY.md.

## 2026-12-29 20:41Z / Dec 30 01:41P
- App: WATCH | QFH=8af39ec8 LOCKED | RO.
- UI/Discord/worker: unverified this run.
- Focus: 4h/1d/2d/1w/1M accuracy (no fee
  scalp chatter); MCP=PENDING SETUP.
- Cond-IG PARKED (97% proximity illusion
  on 1h, n=9 on 4h). Recheck >= Jan 8.
- #1 lead: Step-1 C/L biased low (+$96/
  +$145 1h; +$213/+$276 4h; H unbiased).
- Rollover: 1M id=104 Jan 1 00Z / 05P.
- Next: 1 RO Step-1 + 1d check; no edits.

## 2026-12-29 20:48Z / Dec 30 01:48P
- Ops: WATCH | QFH=8af39ec8 | drift=0/5.
- Active 5/5 OK; 1d 675 & 1M 104 HIT.
- Rollover: 1d/4h 05:00P; 1M Jan1 05:00P.
- Timeline md verified 19:59Z; MCP OFF.
- Bug lead: 4h S1 dn C +$430 (4.1x up),
  L +$250 med (+$135 even on up!).
- Next: 1 RO check of S1 candle builder
  math. No edits. Details: MEMORY.md.
## 2026-12-29 20:55Z / Dec 30 01:55P
- Ops: WATCH | QFH=8af39ec8 LOCKED.
- Fixed APPNOTES 20:48Z 4x dup paste.
- SMOKING GUN: S1 dips hard first
  (up lw 3x actual, dn 4.3x up; 50%
  4h dn rows had +net_drift!).
- Next: 1 RO read of MC path gen &
  selector. No edits. See MEMORY.md.

## 2026-12-29 21:01Z / Dec 30 02:01P
- Ops: WATCH | QFH=8af39ec8 | dup cleared.
- 4h/1d roll 05:00P; 1M Jan1 05:00P.
- SMOKING GUN: 1h & 4h share identical
  ~2x-scaled 4-step wave (S1 dip on >=0,
  S3 +spike on <0). Prime suspect: fixed
  RNG seed or neg candidate_scale.
- Fixed floor split & invalid raw-$ r.
- Next: 1 RO seed/skew/argmin check.

## 2026-12-29 21:25Z / Dec 30 02:25P
- CLOSED: QFH=8af39ec8 stays LOCKED.
- Zero math/UI edits; recal OFF (0/5).
- Cause: frozen SEED=42 argmin path
  (S3 ~30%<orig across all 4 groups)
  + +iv_skew left-tail (BTC put skew).
- Use Inv/A_tgt/macro; skip S1/S3 shape.
- Next: rollovers only. MCP=OFF.

## 2027-01-01 19:16Z / Jan 2 00:16P
- Gate: KEEP LOCKED (8af39ec8); no read.
- MCP=PENDING OFF; closed>=Jan 8 skipped.
- Verify now: 1M Jan1 rollover + Dec19+
  PF4/PF10/drift=0/b68/b95. See MEMORY.

## 2027-01-01 19:22Z / Jan 2 00:22P
- Ops: WATCH/DEGRADED (4 CV: 1h=2, 4h=2).
- QFH=8af39ec8 LOCK; recal=0/5; MCP=OFF.
- 1M ROLL PASS: 104 HIT -> 768 ACT (3.9s).
- Active 5/5 (1.9-3.9s); 0 flag/cat gaps.
- 1h PAUSE | 4h WATCH(thin) | 1d n=13/40.
- Dedupe MEM 19:16Z; UI/Discord UNVER.
- Next: 1 RO check of 4 CV rows. See MEM.

## 2027-01-01 19:26Z / Jan 2 00:26P
- Ops: DEGRADED (SCORING BUG SUSPECT).
- QFH=8af39ec8 LOCK; recal=0/5; MCP=OFF.
- 4h id=753 cls<InvA yet InvHeld=True!
  Inv% headlines SUSPECT til verified.
- 4 CV (Dec19-22, 0 since): A->B label.
- config/ = non-QF weekly_macro JSON.
- MEM dedupe OK; next: RO InvA audit.

## 2027-01-01 19:33Z / Jan 2 00:33P
- Ops: WATCH (QFH=8af39ec8; MCP=OFF).
- CV(4)=pre-e9bb71f (Dec19-22); 0 new.
- InvA Held (Str/Cls/Wck): 1h 95/94/87
  4h 91/90/79 (20.7% wk!) | 1d 100%.
- 1d id=706 CLEARED (hi 50172<50265).
- Next: 0-credit confirm-rule read for
  4h id=753 before commit. See MEMORY.

## 2027-01-01 19:44Z / Jan 2 00:44P
- Ops: DEGRADED (REAL INV-LAG BUG).
- QFH=8af39ec8 LOCK; MCP=PENDING OFF.
- Bug: obs_start=created_ms(+1.9-3.9s)
  vs stamps>=start_ms drops 1h/4h/Mon
  bars (explains id=753,424,595).
- Streamlit boot PASS; UI look UNVER.
- Next: lock/caller grep, then review
  minimal fix. Hold commits. See MEM.

## 2027-01-01 19:47Z / Jan 2 00:47P
- Ops: DEGRADED (LIVE+GRADER LAG BUG).
- Lock: qf_horizons+quant_forecast OK;
  quant_forecast:610 already floored.
- Fix scope: qf_selfaudit.py ONLY
  (L530, L1639, L1656; unlocked).
- Awaiting Hammad OK to patch+test.
- MCP=OFF; recal=0/5. See MEMORY.md.

## 2027-01-01 20:04Z / Jan 2 01:04P
- Ops: HOLD (patch staged, uncommit).
- QFH=8af39ec8 OK; 12 policy PASS;
  228P/1F (worker v0!=1 triage).
- Flips: 1h 5(94.0%) 4h 2(89.0%)
  incl 424,595,753; 0 A_tgt; 1d 12/13.
- Note: 6 rows at 61.9-63.3s cluster.
- Next: review diff + worker fail.

## 2027-01-01 20:06Z / Jan 2 01:06P
- Ops: READY FOR ATOMIC QF COMMIT.
- Diff +16/-5 PASS; QFH=8af39ec8 OK.
- Worker fail=old v0 guard (unrel).
- Commit1: selfaudit+policy+docs.
- Keep non-QF & Dec29 scripts out.
