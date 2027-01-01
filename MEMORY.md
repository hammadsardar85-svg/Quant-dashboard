# Quant Forecast Memory

## Frozen-Math Audit-Only Batch

- Keep calibration and rectification in audit-only mode:
  `AUTO_CALIBRATION_ENABLED = False`,
  `RECTIFICATION_APPLY_MODE = "audit_only"`,
  `LEGACY_SIGMA_CALIBRATION_APPLY = False`, and
  `MAGNITUDE_SCALER_APPLY = False`.
- Keep frozen multipliers unchanged in Turso/DB. Desk-ledger direction must not
  override Quant Forecast drift.
- Turso credentials were not present in the development environment, so
  historical per-horizon frozen multipliers were not read or altered. Do not
  substitute fixture values or reset missing/unavailable state.
- Use close-based invalidation consistently; wick-only touches are warnings,
  not invalidations. Keep gamma regime and scale consistent across horizons.
- Keep Scenario B isolated from Scenario A scoring and activation state.
- Keep outcome grading tied to the committed forecast targets, including the
  Scenario B target in `scenario_b_plan.target.price`.
- Log worker write lag and keep successful writes below 10,000 ms.
- Remove higher-timeframe directional clamps. Child horizons use their
  unmodified `raw_net_score`; `locked_net_score` mirrors it and
  `lock_action` is `"disabled"` for audit transparency.
- Each of `1h`, `4h`, `1d`, `1w`, and `1M` is built independently; parent
  direction, scale, gamma regime, levels, and invalidation do not bridge into
  the child forecast.
- Self-repair and automatic writes are hard-disabled. Rectification proposals
  are shadows under `outcome.proposed_rectification` with `applied: false`;
  legacy sigma and magnitude scaling are also `applied: false`.
- Close-based invalidation confirmation:

  | Horizon | Confirmation rule |
  | --- | --- |
  | `1h` | 2 consecutive closed 15m candles or 1 closed 1h candle |
  | `4h` | 2 consecutive closed 1h candles or 1 closed 4h candle |
  | `1d` | 2 consecutive closed 1h candles or 1 closed 4h candle |
  | `1w` | 1 closed 1d UTC candle |
  | `1M` | 1 closed 1w UTC candle |

  Wicks only trigger caution; every confirming candle must have
  `candle_close_ms <= now_ms`.
- Do not alter GARCH(1,1) fitting, Deribit IV blending (`iv_weight = 0.35`),
  the 3,000 deterministic Monte Carlo paths, or 68/95/99.7% quantile bands.

## Target Accuracy Benchmarks (Frozen-Math Build)

- Directional accuracy: 58%-65% (reference: live 1d was 68.8% on 11/16).
- 68% band coverage: 65%-72% (theoretical 68%).
- 95% tail coverage: 93%-97%.
- Close-based invalidation: 0 wick-only invalidations; approximately 5%-12%
  tail breach rate.
- State hygiene: 0% silent sign flips, 0% auto-calibration writes
  (`applied: false`), 100% Scenario B isolation, and `write_lag_ms < 10000`.

## Framework Lock Hashes

- `core/qf_horizons.py`: `25eb0abe5418dcb25235dadffc996a1279d7c27ab9940158701fadc54b17639c`
- `core/quant_forecast.py`: `07ad08a2f85a50fcaeceaada0db0c25da7ac1c690e918c1892519bf33a06f222`
- Combined: `ba53e97c1a985847424d1253d9475cf95f25a850bcbd0402c60bbaf052aef1d2`

## 2026-12-18 Checkpoint

- Commit `5c2913deb0b03c348ad7924f4ed5ec90728e41ea`: 272/272 tests passing,
  HTF clamps removed, self-repair OFF, close-based invalidation enabled,
  and framework lock hashes pinned at `25eb0abe...` /
  `07ad08a2...` with combined SHA `ba53e97c...`.
- Legacy pre-`5c2913d` data: 1-week row Dec 14 `id=71`; 1-month row Dec 1
  `id=21` produced the `$59,580.01` target anomaly from origin
  `$59,580.00` and is not current live behavior.
- Screenshot audit: timestamps were not reversed; the close-time label in
  `STEP · PKT` made wick timestamps look visually reversed. H3 and H4 also
  showed the identical `$43,449` projected low.
- Tomorrow: collect clean post-`5c2913d` audit rows across all five horizons.
  Targets: 58–65% directional accuracy, 65–72% 68%-band coverage,
  93–97% 95%-band coverage, 0 wick-only invalidations, and
  `write_lag_ms < 10000`.

## 2026-12-18 Post-`5d231f8` Audit

- Synced `main` at `5d231f8`; `verify_framework_lock()` remains green.
- Commit `5d231f8` UI/table work and post-commit audit fixes did not change
  GARCH(1,1), Deribit IV (`iv_weight = 0.35`), 3,000 Monte Carlo paths,
  68/95/99.7% bands, or protected 1h/4h/1d math.
- Updated framework lock: `core/qf_horizons.py`
  `94bdf009d5acf8b086667ed1cb56dbdbecef3a4ab5aeb4137ba88de4f27459cc`,
  `core/quant_forecast.py`
  `07ad08a2f85a50fcaeceaada0db0c25da7ac1c690e918c1892519bf33a06f222`,
  combined `3bc0072a658be1915dbe3a5ae376ae06640da2e84030d237888bcdfb835eb0c9`.
- The 4h step table now renders each 1-hour bar as a real candle range ending
  at `end_ms`, e.g. `H1 · 05:00–06:00 PKT`, instead of treating the bar close
  label as its forward 4-hour span. It retains `HIGH/LOW/CLOSE/TYPE/VOL` and
  wick ordering `L→H` / `H→L`.
- `HIT` grading sets `mistake = None` in the outcome and the horizon audit
  summary no longer falls back to the successful-target lesson as a mistake.
- Turso credentials and `QF_UNLOCK_PASSPHRASE` are absent here. `1w` and `1M`
  were not rerun or overwritten. Legacy rows remain pending: 1-week Dec 14
  `id=71 v0` and 1-month Dec 1 `id=21 v3`. Single-run scoped rerun command:

  ```bash
  python - <<'PY'
  import asyncio
  import time
  from worker import fetch_all, open_store
  from core import qf_horizons, qf_selfaudit

  now_ms = int(time.time() * 1000)
  store = open_store()
  store.sync()
  market = qf_horizons.sanitize_spot_tick(asyncio.run(fetch_all()), now_ms)
  for horizon, legacy_id in (("1w", 71), ("1M", 21)):
      for row in store.qf_horizon_plans(horizon=horizon, limit=10000):
          if int(row.get("id") or 0) == legacy_id:
              store.update_qf_horizon_plan(
                  legacy_id, "SUPERSEDED", now_ms,
                  {"legacy_refresh": "pre-5d231f8 row superseded by scoped rerun"},
                  score=False,
              )
      payload = qf_horizons.build_horizon(horizon, market, now_ms, store=store)
      qf_selfaudit.ensure_horizon_plan(
          store, market, horizon, now_ms, prebuilt_payload=payload)
  store.sync()
  PY
  ```

- Calibration carry-forward: `build_horizon` still reads persisted
  `qf_calibration_state` through `get_calibrated_sigma_multiplier` and
  `effective_sigma_calibration`; therefore frozen values such as
  1h `0.9842` and 4h `0.9268` velocity elasticity can influence the model.
  This is carry-forward, not a repair write. No function in this audit wrote
  `qf_calibration_state` and audit-only policy remains `applied: false`.
- Worker missing-row finding: `persist_and_grade()` runs the horizon cycle on
  every pass and `ensure_horizon_plan()` creates the current 1h/4h/1d windows
  at their exact UTC anchors. A Turso result of `03:14 UTC NO ROW FOR CURRENT
  WINDOW` is consistent with a pass that did not sync/persist or a market
  availability/plan-validity rejection, not a boundary mismatch. 03:14 is inside
  the 03:00–04:00 1h window and already inside the 00:00 4h / 00:00 1d anchors.
  No 1h/4h/1d math or timing change is made.
- Gamma: `gamma.regime` is signed exactly from `net_gex_usd_per_1pct`:
  positive GEX -> `positive`, negative GEX -> `negative`, zero -> `unknown`.
- Scenario B: isolated by active-view tests and payload checks; no verified
  Scenario A level/text leak.
- Invalidation: only confirmed closed-candle rules breach; wick-only touches
  remain caution-only and unclosed candles do not confirm.
- Other category checks: 4h range label and HIT-mistake fallback were fixed.
  No additional clear bug was found in the scoped audit categories.
- Accuracy targets remain 58–65% directional, 65–72% 68%-band,
  93–97% 95%-band, 0 wick-only invalidations, and `write_lag_ms < 10000`.
- Post-audit code commit: `df69629 Fix 4h step ranges and HIT audit mistakes`.

## 2026-12-18 PKT/Step-Table UI Audit

- Synced post-`5d231f8` commits: `df69629` fixed 4h step ranges and HIT mistake
  fallback; `dffcb79` recorded that checkpoint. This UI-only follow-up remains
  append-only and changes no forecast math.
- Updated 4h step bars to show the actual 1-hour PKT interval ending at the
  bar close. `H1 · 06:00 PKT` with a high at 05:10 and low at 06:00 renders
  `H1 · 05:00–06:00 PKT`; fallback close labels never add a 4-hour span.
- Quant Forecast UI timestamps/windows/steps/clocks are PKT-only
  (`Asia/Karachi`, UTC+5). Visible UTC labels were removed from the clock and
  the Quant Forecast user-facing text; internal UTC math/storage is unchanged.
- `TYPE` labels are concise and non-breaking (`Bearish Rejection`,
  `Bearish Expansion`, `Bullish Rejection`, `Bullish Expansion`, or
  `Choppy Range`) with `L→H` / `H→L` wick order retained.
- Legacy stored rows can no longer render the `HTF bridge:`/Final destination
  bridge caption on any horizon card.
- `1w`/`1M` Turso rerun remains pending because Turso credentials and
  `QF_UNLOCK_PASSPHRASE` are absent; do not mock or force the write.
- Framework lock remains verified with `core/qf_horizons.py`
  `94bdf009d5acf8b086667ed1cb56dbdbecef3a4ab5aeb4137ba88de4f27459cc`,
  `core/quant_forecast.py`
  `07ad08a2f85a50fcaeceaada0db0c25da7ac1c690e918c1892519bf33a06f222`,
  combined SHA `3bc0072a658be1915dbe3a5ae376ae06640da2e84030d237888bcdfb835eb0c9`.
- PKT/UI follow-up commit: `75e8755 Make Quant Forecast UI strictly PKT and compact`.

## 2026-12-18 Timeframe UI Alignment Restore

- `75e8755` and its checkpoint commit `4a8fc98` caused horizontal overflow
  and vertical/mid-word wrapping (`VO`, crushed `HIGH` / `LOW` / `CLOSE`) and
  altered multi-timeframe UI alignment. Reverted only
  `ui/panels.py`, `tests/test_qf_horizons.py`, and `tests/test_local_time.py`
  to the exact `75e8755^` state. This preserves `df69629` ("Fix 4h step ranges
  and HIT audit mistakes") and all math/policy commits.
- Latest pre-revert commits: `4a8fc98` (PKT checkpoint),
  `75e8755` (PKT/compact UI), `dffcb79` (audit checkpoint), and
  `df69629` (4h step-range/HIT fix). The revert commit SHA will be appended
  after it is created.
- Turso `1w`/`1M` rerun remains pending: `TURSO_DATABASE_URL`,
  `TURSO_AUTH_TOKEN`, and `QF_UNLOCK_PASSPHRASE` are not present in this
  environment. Do not mock credentials or mutate `qf_calibration_state`.
  The legacy pre-`5c2913d` 1w and 1M rows are not confirmed replaced;
  leave `1h`/`4h`/`1d` untouched when the scoped refresh is run.
- Framework lock verified before revert: combined SHA
  `3bc0072a658be1915dbe3a5ae376ae06640da2e84030d237888bcdfb835eb0c9`;
  restoring only UI/test files does not modify locked forecast files.
- Revert commit: `91b337c Revert 75e8755 UI changes to restore aligned timeframe display`.

## 2026-12-18 Forecast Refresh and Calibration Fixes

- The QF browser view now displays only persisted current-window active rows.
  Missing rows show `Missing anchored plan — waiting for worker`; the page no
  longer builds live bundles to fill gaps.
- `audit_only` horizon builds use neutral sigma, drift, velocity-elasticity,
  and factor-weight calibration inputs without changing historical Turso state.
- Worker-side plan refusals now emit warnings with the concrete reason. Plan
  origin remains the exact window-open candle open, or the prior closed candle
  close if the exact opening candle is absent; it is not live spot. The 2%
  comparison only runs when the exact opening candle is present.
- Parent gamma/context inheritance remains dead: `build_horizon` resets
  `higher_tf_context` to `{}` before any parent reads. No gamma/context math was
  changed.
- Focused validation: 243 tests passed; `git diff --check` clean; framework lock
  verified. Lock SHA for `core/qf_horizons.py`:
  `ca7caf99c73215113ba7b8b775a2d247b71cdd1df334dbe00d169ebf681f0c4e`;
  combined SHA `36154487eebf4d53e61a971e490e0f8b56f97d56a43162e7758449d557639a94`.
- Fix commit: `e2a217340fd22852272c7808bd62ed540829f665`.

## 2026-12-18 Forecast Coherence and Grading Fixes

- Centered each skewed Student-t innovation column and normalized it to unit
  variance. The old `student - skew_tail * abs(student)` transform shifted
  the deterministic sample mean to `-0.181307` at `skew_tail=0.25`; the new
  transform keeps a centered mean while retaining negative tail skew.
- Removed the synthetic `origin ± 0.1%` final-candle pin. Deterministic 1d
  replay (`skew=10`, raw score `+0.20`, origin `$111,984.99`): the old
  uncentered MC median was `$109,737.29`, but the bullish final target was
  fabricated at `$112,096.97`; after centering, MC median, projected close,
  and exact target all agree at `$112,746.20` (bullish, directional agreement).
- Scenario A now requires `abs(raw_net_score) >= 0.10` and agreement with the
  MC median move; weak or conflicting scores are neutral. Synthetic replay:
  a `+0.054` score previously produced a directional/Scenario A hit; now it
  stays neutral and does not claim Scenario A success. A clear `+0.20` score
  with bullish MC agreement remains directional and scores Scenario A.
- Forecast payloads flag projected wicks and closes crossing their own
  invalidation, with the panel warning that closed-market-candle confirmation
  remains authoritative. `core/qf_invalidation.py` was not changed.
- Historical rectification summaries display `[HISTORICAL · applied: false]`
  in audit-only mode. Scenario text separates target percent/terminal sigma
  from velocity ratio/band sigma. Taker Delta metadata now matches its
  eight-bar calculation.
- Closed-window grading now samples `1h` candles for 1d forecasts, matching
  the frequency used to construct the 1d adaptive volatility thresholds.
- Guardrails unchanged: audit-only calibration, GARCH(1,1), Deribit IV blend
  (`iv_weight=0.35`), deterministic 3,000-path Monte Carlo, horizon
  independence, UI table layout, and clock.
- Validation: requested suite passed, **253 passed**; `git diff --check`
  clean; `verify_framework_lock()` passed.
- Updated lock: `core/qf_horizons.py`
  `06292a4e0904fa1cc554c1517e93dd89b15f0949f50ad788d9374314bbf53e58`;
  `core/quant_forecast.py`
  `07ad08a2f85a50fcaeceaada0db0c25da7ac1c690e918c1892519bf33a06f222`;
  combined SHA `bcefaa52665654817e41a5d1c263c827ffe2e156dd9b1d5cefe00525f73ea05b`.
- Turso reminder: credentials/unlock are absent, so do not mock or force
  writes. When authorized credentials are available, rerun **only `1w` and
  `1M`**; leave `1h`, `4h`, and `1d` untouched. Historical calibration rows
  must not be mutated.
- This checkpoint is included in the single fix commit; its final SHA is
  reported in the task response rather than self-recorded here.

## 2026-12-19 Strict A → B → STOPPED Contract

- Unified both Scenario A and Scenario B around one locked destination:
  Scenario A `primary_target_price == projected_close == exact_target_price`;
  Scenario B `primary_target_price == target.price == expected_close`.
  Swing highs/lows remain range references, not competing targets. The old
  directional endpoint substitution in `_sync_primary_target` caused the
  bull/bear target-close gaps.
- Same deterministic fixture before/after:
  - Before: 1h target `$111,562.45` vs close `$111,849.92` (−`$287.47`);
    4h `$112,867.29` vs `$113,442.88` (−`$575.59`);
    1d had no gap; 1w `$109,095.33` vs `$112,995.36` (−`$3,900.03`);
    1M `$122,747.66` vs `$119,002.00` (+`$3,745.66`).
  - After: A and B target-close gaps are `$0.00` for all five horizons; each
    builder payload has an empty `contract_violations` list.
- Added `validate_ab_contract`: require a valid active window and v0 anchor;
  forbid version > 0 except explicit unlocked admin recovery; enforce A target,
  exact target, and projected close equality; enforce B target and expected
  close equality (including top-level mirrors); reject Scenario A candle closes
  beyond Invalidation A; enforce Long/Short and B reversal-zone sides relative
  to invalidation; and validate legal one-way A→B→stopped transitions. B
  activation and DOUBLE FAILURE require close-confirmed A and B invalidations.
  Violations are warning-logged and surfaced on the payload/outcome.
- Scenario A target success is terminal; Scenario B views no longer expose A
  targets; DOUBLE FAILURE / contract failure renders flat with neither target
  active. Reversal zones are bounded to their invalidation side. Removed A's
  competing continuation target; options walls are labeled as reference levels.
- Automatic version sources: `ensure_horizon_plan` previously incremented the
  max version when an existing current-window row was unavailable; it now
  returns that row and requires admin recovery. The automatic double-failure
  replacement path now stops flat, and the remaining recovery helper requires
  an explicit admin flag plus verified unlock. `recalibrate_horizon_anchors_once`
  remains the explicit forced admin route. The live Turso v1–v6 rows were not
  available here, so their historical provenance is unverified.
- Guardrails unchanged: `qf_policy.py` audit-only; GARCH(1,1), Deribit IV
  `iv_weight=0.35`, 3,000 deterministic MC paths, independent horizons,
  invalidation math, UI table layout, and clock were not changed.
- Validation: requested suite **257 passed**; `git diff --check` clean;
  `verify_framework_lock()` passed. Framework lock:
  `core/qf_horizons.py`
  `d07858ea30da71cdd9fcc88a6d6914b94fc0025cc3b5b5865a2c7944f875bc06`;
  `core/quant_forecast.py`
  `07ad08a2f85a50fcaeceaada0db0c25da7ac1c690e918c1892519bf33a06f222`;
  combined SHA `6e661016c692fd5d84dab5844b42bdfdc20de046413a59ec741198c0c37a9eba`.
- Turso reminder: when authorized credentials are available, rerun only the
  active `1w` and `1M` forecasts; do not rewrite historical calibration rows
  or touch the other three horizons.

## 2026-12-20 Strict A→B Contract Completion & Accuracy Audit

- Completed the interrupted contract patch: `validate_ab_contract` accepts the
  database `row_version`, applies the maximum of DB/payload versions to the
  manual-recovery rule, and reports `legacy_unverified` in strict mode for
  pre-contract payloads. The app supplies the persisted row version and adds
  findings before rendering.
- `put_qf_horizon_plan` now inserts the authorized v0/admin-recovery row and
  supersedes all other non-SUPERSEDED rows for that horizon/window in one
  `BEGIN IMMEDIATE` transaction. The read-only duplicate query emits a warning
  for every duplicated window. Broken-row cleanup logs horizon, row id, and
  exact reason; `persist_and_grade` logs its superseded count when nonzero.
  Superseded short anchors are not automatically replaced.
- Added one muted legacy/unverified overview line for missing strict contract
  version or nonempty violations, without changing panel layout. Updated README
  to distinguish Streamlit Cloud from the external systemd worker.
- Accuracy source: `/tmp/qf_audit_report.txt`, generated **2026-12-20
  17:48 UTC**, reported backend `turso`. Turso environment credentials were
  absent during this session, so this is a supplied snapshot, not a live query;
  its latest plan write was **2026-12-18 22:48 UTC**.
  - Directional: 1h **45.7% (16/35)**, 4h **50.0% (11/22)**, 1d
    **22.2% (2/9)**, 1w **16.7% (1/6)**; 1M has no scored outcomes.
    All scored horizons are below the 58–65% benchmark.
  - 68% and 95% band coverage were `n/a` (zero reported samples); wick-only
    and close invalidation counts were both zero in the report, which is not
    enough evidence to certify the 0-wick benchmark.
  - Average `write_lag_ms`: 1h **1,485,426**, 4h **5,281,394**, 1d
    **42,529,945**, 1w **1,739,239**; every reported average exceeds 10,000.
    1w had four current rows and four active rows in the snapshot; 1M had
    seven current rows and four active rows. Treat these as audit/operations
    findings, not instructions to change forecast math.
- VM limitation: the Google VM was inaccessible for service-status/journal
  confirmation; the snapshot showed no current 1h/4h/1d rows and its last
  write timestamp above. The weekly window was due to roll at **2026-12-21
  00:00 UTC**, creating a fresh-anchor risk without a healthy external worker.
- `worker.py --once` exists, but it runs the full worker pass, not a QF-only
  writer. It can dispatch market alerts when channel secrets are present and
  can fall back to local SQLite if Turso configuration/connectivity is absent;
  therefore a GitHub Actions or Codespace one-shot is not a safe zero-spam,
  shared-store fallback as-is. No workflow or writer deployment was added.
- Focused requested suite, including audit-ledger tests: **264 passed**;
  `git diff --check` clean; `verify_framework_lock()` passed. Combined lock
  SHA: `d00f0188c1c2011a45eb158051767cf7dc7a192cc7859be7aa97e340b1b80020`.
- No GARCH/IV/MC math or `qf_policy.py` behavior changed.

## 2026-12-20 20:19 UTC - QF Rollover, Coverage & Deduplicated Snapshot

- Gate passed: direct Turso connected; `verify_framework_lock()` locked with SHA
  `d00f0188c1c2011a45eb158051767cf7dc7a192cc7859be7aa97e340b1b80020`.
  Forecast math, weights, policy, and framework lock were left unchanged.
- Deduplicated direction: 1h **16/32**, 4h **11/17**, 1d **2/5** after
  excluding the 2026-09-08 bad-price row, and 1w **1/1**. The corrected
  origin-centered band metric is
  `abs(realized_close - origin) <= (band_high - band_low) / 2`.
  For 68% bands: 1h **26/32**, 4h **15/17**, 1d **3/5**, 1w **1/1**.
  Keep these audit-only; do not tune weights or bands.
- Factor review: Open Interest hit rate **31–41%**, Funding **25% on 4h**,
  and Price Structure **31.2% on 1h**. OI score is
  `sign(momentum_return) * tanh(oi_change * 100 / 3)`, so falling price plus
  falling OI scores positive (bullish) despite deleveraging. Funding is
  contrarian `-tanh(z/2)` over the latest 48 non-null flow rows. 1h Price
  Structure uses 15m closes with up to 20 bars (~5h), longer than its forecast.
  Flow inputs have no freshness cutoff; missing/insufficient values remain
  neutral zero. Historical payloads do not store source timestamps, so stale
  data cannot be attributed row-by-row from this record.
- FRED 403 and CoinDesk 429 do not feed any of the nine QF factor scores;
  QF factors use price/volume, Gate.io BTC_USDT flow, Deribit options/gamma.
- Empty fields are by design: `directional_lock` is disabled; `gamma_pin_strike`
  is conditional on a gamma-wall pin; `locked_parent_horizon`,
  `top_down_velocity_context`, and `daily_velocity_block` are empty under
  independent horizons; `path_invalidation_warning` is conditional on a path
  crossing invalidation; `scenario_b` is optional legacy text while the
  structured plan is `scenario_b_plan`.
- The 20:00 UTC rollover initially had no 1h/4h active rows; they were
  QF-only backfilled at 20:19 UTC as id=101/id=102. Current active rows:
  1h id=101, 4h id=102, 1d id=100 (one each). Since Dec 14, unscored rows
  are 1h 88/95/98/101; 4h 86/96/99/102; 1d 72/80/83/97/100;
  1w 71/89/91/93.
  The current 1w window has four active duplicates (ids 71, 89, 91, 93);
  id=93 is the keeper candidate; ids 71/89/91 await approval to supersede.
  Current 1M has four active duplicates (ids 21, 90, 92, 94); id=94 is
  the keeper candidate; ids 21/90/92 await approval to supersede. Do not
  change Turso rows without owner approval.
- Incomplete legacy outcomes: 4h id=6 uses old `close` schema; 4h id=7 and
  1d id=8 have empty outcomes. The 1d 2026-09-08 bad-price row was excluded
  from the deduplicated direction result. No Turso cleanup was performed.
- Current active anchors: 1h id=101 (origin 46,854.1, target 46,878.94),
  4h id=102 (origin 46,854.1, target 46,897.16), and 1d id=100
  (origin 47,055.8, target 47,780.11). The new short rows were written
  about 1,143 seconds after their 20:00 open; latest scored rows still date
  to Dec 14. The 1d row was created at 19:10 UTC.
- New closed-window outcomes persist `b68_close_hit`, `b68_orig_hit`,
  `b95_close_hit`, and `b95_orig_hit`; origin flags use realized-close
  displacement from origin against half the payload-band width. Missing or
  malformed ranges are `null`; historical Turso outcomes remain untouched.
- Read-only `/tmp/qf_dedup.py` run: 1h raw/unique 35/32, direction 16/32,
  A-hit 9/32, b68 close/origin 14/32 and 26/32; 4h 23/18, direction 11/17,
  A-hit 4/17, b68 close/origin 10/17 and 15/17 (one incomplete row); 1d
  10/6, one bad-price row excluded, direction 2/5, b68 close/origin 1/5
  and 3/5; 1w 6/1, direction 1/1. This corrected the earlier origin-band
  containment metric and derives A hits from Scenario-A flags/status.
- The writer is a Google VM `quant-worker.service`, not a Codespace or
  GitHub Actions job. Last writes after Dec 18 22:48 UTC have no confirmed
  cause; VM service status/journal was not accessible. Its unit uses
  `Restart=always`; ask the VM operator to confirm/restart it.
- No `worker.py --once`, Turso cleanup, push, or framework-lock update.
  Google VM worker health remains unverified; restart/verify it for ongoing
  coverage.

## 2026-12-20 20:25 UTC - QF Closeout

- 20:19 UTC backfill wrote 1h id=101 and 4h id=102; 1d id=100 was skipped.
  Origin-centered band audit fix: commit `aacfe0b`.
- Approved Turso duplicate cleanup superseded 1w ids 71/89/91 (keeper 93)
  and 1M ids 21/90/92 (keeper 94); current active counts are one each:
  1h=101, 4h=102, 1d=100, 1w=93, 1M=94.
- Deduplicated direction scores: 1h 16/32, 4h 11/17, 1d 2/5, 1w 1/1.
  Remaining external blocker: `quant-worker.service` on the Google VM needs
  operator health-check/restart; ongoing writes are not verified.

## 2026-12-20 20:43 UTC / 2026-12-21 01:43 PKT - Deduped QF Snapshot

### 1. Mission & Fixed-Math Contract
- Goal: anchored BTC QF (1h/4h/1d/1w/1M), strict A->B, 9 factors.
- Rules: no MCP, no UI edits, no auto-recal, no secrets in logs.

### 2. Accuracy Targets vs Deduped Live Turso
- Dir target: 58-65%. 4h meets (64.7%, n=17); 1h/1d below; 1w n=1.
- B68/B95: width healthy when origin-centered; proj-ctr shifts low.

### 3. Environment & Lock State
- Repo: 0ea6d16; backend: live Turso (Store(direct=True), ~/.qf_env).
- Lock: d00f0188c1c2011a45eb158051767cf7dc7a192cc7859be7aa97e340b1b80020
- Env-key families noted at that time: DISCORD, GEMINI, TURSO (no GCP/VM).
- VM check: gcloud not installed; /opt/quant missing; no systemd.

### 4. Milestones Completed
- /tmp/qf_dedup.py ran cleanly on live Turso (all 4 scored TFs).
- Deleted 8 wrap-junk files; git status shows only M MEMORY.md.
- Locked math, weights, and UI left completely unchanged.

### 5. Deduped Audit Snapshot (from /tmp/qf_dedup.py)
- 1h (raw=35 uniq=32): DIR 16/32 (50.0%)
  b68_p=14/32 b68_o=26/32 b95_p=28/32 b95_o=31/32
  weak: PS 31.2% OI 40.6% Fund 40.6% | strong: Mom 65.6% Liq 53.1%
- 4h (raw=23 uniq=18 bad=0): DIR 11/17 (64.7%)
  b68_p=9/16 b68_o=14/16 b95_p=16/16 b95_o=16/16
  weak: Fund 25.0% OI 31.2% Liq 43.8% | strong: Mom 68.8%
- 1d (raw=10 uniq=6 bad_px=1): DIR 2/5 (40.0%)
  b68_p=1/5 b68_o=3/5 b95_p=4/5 b95_o=5/5
  weak: Mom 20.0% VA 20.0% | strong: Fund 60.0% PS 60.0%
- 1w (raw=6 uniq=1): DIR 1/1 (100%) b68/b95 1/1 (n=1 too small)
- 1M: rows=7 scored=0 cur=7/4 vel=1.0 (unscored in dedup)

### 6. Anomalies, Readiness & Next Actions
- Anomalies: 1d 09-08 origin mismatch (64297 vs 77598-79444);
  4x 1d 12-09 dupes; 1w v1-v3 dupes; CAL_TS stuck at 12-14;
  2 garbled lines in earlier MEMORY.md append (needs tidy-up).
- Writer silent since 12-18 22:48 UTC (~46h); workflows unverified.
- Readiness: Display=STALE; Auto=UNVERIFIED; Calib=HOLD (locked).
- Next: finish repo/workflow check (Sections 1-5), check who writes
  Turso, tidy 2 garbled MEMORY.md lines, inspect OI/Fund/PS lag.

## 2026-12-20 20:54 UTC / 2026-12-21 01:54 PKT - Master Handover Snapshot

### 1. Mission, Vision & Fixed-Math Contract
- Vision: high-accuracy anchored BTC Quant Forecast (1h/4h/1d/1w/1M)
  for reliable price levels and timing (strict A->B, 9 factor pillars).
- Rules: NO MCP (stalls & burns tokens), NO UI edits, NO auto-recal,
  NO secret values printed in logs/chat.
- Handover rule: paste ONLY this latest block into new chats/accounts.

### 2. Target Accuracy Benchmarks (vs Deduped Baseline)
- Dir target: 58-65% (4h meets at 64.7% n=17; 1h/1d below; 1w n=1).
- Band goals: b68 ~68%, b95 ~95% (origin-centered width check).
- Invalidation wick & write-lag ceilings: unverified (log post-fix).

### 3. Verified Environment & Lock State
- Repo: /workspaces/Quant-dashboard (origin maddymedia123-jpg)
- Branch/HEAD: main @ 68c450c (prev: aacfe0b, 93cc9d3)
- Note: uncommitted 20:43 UTC diff had stale SHA 0ea6d16; superseded.
- Lock SHA (from prior MEMORY.md; confirm via /tmp/qf_stat.py):
  d00f0188c1c2011a45eb158051767cf7dc7a192cc7859be7aa97e340b1b80020
- Env keys present (names only): DISCORD_WEBHOOK_URL, GEMINI_API_KEY,
  TURSO_DATABASE_URL, TURSO_AUTH_TOKEN (no GCP/VM keys).
- VM reality: deploy/*.service authored by Ezzam Khan (Oct-Nov 2026)
  from qaiserquant upstream. Codespace lacks gcloud, /opt/quant, gh.
- Workflows: tests.yml, auto-sync-main.yml.

### 4. What We Tried, What Failed, Stopgap & Redo Plan
- Worked:
  - 93cc9d3: persisted b68/b95 coverage outcomes for future grades.
  - aacfe0b: fixed origin-centered band audit (no history rewrite).
  - 20:19 UTC backfill: 1h id=101, 4h id=102 (1d id=100 skipped).
  - Turso dedup: active keepers 1h=101, 4h=102, 1d=100, 1w=93, 1M=94.
  - Superseded dupes: 1w ids 71/89/91; 1M ids 21/90/92.
- Failed / Blocked:
  - External writer silent since Dec 18 22:48 UTC (no VM access).
  - MCP tool calls stall chats and burn tokens -> banned for QF work.
  - Long multi-line terminal pastes wrapped & garbled bash/MEMORY.md.
  - Copilot tokens ran out -> account switch dropped chat context.
- Stopgap (NO new VM yet):
  - Build a QF-only GitHub Actions cron (dry-run first, no alerts,
    no MCP, writes live Turso via repo secrets). Do NOT run worker.py.
  - Keep locked formulas untouched while collecting clean samples.
- Redo / New VM rule: only create a VM if 24/7 book_collector.py is
  required after the GitHub Actions stopgap is live and verified.

### 5. Latest Audit Snapshot (Baseline from MEMORY.md + 20:43 UTC Diff)
- Source: live Turso reported by prior /tmp/qf_dedup.py runs.
  Band source (payload vs persisted outcome flags) & inv: unverified.
- 1h (raw=35 uniq=32): DIR 16/32 (50.0%) | A-hit 9/32
  b68 close/orig: 14/32 & 26/32 | b95 close/orig: 28/32 & 31/32
  weak: PS 31.2%, OI 40.6%, Fund 40.6% | strong: Mom 65.6%, Liq 53.1%
- 4h (raw=23 uniq=18): DIR 11/17 (64.7%) | A-hit 4/17
  b68 close/orig: 10/17 & 15/17 (20:43 diff shows 9/16 & 14/16; check!)
  b95 close/orig: 16/16 & 16/16 (20:43 diff)
  weak: Fund 25.0%, OI 31.2%, Liq 43.8% | strong: Mom 68.8%
- 1d (raw=10 uniq=6, 1 bad px): DIR 2/5 (40.0%) | A-hit unverified
  b68 close/orig: 1/5 & 3/5 | b95 close/orig: 4/5 & 5/5
  weak: Mom 20.0%, VA 20.0% | strong: Fund 60.0%, PS 60.0%
- 1w (raw=6 uniq=1): DIR 1/1 (100%, n=1 too small) | b68/b95 1/1
- 1M: rows=7 scored=0 vel=1.0 (unscored; active keeper id=94)
- Calibration: CAL_TS stuck at 12-14 (re-verify live state).

### 6. Anomalies, Readiness Verdict & Ordered Next Actions
- Anomalies: 1d 09-08 origin mismatch (64297 vs 77598-79444);
  4x 1d 12-09 dupes; 1w v1-v3 dupes; 2 garbled earlier lines;
  4h b68 discrepancy (10/17 vs 9/16); stale 0ea6d16 in 20:43 diff.
- Readiness:
  - Display/DB live: STALE (no verified writes since Dec 18 22:48 UTC)
  - Hands-off automated: NO (no confirmed active QF writer)
  - Benchmark-ready/calibrated: HOLD (locked; low post-fix samples)
- Ordered Next Actions:
  1. Run /tmp/qf_stat.py (verify lock SHA, Turso backend, last write).
  2. Commit/push MEMORY.md after verifying clean diff.
  3. Add QF-only GH Actions rollover stopgap (dry-run first, no alerts).
  4. Audit OI/Fund/PS lag & 4h b68 9/16 vs 10/17 mismatch (read-only).
  5. Skip creating a new VM unless GH Actions stopgap falls short.

## Quant Forecast Master Handover Snapshot
## 2026-12-21 21:54 UTC / 2026-12-22 02:54 PKT

### 1. Mission, Architecture & Fixed-Math Contract
- Quant-dashboard uses app.py, Streamlit, and MCP closed by user.
- Quant Forecast is isolated for 1h, 4h, 1d, 1w, 1M.
- Core files: core/qf_horizons.py, core/qf_selfaudit.py.
- Core files: core/qf_policy.py, core/framework_lock.json.
- Tables: qf_horizon_plans, qf_calibration_state.
- Sole writer: Google VM worker.
- 2-min auto-deploy from main; do not add a second timer.
- Production DB: quant-ezzyeak.
- Production host_sha10: 014ef014fc.
- Production url_sha10: 7acd5c94ef.
- Codespace reads via ~/.qf_env with mode 600 only.
- Never place token or DB URL in git or MEMORY.md.
- Retired DB quantf-maddyk sha10=fe585cafc1.
- Never touch live data in the retired DB.
- All 9 factor_attribution categories use string labels.
- Labels: "predicted correctly" or "misleading", not nested hit dicts.
- Report timestamps in UTC and PKT, where PKT is UTC+5.

### 2. Target Accuracy Benchmarks
- Report DIR hit rate for 1h, 4h, 1d, 1w, 1M.
- Report b68c/b68o/b95c/b95o from payload range_68/range_95.
- Report invalidation wick rate and write lag.
- Report hit rates for all 9 factor categories.
- Retired quantf-maddyk rating: 6.5/10, unverified live.

### 3. Verified Environment, DB Identity & Lock State
- origin/main: b2c8ba2; includes 36fa077 grading fix.
- verify_framework_lock()['locked'] = True.
- core/qf_horizons.py SHA-256:
  8af39ec8f9efe853eeb275339af038b7ddd29e0416e79a070c26e4ed07ecc874
- AUTO_CALIBRATION_ENABLED=False.
- RECTIFICATION_APPLY_MODE=audit_only.
- LEGACY_SIGMA_CALIBRATION_APPLY=False.
- MAGNITUDE_SCALER_APPLY=False.
- Old Codespace deleted; Dec 21 appends were lost.
- This snapshot restores the handover record.

### 4. Chronological Milestones
- 36fa077 fixed contract-v1 grading crashes.
- b2c8ba2 removed Scenario A close-through hard violation.
- 178/178 tests passed.
- Ezzam confirmed b2c8ba2 deployed on VM.
- VM verify time: 2026-12-21 17:25 UTC.
- Result: 0 restarts, 126 passes, 0 errors.
- Result: 0 new contract rejections.
- 1h/4h created 2-3s after open.
- No ungraded production rows remained.
- External RO scripts built in $HOME.
- sha1 hashing fixed to sha256.

### 5. Latest Live Baseline & Pending Audit
- Ezzam quant-ezzyeak baseline date: 2026-12-21.
- 1h=293, 4h=125, 1d=23.
- Latest 1h id=451.
- Live RO accuracy remains pending.
- b68c/b68o/b95c/b95o remain pending.
- 9-category rankings remain pending.
- Recent misses remain pending.
- 1w and 1d volatility rows remain pending.
- Pending: first bash ~/qf_boot.sh run.

### 6. Anomalies, Operations Health & Security
- 19:06 UTC UI screenshots showed 1h/4h missing.
- They matched retired quantf-maddyk, with act=0.
- Confirm live VM DB through the RO audit.
- First b2c8ba2 daily test: 1d rollover.
- 2026-12-22 00:00 UTC / 05:00 PKT.
- ~/qf_set_ro.sh sha1 bug fixed to sha256.
- Rotate the RO token later; it appeared in chat text.
- User next: bash ~/qf_set_ro.sh.
- Then: bash ~/qf_boot.sh.
- Commit MEMORY.md to main.
- Audit all 9 categories on quant-ezzyeak.
- Fix real accuracy/UI issues after data verification.
- Discuss accuracy improvements with the user.

### 7. Readiness Verdict
- Display/DB live=YES on VM per Ezzam.
- VM live status remains pending RO check.
- Hands-off auto=YES: sole writer and 2-min deploy.
- Benchmark-ready=HOLD pending first RO audit.

## Quant Forecast Live Checkpoint
## 2026-12-21 22:10 UTC / 2026-12-22 03:10 PKT

### 1. Verified Live Baseline
- Production DB quant-ezzyeak; host_sha10=014ef014fc.
- url_sha10=7acd5c94ef.
- 1h n295: DIR51.9 H75.9 L46.4 vT27.8.
- 1h bands: b68c47.8 b68o71.9 b95c83.7 b95o92.5.
- 1h id455 lag0.03m status SCENARIO A TARGET HIT.
- 4h n124 bandn123: DIR45.2 H55.6 L24.2 vT36.3.
- 4h bands: b68c45.5 b68o69.1 b95c80.5 b95o90.2.
- 4h id452 lag0.03m status SCENARIO A TARGET HIT.
- 1d n20 bandn19: DIR40.0 H25.0 L15.0 vT35.0.
- 1d bands: b68c36.8 b68o68.4 b95c84.2 b95o89.5.
- 1d id428 lag56.03m SCENARIO A ACTIVE.
- 1d origin46416.3 H46801.68 L46011.64.
- 1d range68 44814.21 to47974.93 width6.81%.
- 1w n2 DIR2/2 id427 SCENARIO A ACTIVE.
- 1M n0 id104 SCENARIO A ACTIVE.

### 2. 9-Category Ranked Worst to Best
- 1 Price Structure 44.9%; 1h 44.1%.
- 2 Funding 44.9%; 4h 41.2%.
- 3 Open Interest 49.5%.
- 4 Taker Delta 50.0%.
- 5 IV Skew 50.0%.
- 6 Momentum 50.0%.
- 7 Value Area 52.0%.
- 8 Dealer Gamma 52.9%.
- 9 Liquidation Pressure 54.4%.
- Combined n410.

### 3. 1d Volatility Rows
- 2026-12-21 Very High width6.81%.
- 2026-12-20 High width6.042%.
- 2026-12-19 High width5.847%.
- 2026-12-18 Very High width6.061%.
- 2026-12-17 Very High width6.408%.
- 2026-12-16 Very High width6.712%.

### 4. HTTP and UI Findings
- qf_live_ro.py uses identity, close, 64KB EOF reads.
- Added explicit UTF-8 and redacted JSON error metadata.
- HTTP live probe status200 and completion clean.
- Secret scan libsql=false; JWT=false.
- UI selection excludes only SUPERSEDED in ui/panels.py.
- ui/panels.py:1245 already accepts TARGET HIT rows.
- app.py:1509 requires exact current window.
- No status whitelist or contract rule caused 1h/4h missing.
- Existing target-hit pytest coverage passed.
- No active-plan code change was needed.
- 1h 455 target44938.29 vs origin44895.10 = +0.096%.
- 1h target hit latched at 2026-12-21 22:03:01.899 UTC.
- 4h 452 target44665.13 vs origin44790.90 = -0.281%.

### 5. Weakness Root-Cause Trace
- Price Structure uses 20-bar log return over local sigma.
- It has no sign inversion and can be structurally lagged.
- Funding uses negative z-score: high crowding predicts reversal.
- No sign inversion; likely feed/crowding-vs-continuation mismatch.
- Missing flow inputs fallback to 0.0, not stale nonzero.
- High/low grade uses 0.5% or range tolerance.
- high_hit 75.9/55.6; low_hit46.4/24.2 asymmetry remains.
- 1d projected H/L span1.70%; range68 width6.81%.
- H/L are median running extremes; range68 is terminal percentile.
- range68 center/scaling remains independent in locked math.
- Volatility tiers use realized dynamic thresholds.
- High/Very High persistence reflects thresholds and stable 1d ANN.
- CAL state sig/drf/vel is ignored while policy flags off.

### 6. Verification and Operations
- verify_framework_lock locked=true.
- core/qf_horizons.py SHA prefix8af39ec8.
- Narrow target-hit pytest: 4 passed.
- Expanded target-hit/UI pytest: 4 passed.
- origin tracks VM repository; upstream tracks legacy.
- Git remote identity not printed.
- No Turso writes, commits, or pushes occurred.
- No locked math or unrelated UI files changed.

## 2026-12-21 22:29 UTC / 2026-12-22 03:29 PKT - Recurring 1h/4h Bug Note
- Status: We are unable to debug this recurring 1h/4h missing-plan UI bug yet.
- Same symptom appeared yesterday, looked fixed, then returned at 22:03Z.
- Live quant-ezzyeak DB DOES have 1h id=455 and 4h id=452 (lag=0.03m).
- Both are SCENARIO A TARGET HIT; 1d/1w/1M are SCENARIO A ACTIVE.
- Next: repro real rows end-to-end, check cache/render/deployed host DB.

### 2026-12-21 22:33 UTC / 2026-12-22 03:33 PKT Follow-up
- Historical status note above remains as written.
- Root cause: app.py:151 cached Store without DB identity in its cache key.
- app.py:165 now keys Store by effective settings fingerprint.
- core/store.py:244 fingerprints URL and token with SHA-256 only.
- app.py:1514 no longer converts read errors into missing-worker rows.
- app.py:1525 marks stale-sync/local-backend misses unverified.
- app.py:1565-1574 shows read/sync/fallback state truthfully.
- Existing selectors accept current-window A/B target-hit and terminal rows.
- Live read-only fetch/select/UI-gate resolved all five horizons.
- Live 1h id455 and 4h id452 passed displayability and contract checks.
- Regression tests: 12 passed for cache identity, row selection, and UI errors.
- origin/main was bd74a85; workflow forwards main to upstream.
- No dashboard deploy workflow exists in this checkout.

### Confirmed Read-Only UI Config Path Correction
- This supersedes the cache-only root-cause attribution above.
- App process env, workspace .env, and Streamlit secrets were absent.
- The private ~/.qf_env existed but the QF loader did not read it.
- The dashboard therefore used its local SQLite Store for QF plans.
- app.py:114 now resolves the private QF env before app secrets.
- app.py:165 caches a dedicated QF Store by settings fingerprint.
- core/store.py:252 parses only TURSO_* lines; no shell is executed.
- core/store.py:409 supports explicit settings on Store construction.
- The QF Store is direct and readonly; queries are SELECT-only.
- All five live horizons resolve through the new Store and UI gates.
- Read/sync/local fallback errors now say unknown or unverified.
- Regression suite: 15 passed.
- Locked QF math remains unchanged.
- Correction: standard app Turso settings take precedence over ~/.qf_env.
- The private file is consulted only when env, workspace .env, and secrets
  have no complete Turso pair.
- Both settings paths normalize to a (url, token) tuple before cache use.

### 4. Chronological Milestones (Latest)
- 36fa077: fixed contract-v1 grading crash.
- b2c8ba2: allowed Scen A close-throughs; deployed on VM.
- 2026-12-21 19:54Z: saved RO quant-ezzyeak JWT (a=ro, len=348).
- Fixed ~/qf_live_ro.py HTTP EOF truncation; qf_boot.sh HTTP 200.
- Uncommitted edits (6 files, +427/-52): app.py, core/store.py,
  tests/test_app_smoke.py, tests/test_qf_horizons.py,
  tests/test_store.py, MEMORY.md. 4 new settings tests pass.
- Historical note retained: unable to debug recurring 1h/4h UI bug.

### 5. Latest Live Audit (quant-ezzyeak, 12-21 22:10Z / 03:10 PKT)
- SOURCE=LIVE_TURSO (host_sha10=014ef014fc, LEAK=false).
- 1h: 296/296 d=0 act=1 sc=295 | id=455 lag=0.03m TARGET HIT.
  DIR=51.9% SA=28.8% SB=3.4% TH=25.8% H=75.9% L=46.4%
  invA=8.5% wk=15.3% vT=27.8% | b68c=47.8% b68o=71.9%
  b95c=83.7% b95o=92.5% | id=455 tgt=+0.096% latch 22:03:01.899Z.
- 4h: 126/125 d=1 act=1 sc=124 | id=452 lag=0.03m TARGET HIT.
  DIR=45.2% SA=29.0% SB=4.0% TH=15.3% H=55.6% L=24.2%
  invA=14.5% wk=11.3% vT=36.3% | b68c=45.5% b68o=69.1% (n=123)
  b95c=80.5% b95o=90.2% | id=452 tgt=-0.281%.
- 1d: 23/21 d=2 act=1 sc=20 | id=428 lag=56.03m ACTIVE.
  DIR=40.0% SA=30.0% SB=0% TH=20.0% H=25.0% L=15.0% vT=35.0%
  b68c=36.8% b68o=68.4% b95c=84.2% b95o=89.5% (n=19).
  id=428 span=1.70% vs range_68=6.81% (44814-47975).
- 1d_VOL: 12-16 VH 7.04% | 12-17 VH 6.66% | 12-18 VH 6.31%
  12-19 H 5.87% | 12-20 H 6.08% | 12-21 VH 6.81% (0 Mod/Low days).
- 1w: 7/4 d=2 act=1 sc=2 | id=427 lag=0.05m DIR=2/2 b68o=2/2.
- 1M: 2/1 d=1 act=1 sc=0 | id=104 v=1 active; id=1 SUPERSEDED.
- CAL (inert, AUTO_CAL=False): 1h/4h/1d 12-16, 1w 12-14, 1M none.
- 9 cats combined (n=410, worst->best):
  PS 44.9% | Fund 44.9% | OI 49.5% | Mom 50.0% | IVS 50.0%
  TD 50.0% | VA 52.0% | Gamma 52.9% | LiqP 54.4% (no_pl=0,no_r68=0).

### 6. All Issues, Root Causes, Open Actions & Verdict
- KEY COLLISION (PRIMARY): QF Turso key != QD Turso key.
  VM writes quant-ezzyeak; dashboard uses shared TURSO_* keys.
  Current diff lets shared env/secrets beat ~/.qf_env (WRONG).
  Fix: QF_TURSO_* > ~/.qf_env > shared TURSO_* fallback.
- Status filter OK: only SUPERSEDED excluded; all 5 live rows pass.
- Quant weaknesses (locked math, READ-ONLY traced, NO edits):
  (1) b68c<<b68o (24-32pt gap): center/DIR bias, NOT sigma width.
  (2) PS 44.9% (20-bar lag) & Fund 44.9% (z crowding mismatch).
  (3) H>>L skew (1h 75.9/46.4%, 4h 55.6/24.2%): 0.5%/range tol.
  (4) 1d 1.70% running-extreme span vs 6.81% terminal range_68.
  (5) Fast 1h/4h TARGET HIT (id=455 +0.096% latched in 3 min).
- Open actions:
  1. Click PR #51 red X (tests.yml vs auto-sync-main.yml).
  2. Apply QF_TURSO_* > ~/.qf_env > TURSO_* fix; rerun pytest.
  3. Set QF_TURSO_* secrets on hosted app to quant-ezzyeak (RO).
  4. Check 1d rollover 2026-12-22 00:00Z / 05:00 PKT (lag < 0.5m).
  5. Push clean commit to origin/main (updates PR #51) and merge.
  6. Sync upstream/main back to origin/main post-merge.
  7. Rotate RO token once Ezzam reachable (shown in chat earlier).
  8. Plan approved accuracy upgrades (PS/Fund/DIR/1d vol).
- Verdict: Display/DB live=YES on quant-ezzyeak (split-key UI bug);
  Hands-off auto=YES (VM 2s writes); Benchmark-ready=HOLD (5.2/10).

## 2026-12-21 23:17 UTC / 2026-12-22 04:17 PKT - PR 51 Final State
- CI on bd74a85 (PR #51): 1791 pass, 1 fail, 2 xfail (Py 3.11.18).
- Lone fail: test_worker_rebuilds_an_unavailable_current_horizon.
- Cause: locked qf_selfaudit refuses replacing anchored v0 row.
- Split-key fix (uncommitted): QF_TURSO_* > ~/.qf_env > TURSO_*.
- Core files: core/store.py, app.py, tests/test_store.py,
  tests/test_app_smoke.py, tests/test_qf_horizons.py.
- Tests: 6/6 cred pass; full 1799 pass, 1 fail, 6 skip, 2 xfail.
- LOCK=True; core/qf_horizons.py SHA prefix: 8af39ec8.
- Live DB quant-ezzyeak (host_sha10=014ef014fc, RO):
  1h 295sc DIR 51.9% b68c/o 47.8/71.9% | id=455 lag 0.03m.
  4h 124sc DIR 45.2% b68c/o 45.5/69.1% | id=452 lag 0.03m.
  1d 20sc  DIR 40.0% b68c/o 36.8/68.4% | id=428 lag 56.03m.
  1w 2sc DIR 2/2 id=427 | 1M 0sc id=104 (0 dup active errors).
- 9 cats (n=410): PS/Fund 44.9% | LiqP 54.4% | Gamma 52.9%.
- Verdict: Infra 9.0/10 | Acc 5.2/10 | GO update & merge PR #51.
- Open: set QF_TURSO_* on hosted UI; check 1d 00:00Z/05:00P roll;
  rotate RO token; fix stale worker v0 test separately later.

## 2026-12-21 23:28 UTC / 2026-12-22 04:28 PKT
- Hosted QF used shared TURSO_* and selected retired quantf-maddyk.
- QF_TURSO_* was absent in hosted Streamlit; ~/.qf_env is Codespace-only.
- QF route now reports source, backend, and host_sha10.
- Shared fallback and retired DB routes now raise a red QF error.
- upstream/main is 8f63f81 and does not contain ae6b715.
- origin/main and upstream/main diverge by one commit each.
- Rotate the ten owner-listed credentials; RO Turso exposure is confirmed.
- Set hosted QF_TURSO_* to quant-ezzyeak with a read-only token.
- See APPNOTES.md for secret routing and the live-QF runbook.

## 2026-12-21 23:47 UTC / 2026-12-22 04:47 PKT
- APPNOTES.md rebuilt; the malformed duplicate MEMORY tail was removed.
- origin/main ae6b715 and upstream/main 8f63f81 diverge 1 commit each.
- Inspect 8f63f81 before merging; it merges PR #51 and only adds MEMORY.
- Load QF_TURSO_* from ~/.qf_env into hosted Streamlit Secrets.
- Target quant-ezzyeak with a read-only token.
- Rotate chat-exposed credentials; UPSTREAM_SYNC_TOKEN was not pasted.
- Readiness: Infra 9.0/10 | Acc 5.2/10 | LOCK=True (8af39ec8).
- See APPNOTES.md for routing details and the QF health runbook.

## Quant Forecast Finalized Handover (PR #53 Live)
## 2026-12-22 00:04 UTC / 2026-12-22 05:04 PKT

### 1. Mission & Fixed-Math Governance
- QF (1h/4h/1d/1w/1M) isolated math; zero MCP; no auto-recal.
- App never auto-prompts; human + analyst review logs first.
- Locked: core/qf_horizons.py, qf_selfaudit.py, qf_policy.py,
  framework_lock.json (SHA prefix 8af39ec8, LOCK=True).
- AUTO_CAL=False; RECT=audit_only; SIGMA/MAG_SCALER=False.

### 2. Verified Live Production Route
- PR #53 merged to upstream/main as dca9b77 (+401/-41, 8 files).
- Live UI caption confirmed on Streamlit Cloud:
  source=QF_TURSO_* | backend=turso | host_sha10=014ef014fc.
- Retired quantf-maddyk (fe585cafc1) no longer hit by QF UI.

### 3. Live UI Checkpoints (2026-12-22 05:00 PKT Rollover)
- All 5 tabs visible (1h/4h/1d/1w/1M); zero missing warnings.
- 4h (01:00-05:00P): Bearish, Scen A TARGET HIT, dst 44665.13.
- 1h (05:00-06:00P): Bullish, Scen A, dst 45077.03, inv 44609.

### 4. Baseline Benchmarks & Rating (Pre-Rollover 22:10Z Audit)
- Infra: 9.0/10 | Accuracy: 5.2/10 (benchmark HOLD).
- 1h 295sc DIR 51.9% b68c/o 47.8/71.9% lag 0.03m.
- 4h 124sc DIR 45.2% b68c/o 45.5/69.1% lag 0.03m.
- 1d 20sc  DIR 40.0% b68c/o 36.8/68.4% lag 56.03m.
- 9 cats (n=410): PS/Fund 44.9% | LiqP 54.4% | Gamma 52.9%.

### 5. Security, Open Items & Readiness Verdict
- ROTATE ALL EXPOSED KEYS (incl quant-ezzyeak RO JWT echoed).
- Check 1d rollover 12-22 00:00Z/05:00P (first b2c8ba2 daily).
- Run tomorrow's RO audit + logs before any math proposals.
- Fix stale test_worker_rebuilds_an_unavailable_current_horizon.
- Verdict: Display/DB live=YES | Auto VM=YES | Bench=HOLD.

## 2026-12-22 17:43Z / 22:43P Live Turso Handover

### 1. Mission & Fixed-Math Governance
- Source: live Turso quant-ezzyeak,
  host_sha10=014ef014fc.
- `LOCK=True` for core/qf_horizons.py, SHA-256 prefix `8af39ec8`;
  `LEAK=false` in `/tmp/qf_audit_report.txt`.
- Audit-only governance remains: no auto-recalibration, no self-prompt,
  and no proposal-to-write path.
- PR #53 doc state remains dca9b77; no commit or push was created.

### 2. Benchmarks vs Actuals
- 1h direction 51.0%; 4h direction 45.0%; 1d direction 50.0%.
- 68% close band coverage: 1h 48.3%, 4h 35.9%, 1d 29.2%.
- 1d rollover write lag dropped to 0.05m from 56.03m.
- The 95% close band is 83.8%, 62.6%, and 62.5% by horizon.

### 3. Ratings
- Infra 9.2/10 | Accuracy 5.0/10 | Benchmark HOLD.
- 1d lag recovery supports Infra; low b68c supports Accuracy HOLD.
- Live route, direct mode, lock, and leak checks passed.

### 4. Latest Factors, Volatility, Stops & Band Audit
- Worst/best 9-factor: 1h Price Structure 43.17% / Liquidation 53.65%;
  4h Funding 32.82% / Liquidation 49.17%;
  1d Dealer/Liquidation 33.33% / Price Structure 52.38%;
  1w OI 14.29% / Taker Delta 57.14%.
- 1D_VOL last 7d: 2026-12-16 through 2026-12-22, widths
  5.85%-7.52%, tiers High or Very High.
- Contract stopped: 469 exact_destination_miss at 08:00Z/13:00P;
  461 exact_destination_miss at 02:00Z/07:00P;
  468 exact_destination_miss at 08:00Z/13:00P;
  390 volatility_overestimate at 2026-12-19 20:00Z/01:00P.
- `b68o` formula check pending: the script consumed persisted
  `b68_orig_hit`, but `_band_origin_hit` tested
  `abs(realized_close-origin) <= half-width`, not origin-in-band.
  95% origin-distance semantics produce 98-100% here.

### 5. Open Actions
- Rotate all exposed credentials, including the quant-ezzyeak RO JWT.
- Verify Wed 2026-12-23 00:00Z / 05:00P 1d rollover and 0.05m lag.
- Hold math unchanged until a separate-window review is approved.
- Separate 1w macro/correlation and SL-TP overlay review; do not mix
  horizons or activate automatic calibration.

### 6. Verification & Handover
- Live audit source: `/tmp/qf_full_audit.py`;
  report `/tmp/qf_audit_report.txt`.
- Direct Turso, read-only Store, framework lock, and leak grep passed.
- Git state was clean when this handover was appended.

## 2026-12-22 18:10Z / 23:10P Remaining Diagnostics

### 1. Live Proof & Governance
- Live route: backend=turso, direct=True,
  host_sha10=014ef014fc.
- Framework lock: LOCK=True;
  core/qf_horizons.py SHA-256 prefix=8af39ec8.
- No worker once run, no Turso write, and no locked math edit.
- `AUTO_CALIBRATION_ENABLED` remains disabled.

### 2. CONTRACT VIOLATION Findings
- Trigger: core/qf_selfaudit.py:1739-1741 calls
  stop_on_contract_violation(); it saves `violations` in the
  outcome merge, not in the payload.
- Grading trigger: core/qf_selfaudit.py:2038-2044 also changes
  the final status and outcome when transition validation fails.
- Payload `contract_violations` is empty because these stopped
  states store the reason in `outcome.contract_violations`.
- 469 1h v0 2026-12-22 08:00Z/13:00P lag=0.03m:
  A TARGET HIT -> B TARGET HIT; exact_destination_miss.
- 461 1h v0 2026-12-22 02:00Z/07:00P lag=0.03m:
  A TARGET HIT -> B TARGET HIT; exact_destination_miss.
- 468 4h v0 2026-12-22 08:00Z/13:00P lag=0.03m:
  A TARGET HIT -> B TARGET HIT; exact_destination_miss.
- 390 4h v0 2026-12-19 20:00Z/2026-12-20 01:00P:
  lag=0.21m; A TARGET HIT -> B ACTIVE;
  volatility_overestimate.
- All four are RULE_BUG verdicts, not real forecast anomalies:
  the outcome grading is valid, but the illegal transition
  transition rule fired incorrectly or caught a stale state.

### 3. Band Formula & Clean Metrics
- Audit lines 315-340 compute `orig_hit` with
  `_band_origin_hit`, not origin containment.
- `_band_origin_hit` tests
  `abs(realized_close-origin) <= (high-low)/2`.
- `_band_contains` tests `low <= realized_close <= high`.
- This is why the old 71.9% b68o report differs from a simple
  33.0% origin-in-band reading.
- Live origin containment: 68% origin=39.7/31.0/21.1%;
  95%=100.0% for 1h/4h/1d.
- A prior 98.4% b95o sample and the live 92.7% 1h reading both
  use the persisted close-distance reading:
  with 95% width, most closes remain within half-width of origin.
- Clean, non-SUPERSEDED, scored-only table:
  1h n315 DIR51.1 HIT76 MET2 MISSED206 INV31
  b68c48.6 b68o71.1 b95c84.1 b95o92.7 H74.9 L47.9.
  4h n113 DIR45.1 HIT19 MET0 MISSED78 INV16
  b68c41.6 b68o63.7 b95c72.6 b95o83.2 H55.8 L23.0.
  1d n19 DIR47.4 HIT3 MET0 MISSED14 INV2
  b68c31.6 b68o63.2 b95c73.7 b95o84.2 H21.1 L15.8.

### 4. Context Blanks & UTC/PKT Bounds
- Newest-20 blank context:
  1h top_down20/20 daily20/20 lock20/20 gamma20/20 liq14/20.
  4h top_down20/20 daily20/20 lock20/20 gamma20/20 liq10/20.
  1d top_down17/20 daily20/20 lock16/20 gamma20/20 liq2/20.
- top_down_velocity_context=LIVE_BLANK_BUG.
- daily_velocity_block=INTENTIONAL_OPTIONAL.
- directional_lock=LIVE_BLANK_BUG.
- gamma_pin_strike=LEGACY_ONLY.
- liquidation_zones=LIVE_BLANK_BUG.
- Latest 1h/4h/1d/1w/1M window, projected H/L/C, and target_hit
  epoch-ms bounds pass UTC+PKT validation; zero double-shift.
- 1d active target_hit_ms is inside window:
  2026-12-22 02:23Z/07:23P.

### 5. Open Actions
- Accuracy, contract transition, and b68o formula remain unresolved.
- 1d Wed rollover watch: 2026-12-23 00:00Z/05:00P.
- Rotate exposed keys including the quant-ezzyeak RO JWT.
- Review 1w macro/correlation separately from SL-TP overlay.
- Do not mutate locked math or calibration state.

### 6. Verification
- Live `/tmp/qf_full_audit.py` diagnostics passed core route checks.
- `LEAK=false`; LF=true; appended lines <80 chars.
- PR #53/dca9b77 state remains unchanged; no commit or push.

## 2026-12-22 18:23Z / 23:23P Working Snapshot

### 1. Live Route & Lock
- backend=turso; direct=True; host_sha10=014ef014fc.
- verify_framework_lock(): LOCK=True.
- core/qf_horizons.py SHA-256 prefix: 8af39ec8.
- No Turso write or worker once; no math or policy edit.

### 2. Contract Root Cause
- core/qf_selfaudit.py:1720-1741 validated then refused transitions.
- 469: 08:02:02Z/13:02:02P; A HIT -> B HIT; Scenario B target
  is projected for 2026-12-22 13:45Z/18:45P.
- 461: 02:14:01Z/07:14:01P; A HIT -> B HIT; target is
  projected for 2026-12-22 12:15Z/17:15P.
- 468: 08:16:02Z/13:16:02P; A HIT -> B HIT; target is
  projected for 2026-12-22 20:10Z/01:10P.
- 390: 20:01:01Z/01:01:01P; A HIT -> B ACTIVE; target is
  projected for 2026-12-19 22:50Z/2026-12-20 03:50P.
- Exact outcome reason for all four is an illegal A-to-B transition.
- Scenario B was either recovery=true or false, but no separate
  Scenario B activation timestamp was persisted.

### 3. Five Optional Context Fields
- gamma_pin_strike: core/qf_horizons.py:3654-3655:
  OPTIONAL_SPARSE.
- daily_velocity_block: core/qf_horizons.py:3785-3788:
  OPTIONAL_SPARSE.
- top_down_velocity_context: core/qf_horizons.py:3165,
  3680; build_horizon resets context at 3123:
  INTENTIONALLY_DISABLED.
- directional_lock: core/qf_horizons.py:3659-3660:
  INTENTIONALLY_DISABLED.
- liquidation_zones: core/qf_horizons.py:3562-3564,
  3753-3754: OPTIONAL_SPARSE.

### 4. Center Bias and Clean Scored Metrics
- Clean b68c/b68o: 1h 48.6/71.1; 4h 41.6/63.7;
  1d 31.6/63.2.
- True origin in 68% band: 1h 39.7%; 4h 31.0%; 1d 21.1%.
- True origin in 95% band: 100.0% for 1h/4h/1d.
- 1h actual-minus-projected mean/median: +0.484/+0.532%.
- 1h projected-minus-origin mean/median: -0.519/-0.569%.
- 1h actual-minus-origin mean/median: -0.035/+0.008%.
- 4h actual-minus-projected: +1.444/+1.334%;
  projected-minus-origin: -1.694/-1.391%;
  actual-minus-origin: +0.083/+0.040%.
- 1d actual-minus-projected: +5.195/+4.937%;
  projected-minus-origin: -5.194/-4.654%;
  actual-minus-origin: +0.011/-0.046%.
- H/L formula uses 0.5% or range-tolerance at
  core/qf_selfaudit.py:559-564.

### 5. Open Items and Rollovers
- Rotate exposed credentials, including quant-ezzyeak RO JWT.
- 4h rollover: 2026-12-22 20:00Z / 2026-12-23 01:00P.
- 1d rollover: 2026-12-23 00:00Z / 05:00P.
- Contract transition, accuracy, and b68o formulas remain open.

## 2026-12-22 18:36Z / 23:36P Locked-Core Root Cause

### 1. Live Route and Scope
- backend=turso; direct=True; host_sha10=014ef014fc.
- verify_framework_lock(): LOCK=True; QFH=8af39ec8.
- Read-only direct Turso inspection; no code or math was changed.
- One unified math core remains the strategy; keep per-horizon
  audit sections and logs separate.

### 2. Ten-Day UTC Cohorts
- Each row: date, n, mean projected-origin %, mean actual-origin %,
  origin-in-range_68 %, direction-hit %.
- 1h:
  12-13 n24 -0.491 -0.001 16.7 54.2
  12-14 n24 -0.762 -0.164 8.3 62.5
  12-15 n24 -0.595 -0.129 12.5 62.5
  12-16 n24 -0.754 -0.022 12.5 45.8
  12-17 n24 -0.452 +0.077 41.7 50.0
  12-18 n24 -0.524 +0.085 37.5 50.0
  12-19 n24 +0.050 +0.121 100.0 58.3
  12-20 n24 -0.076 -0.055 100.0 54.2
  12-21 n24 -0.211 -0.125 100.0 54.2
  12-22 n18 -0.058 +0.004 100.0 33.3
- 4h:
  12-13 n6 -0.919 -0.002 33.3 33.3
  12-14 n6 -1.280 -0.660 0.0 83.3
  12-15 n6 -1.181 -0.512 0.0 66.7
  12-16 n6 -1.498 -0.084 16.7 50.0
  12-17 n6 -0.983 +0.308 50.0 50.0
  12-18 n6 -1.108 +0.336 33.3 50.0
  12-19 n6 +0.023 +0.486 100.0 83.3
  12-20 n6 +0.007 -0.225 100.0 50.0
  12-21 n6 -0.274 -0.499 100.0 33.3
  12-22 n4 +0.041 +0.292 100.0 50.0
- 1d:
  12-13 n1 -3.843 -0.046 0.0 100.0
  12-14 n1 -3.931 -3.916 0.0 100.0
  12-15 n1 -4.490 -3.132 0.0 100.0
  12-16 n1 -4.654 -0.582 0.0 100.0
  12-17 n1 -3.783 +1.800 0.0 0.0
  12-18 n1 -3.938 +2.011 0.0 0.0
  12-19 n1 -0.294 +2.927 100.0 0.0
  12-20 n1 -0.741 -1.359 100.0 100.0
  12-21 n1 +0.034 -2.994 100.0 100.0
  12-22 no scored row; active projection is +0.506%.
- Large 1d bearish forecasts cluster on Dec 13-18; actuals
  diverged on Dec 17-18. Threshold counts: 1d <= -2% is 15/19;
  1h <= -0.3% is 213/315.
- Older vs Dec 22 means: 1h projected/actual -0.547/-0.037%
  vs -0.058/+0.004%; 4h -1.758/+0.074% vs
  +0.041/+0.292%. Dec 22 1d has no scored cohort row.
- Newest 1d rows, open date, id, projected-origin, net drift,
  IV skew, regime:
  12-22 id457 +0.506 +0.193 7.56 bullish (unscored)
  12-21 id428 +0.034 -0.035 11.13 neutral
  12-20 id396 -0.741 -0.156 6.68 bearish
  12-19 id363 -0.294 -0.158 17.78 bearish
  12-18 id332 -3.938 -0.206 14.82 bearish
  12-17 id301 -3.783 -0.051 24.15 bearish
  12-16 id270 -4.654 -0.219 25.28 bearish
  12-15 id239 -4.490 -0.328 17.10 bearish
  12-14 id208 -3.931 -0.200 15.32 bearish
  12-13 id176 -3.843 -0.200 14.84 bearish
  `directional_lean` is absent in these payloads.

### 3. Locked Math Findings
- Net score: core/qf_horizons.py:3240-3243 clips factor score
  plus calibration drift bias.
- Per-step drift: core/qf_horizons.py:3282-3284 is
  net_score * drift_scale * velocity_expansion_factor *
  0.45 * sigma. Independent horizons set drift_scale=1.
- Log path: core/qf_horizons.py:3365-3367 adds innovations,
  per-step drift, and triggered jumps.
- Skew innovations are re-centered and variance-normalized at
  core/qf_horizons.py:177-184; skew is not a second mean drift.
- Representative endpoint is scaled to the Monte Carlo median:
  core/qf_horizons.py:3392-3422. Projected close is its last
  candle close at :3524-3525. No second origin offset is added.
- `range_68` / `range_95` are endpoint percentiles at
  core/qf_horizons.py:3566,3573-3575 and :3711-3712;
  they follow the forecast distribution, not origin-centered bands.
- Scenario A target equals projected close at
  core/qf_horizons.py:1147-1148. Distance is
  (projected_close-origin)/origin; early wick touches are clamped
  to window close by core/qf_selfaudit.py:1683-1704.
- Dec 15 benchmark remains important: screenshot at 05:33 PKT
  captured high $59,672.51, close $52,739.41, low $52,739.40,
  and invalidation $61,167.31 during the crash.
- Preserve crash sensitivity while improving non-crash accuracy.

### 4. A-HIT to B Lifecycle and Clocks
- Monitor returns terminal A-HIT rows early at
  core/qf_selfaudit.py:1617-1621.
- Grading later prioritizes invalidation breach and can choose
  Scenario B at :1994-2000; transition validation then uses the
  old A-HIT row state at :2030-2044.
- The validator correctly rejects A-HIT -> B; the grading
  lifecycle incorrectly tries it after a persisted A target latch.
- Rows 469/461 persist A target_hit_ms at 08:02:02Z and
  02:14:01Z; their scored outcomes have exact_target_touch_ms=None,
  while `scenario_b_recovery=True`.
- Current B target t_ms values are 08:52:30Z/13:52:30P
  and 02:52:30Z/07:52:30P. Windows close at 09:00Z/03:00Z.
- Therefore the reported 13:45Z/12:15Z values are not reproduced
  as UTC in current rows; actual projected B target clocks are
  within their windows. The B target inherits projected low/high
  time at core/qf_horizons.py:1124-1137.
- Commit b2c8ba2 (Dec 21 17:25Z) removed projected-candle-close
  invalidation rejection from contract validation; it did not
  change forecast formulas. Dec 22 1h/4h projections improved,
  but this alone does not establish commit causality.

### 5. Next Steps
- Design one unified math fix and walk-forward backtest before
  changing any locked core; audit each horizon separately.
- Rotate exposed credentials, including the read-only JWT.
- Watch 4h 2026-12-22 20:00Z/2026-12-23 01:00P and
  1d 2026-12-23 00:00Z/05:00P rollovers.
- No implementation, lock update, commit, or push yet.
- `LEAK=false`; no secret values are stored in these docs.

## 2026-12-22 18:48Z / 23:48P Two-Book Handover
- Live RO route verified: Turso direct, expected host fingerprint,
  `LOCK=True`, and `QFH=8af39ec8`.
- Generated [APP_AUDIT.md](./APP_AUDIT.md) for app, route,
  display, token, worker-clock, and lifecycle issues.
- Generated the read-only QF accuracy book with separate fixed-math
  cohorts for all five horizons.
- Read-only generator:
  [run_qf_audit_books.py](./scripts/run_qf_audit_books.py).
| Horizon | Dec 18 origin in r68 | Dec 19 origin in r68 |
|---|---:|---:|
| 1h | 9/24 (37.5%) | 24/24 (100%) |
| 4h | 2/6 (33.3%) | 6/6 (100%) |
| 1d | 0/1 (0%) | 1/1 (100%) |
- 1w and 1M did not open new windows on Dec 18 or Dec 19;
  no daily cliff claim is supported for those horizons.
- `id=332` was created Dec 18 00:00:02Z before the 01:33Z
  independent-horizon commit; its stored drift scale was 1.15.
- `id=363` was created Dec 19 00:00:03Z after the Dec 18
  code changes; its stored drift scale was 1.00.
- The Dec 18 -> 19 sequence also includes calibration-access,
  MC-direction, projected-close, and contract changes.
- This is a code-change boundary plus changed inputs, not proof
  of one causal commit; controlled replay is needed to isolate it.
- `id=332` sigma first step=.01283922; baseline=.01426580;
  expected step sigma=.01618526.
- `id=363` sigma first step=.01137929; baseline=.01137929;
  expected step sigma=.01274258.
- Velocity expansion changed 1.1781 -> 1.0033; net drift
  changed -0.206 -> -0.158; drift bias was 0 on both rows.
- `range_68` moved from 41675.26-44391.49 to
  44218.83-46891.88; origin moved 44816.40 -> 45717.70.
- The current drift expression multiplies by `np.asarray(sigmas)`
  at [qf_horizons.py](core/qf_horizons.py#L3284).
- Current calibration state is dated Dec 16 00:00:03Z;
  row-level calibration timestamp/source is not persisted.
- Exact rule: 1h uses 2 closed 15m or 1 closed 1h candle;
  4h/1d use 2 closed 1h or 1 closed 4h candle.
- 1w uses 1 closed daily candle; 1M uses 1 closed weekly candle.
  Wick-only touches are warnings; no extra level buffer applies.
- Draft locked-core fix: preserve A-HIT before grading selects
  B; validate A-HIT -> A-HIT as terminal.
- Close-based A -> B is already enforced; add a wick-only
  regression test when locked-core work is approved.
- Both confirmed invalidations already terminate as DOUBLE FAILURE.
- Added the requested QF hold message in
  [app.py](./app.py) and a smoke test.
- Pending: locked-core A-HIT -> B sign-off and exposed-key rotation.
- No locked file, Turso row, worker, commit, or push was changed.

## 2026-12-22 19:25Z / 2026-12-23 00:25P Handover
- Live proof: Turso, direct=True, host_sha10=014ef014fc.
- Framework lock is true; `qf_horizons.py` remains 8af39ec8.
- `b8b4c26` and `0ed9f6e` are in local history; HEAD is 0ed9f6e.
- `core/qf_selfaudit.py:1991` now preserves persisted A-HIT before
  later invalidation grading; no math, lock, or close rule changed.
- A-HIT terminal, wick-only, and close-confirmed double-failure
  coverage passed with the full 231-test focused suite.
- Generated [APP_AUDIT.md](./APP_AUDIT.md) and
- Generated [APP_AUDIT.md](./APP_AUDIT.md) and the QF accuracy book using
  [run_qf_audit_books.py](./scripts/run_qf_audit_books.py).
- Live price/timeline rows below use the report's 19:25Z snapshot.
  Active count is 1 and duplicate count is 0 for each horizon.
- 1h id482: O=45290.00 H=45429.53 L=45012.24 C=45244.32.
  r68=44933.16-45522.19; r95=44574.52-45800.51.
  A above=45710.93; B below=45290.00; target=-0.101%.
  Window 19:00-20:00Z / 00:00-01:00P; create lag=0.03m.
  H=19:52Z/00:52P; L=19:17Z/00:17P; C=20:00Z/01:00P.
  Target hit=19:03Z/00:03P; UTC/PKT offset passes.
- 4h id478: O=45538.00 H=45830.38 L=44934.86 C=45629.63.
  r68=44956.00-46233.80; r95=44245.02-46878.62.
  A below=44636.63; B above=45538.00; target=+0.201%.
  Window 16:00-20:00Z / 21:00-01:00P; create lag=0.03m.
  H=19:50Z/00:50P; L=17:00Z/22:00P; C=20:00Z/01:00P.
- 1d id457: O=45026.60 H=45832.68 L=43958.70 C=45254.56.
  r68=43600.87-46985.28; r95=41780.58-48601.99.
  A below=42670.74; B above=45026.60; target=+0.506%.
  Window Dec 22 00:00-Dec 23 00:00Z / 05:00P daily;
  create lag=0.05m. H=22:00Z/03:00P; L=08:00Z/13:00P.
  C=Dec 23 00:00Z/05:00P; target hit=02:23Z/07:23P.
- 1w id427: O=46416.30 H=50497.19 L=42700.57 C=47134.81.
  r68=42357.84-51955.81; r95=37637.16-56889.09.
  A below=39763.57; B above=46416.30; target=+1.548%.
  Window Dec 21-28 00:00Z / 05:00P; create lag=0.05m.
  H=Dec 26 08:00Z/13:00P; L=Dec 23 08:00Z/13:00P.
  C=Dec 28 00:00Z/05:00P.
- 1M id104: O=47627.80 H=50247.07 L=37138.43 C=38968.79.
  r68=29598.33-49436.36; r95=21814.84-63894.17.
  A above=66766.93; B below=47627.80; target=+3.797%.
  Window Dec 1-Jan 1 00:00Z / 05:00P; lag=14002.88m.
  H=Dec 17 17:22Z/22:22P; L and C=Jan 1 00:00Z/05:00P.
- Strict timeline result: H/L clocks are inside their windows.
  Projected C equals window close on all horizons, so strict
  interior checks fail; all UTC-to-PKT deltas are exactly +5h.
- 1M price check also fails: target direction/order and target
  versus projected close do not match. No new contract violations
  were found since Dec 22 18:36Z.
- Factor checks: no null, NaN, or missing scores in newest rows.
  No stuck category in 1h/4h/1d/1w; 1M has one row only.
- Dec 19+ scored cohorts, ordered 1h / 4h / 1d:
  n=91/22/3; DIR=50.5/54.5/66.7%; HIT/MET/MISSED/INV=
  28/0/58/5, 6/0/13/3, 1/0/2/0.
  b68c=73.6/77.3/66.7%; b68o-half=75.8/72.7/66.7%;
  origin-in-r68=100/100/100%; b95c=91.2/95.5/100%.
  H=79.1/59.1/0%; L=71.4/31.8/33.3%.
  projected-origin=-0.076/-0.059/-0.334%;
  actual-origin=-0.009/-0.012/-0.475%.
  Dec 19+ 1w/1M have no scored rows.
- Prepare a PR from this uncommitted lifecycle fix; consolidate
  `b8b4c26` only if needed. Do not deploy before review.
- [NOT SOLVED] Key rotation, deployment, strict clock findings,
  1M price checks, and broader accuracy remain open.

## 2026-12-22 19:44Z / 2026-12-23 00:44P Edge Handover
- `scripts/run_qf_audit_books.py` now accepts H/L/C timestamps
  on inclusive window boundaries and retains the +5h check.
- Live clock summary: 1h/4h/1d/1w PASS; 1M clocks PASS with
  its 14002.88m creation lag still reported.
- 1M id104 version1 was created 2026-12-10 17:22Z/22:22P.
  Origin=47627.80; projected close=38968.79;
  range_68=29598.33-49436.36.
- Top-level primary_target_price=49436.36; exact target=38968.79.
  `scenario_a_plan` is absent; stored `scenario_a` target is
  38968.79 BEARISH. `scenario_b_plan` target is 70044.09 BULLISH.
- Status is SCENARIO A ACTIVE; expires 2027-01-01 00:00Z/05:00P.
  Verdict: LEGACY_PRE_DEC18_ROW, not LIVE_GENERATOR_BUG.
- Current `qf_horizons.py:1147` derives the Scenario A primary
  target from projected close; the stored row predates Dec 18.
- Tail rates below are lower/upper breaches, as percentages.
  Targets are about 16% each for 68%, and 2.5% each for 95%.

|H|cohort|n|68lo/hi %|95lo/hi %|
|---|---|---:|---|---|
|1h|pre-Dec 19|225|6.7/55.1|1.3/17.3|
|1h|Dec 19+|91|13.2/13.2|3.3/5.5|
|4h|pre-Dec 19|91|5.5/53.8|0.0/22.0|
|4h|Dec 19+|22|13.6/9.1|0.0/4.5|
|1d|pre-Dec 19|16|6.2/62.5|0.0/18.8|
|1d|Dec 19+|3|0.0/33.3|0.0/0.0|

- Fee-net return: projected direction, entry=origin, exit=realized
  close, less 10 bps round-trip fee.
- High conviction: >=0.30% absolute forecast move on 1h/4h;
  >=1.00% on 1d.
- Columns: ALL n/win%/mean bps/PF; HIGH n/DIR%/win%/mean/PF.

|H|cohort|ALL n/win/mean/PF|HIGH n/DIR/win/mean/PF|
|---|---|---|---|
|1h|pre-Dec 19|225/43.6/-5.4/.804|203/51.7/43.3/-5.2/.808|
|1h|Dec 19+|91/33.0/-14.3/.503|11/27.3/9.1/-30.4/.012|
|4h|pre-Dec 19|91/50.5/5.6/1.089|87/41.4/49.4/1.7/1.026|
|4h|Dec 19+|22/31.8/-23.0/.592|4/25.0/0.0/-78.8/0.000|
|1d|pre-Dec 19|16/50.0/68.4/1.487|16/43.8/50.0/68.4/1.487|
|1d|Dec 19+|3/33.3/-162.1/.206|0/NA/NA/NA/NA|

- Dec 19+ does not pass tradable net edge on any measured horizon.
- [SOLVED] Local A-HIT -> B lifecycle fix awaits PR.
- [NOT SOLVED] Key rotation remains deferred by user.

## 2026-12-22 20:00Z / 2026-12-23 01:00P Live Audit
- Read-only snapshot captured at 20:09Z/01:09P via verified Turso route.
- `backend=turso`, `direct=True`, host fingerprint matched.
- `LOCK=True`; `qf_horizons.py` SHA prefix remains `8af39ec8`.
- Rollover refers to 2026-12-22 20:00Z / 2026-12-23 01:00P.

|H|id|window open UTC / PKT|lag m|status|active|dups|
|---|---:|---|---:|---|---:|---:|
|1h|484|Dec 22 20:00Z / Dec 23 01:00P|0.06|A TARGET HIT|1|0|
|4h|483|Dec 22 20:00Z / Dec 23 01:00P|0.06|A ACTIVE|1|0|
|1d|457|Dec 22 00:00Z / Dec 22 05:00P|0.05|A TARGET HIT|1|0|
|1w|427|Dec 21 00:00Z / Dec 21 05:00P|0.05|A ACTIVE|1|0|
|1M|104|Dec 01 00:00Z / Dec 01 05:00P|14002.88|A ACTIVE|1|0|

- No new `CONTRACT VIOLATION` rows since Dec 22 20:00Z.
- Regime cohorts use deduplicated non-SUPERSEDED scored rows.
- DIR is direction-hit rate; gross is signed return in bps.
- Maker/taker net subtract fixed 4/10 bps from mean gross bps.

|H|cohort|group|n|DIR%|gross|maker4|taker10|
|---|---|---|---:|---:|---:|---:|---:|
|1h|pre|neutral|6|66.7|-40.0|-44.0|-50.0|
|1h|pre|bullish+bearish|219|50.7|5.8|1.8|-4.2|
|1h|Dec 19+|neutral|23|65.2|-26.0|-30.0|-36.0|
|1h|Dec 19+|bullish+bearish|69|44.9|2.6|-1.4|-7.4|
|4h|pre|neutral|2|100.0|48.3|44.3|38.3|
|4h|pre|bullish+bearish|89|41.6|14.9|10.9|4.9|
|4h|Dec 19+|neutral|8|75.0|-54.8|-58.8|-64.8|
|4h|Dec 19+|bullish+bearish|15|40.0|8.4|4.4|-1.6|
|1d|pre|neutral|0|NA|NA|NA|NA|
|1d|pre|bullish+bearish|16|43.8|78.4|74.4|68.4|
|1d|Dec 19+|neutral|1|100.0|-299.4|-303.4|-309.4|
|1d|Dec 19+|bullish+bearish|2|50.0|-78.4|-82.4|-88.4|

- Directional volatility gate: score below 0.10 is neutral; zero or
  opposing Monte Carlo median also selects neutral (`qf_horizons.py:168`).
- `_direction_from_drift` uses a 0.05 deadband (`qf_horizons.py:158`).
- Neutral primary targets use projected close and side `NEUTRAL`
  (`qf_horizons.py:214`); skip-neutral above is analysis only.
- Dec 19+ 1d has only three valid outcomes; no trading conclusion.

|H|cohort|volatility regime|n|DIR%|gross|maker4|taker10|
|---|---|---|---:|---:|---:|---:|---:|
|1h|pre|IV CRUSH / OVERPRICED|91|53.8|7.2|3.2|-2.8|
|1h|pre|NORMAL|0|NA|NA|NA|NA|
|1h|pre|VOL EXPANSION|134|49.3|2.8|-1.2|-7.2|
|1h|Dec 19+|IV CRUSH / OVERPRICED|48|56.2|0.9|-3.1|-9.1|
|1h|Dec 19+|NORMAL|5|20.0|4.6|0.6|-5.4|
|1h|Dec 19+|VOL EXPANSION|39|46.2|-12.5|-16.5|-22.5|
|4h|pre|IV CRUSH / OVERPRICED|26|46.2|-28.9|-32.9|-38.9|
|4h|pre|NORMAL|0|NA|NA|NA|NA|
|4h|pre|VOL EXPANSION|65|41.5|33.4|29.4|23.4|
|4h|Dec 19+|IV CRUSH / OVERPRICED|14|50.0|19.3|15.3|9.3|
|4h|Dec 19+|NORMAL|1|0.0|-26.2|-30.2|-36.2|
|4h|Dec 19+|VOL EXPANSION|8|62.5|-69.5|-73.5|-79.5|
|1d|pre|IV CRUSH / OVERPRICED|1|0.0|532.3|528.3|522.3|
|1d|pre|NORMAL|0|NA|NA|NA|NA|
|1d|pre|VOL EXPANSION|15|46.7|48.2|44.2|38.2|
|1d|Dec 19+|IV CRUSH / OVERPRICED|1|100.0|135.9|131.9|125.9|
|1d|Dec 19+|NORMAL|0|NA|NA|NA|NA|
|1d|Dec 19+|VOL EXPANSION|2|50.0|-296.1|-300.1|-306.1|

- Shared fixed factor math and base weights remain unchanged.
- Price Structure is close-to-close trend-following, normalized over
  5-20 bars (`qf_horizons.py:845-850`); not a sign inversion.
- Funding is contrarian `-tanh(z/2)` (`qf_horizons.py:826`).
- Value Area follows price relative to POC, not mean-reversion
  (`qf_horizons.py:799-801`).
- Liquidation Pressure is short-minus-long liquidation imbalance
  (`qf_horizons.py:841`).
- Base weights: Price Structure 2%, Funding 14%, Value Area 19%,
  Liquidation Pressure 2%.
- Attribution normalizes multiplier-adjusted weights; contribution is
  score times normalized weight (`qf_horizons.py:862-871`).
- Net score sums factor contributions, adds drift bias, then clips
  (`qf_horizons.py:3238-3244`).

|Factor|base|mean effective|nonfinite|inversions|
|---|---:|---:|---:|---:|
|Momentum|19.00%|19.56%|0|0|
|Value Area|19.00%|19.84%|0|0|
|Taker Delta|19.00%|18.27%|0|0|
|Open Interest|14.00%|13.57%|0|0|
|Funding|14.00%|13.26%|0|0|
|IV Skew|9.00%|9.40%|0|0|
|Dealer Gamma|2.00%|2.03%|0|0|
|Liquidation Pressure|2.00%|2.08%|0|0|
|Price Structure|2.00%|1.98%|0|0|

- Integrity covers 450 scored rows per category across 1h/4h/1d.
- Current 1h Dec 19+ Price Structure: 34.8% raw hit,
  -14.2 signed gross bps; inversion diagnostic is 65.2%, +14.2 bps.
- Current Funding signed gross bps were negative in all four
  1h/4h pre/Dec 19+ buckets: -7.8, -0.6, -17.6, -3.0.
- Liquidation Pressure was positive in all four buckets:
  +2.5, +6.0, +16.3, +14.1 gross bps.
- Earlier attribution snapshot recorded Price Structure hit rates
  35.2%/22.7% and pre-Dec 19 IV Skew at 93.8%/96.7%.
- Earlier 1h Dec 19+ chase sample: prior returns aligned 100%;
  actual direction hit was 27.3% on 11 high-conviction rows.
- Interpretation remains a sample/regime diagnostic, not causal proof.
- [SOLVED] Local lifecycle fix remains `e9bb71f`, pending PR/deploy.
- [NOT SOLVED] Directional edge and deployment remain open.
- [NOT SOLVED] Key rotation remains deferred; no credential printed.

## 2026-12-22 21:20Z / 2026-12-23 02:20P QF Pump Audit Log
### 1. Mission & Fixed-Math Contract
- Keep QF (1h/4h/1d/1w/1M) math and framework LOCKED.
- Only fix proven gaps in math/inputs after log review.
### 2. Target Benchmarks vs Live Status
- Dec 19+ bands held well overall (1h b68c=73.6/b95c=91.2,
  4h b68c=77.3/b95c=95.5) before tonight's +4.30% 4h jump.
- Tonight exposed a large-move miss: 4h/1d targets ~10x small.
### 3. Verified Environment & Lock State
- origin/main: ec76f76 (includes e9bb71f); upstream PR pending.
- Live Turso quant-ezzyeak (direct=True); LOCK=True; QFH=8af39ec8.
### 4. Completed / Logged Now
- Logged 21:09Z/02:09P pump audit (zero math or code edits).
### 5. Live 21:09Z / 02:09P Snapshot (BTC=$47,288.20)
- 1h id=485: bullish A HIT $47,180; r68 $47,543; r95 $47,947.
- 4h id=483: bullish A HIT $45,608; r95 $46,819 (BROKE +$469).
- 1d id=457: bullish A HIT $45,255; r68 $46,985; r95 $48,602.
- 1w id=427: bullish A HIT $47,135; r68 $51,956; r95 $56,889.
- 1M id=104: legacy Dec 10 v1; r68 $29,598-$49,436.
- Zero new CONTRACT VIOLATION or DOUBLE FAILURE since 20:00Z.
- All 9 factor categories finite (CATS_BAD=[] on 5 horizons).
### 6. Open Items & Readiness Verdict
- Display/DB: LIVE. Automated: READY (1h 03:00P; 4h/1d 05:00P).
- Benchmark-ready: HOLD math changes until /tmp/qf_pump_audit.py
  checks stored sigma, velocity_expansion_factor, and r95 breaks.
- Pending: merge upstream PR, review plain-English line-1 text.

## 2026-12-22 21:37Z / 2026-12-23 02:37P Pump Gap Audit
### 1. Mission & Fixed-Math Contract
- Keep QF (1h/4h/1d/1w/1M) locked; only fix proven gaps.
### 2. Target Benchmarks vs Live Results
- 1h id=484 out_H=$47,088.20 broke r95 ($46,064.16) by +$1,024.
- 4h id=483 missed +4.30% squeeze (A=$45,608, r95=$46,819).
- 1d id=457 broke r68 ($46,985), inside r95 ($48,602).
- 1w id=427 proj H=$50,497 covered the move cleanly.
### 3. Verified Environment & Lock State
- origin/main: ec76f76; local QF note updates were pending review.
- Live Turso quant-ezzyeak (direct=True); LOCK=True; QFH=8af39ec8.
### 4. Completed (Read-Only, Zero Code Edits)
- Ran /tmp/qf_pump_audit.py on 1h 484/485, 4h 483, 1d 457, 1w 427.
- Confirmed exact fa_net: 0.307, 0.420, 0.291, 0.193, 0.125.
- Confirmed calibration_drift_bias=0.0 across all 5 horizons.
### 5. Key Snapshot Findings (21:09Z / 02:09P)
- velocity_expansion_factor=1.0 on ALL 5 rows, including
  1h id=485 during VOL EXPANSION (iv_rv_spread=-0.3388).
- 1h id=484 & 4h id=483 shared iv_ann=52.62%, iv_rv=+0.0403.
- 1h id=485 saw iv_ann jump to 64.81%, iv_rv=-0.3388.
- Script bug noted: R95_BREAK printed n=0 (used actual_close).
### 6. Open Items & Readiness Verdict
- Display/DB: LIVE. Automated: READY (1h 03:00P; 4h/1d 05:00P).
- Math review: run /tmp/qf_gap_check.py (real r95 breaks and
  velocity_expansion_factor code/history check) before any fix.
- Pending: upstream PR merge (ec76f76); plain line-1 review.

## 2026-12-22 22:48Z / 2026-12-23 03:48P Full Bounce Handover

### 1. Mission & Fixed-Math Contract
- Quant Forecast covers `1h`, `4h`, `1d`, `1w`, and `1M` with one locked
  math path and nine shared factor categories.
- Audit only. No math, weights, formulas, calibration, or locked code changed.

### 2. Target Benchmarks vs Live Actuals
- Live BTCUSDT peak since 20:00Z: `$49,580.00` (Binance Futures API);
  captured at 23:13Z / 04:13P, current `$48,408.10`.
- Main misses: pre-peak `1h id=486`, `4h id=483`, and `1d id=457` exceeded
  projected highs and r95 ceilings. `1w id=427` projected H=`$50,497.19`
  covered the peak. Legacy `1M id=104` r68 ceiling `$49,436.36` was exceeded
  by `$143.64`; its r95 ceiling held.
- Historical Dec19+ DIR / neutral RANGE: 1h `47.2% / 65.2%` (n=72/23),
  4h `40.0% / 75.0%` (n=15/8), 1d `50.0% / 100%` (n=2/1), 1w no scored
  sample, 1M no scored sample. 1d/1w/1M evidence is small or absent.
- Full historical gross, fee-adjusted bps, bands, and category results are in

### 3. Verified Environment & Lock State
- Live Turso route verified `backend=turso`, `direct=True`,
  `host_sha10=014ef014fc`; all reads used `readonly=True, direct=True`.
- `verify_framework_lock()['locked']=True`; `core/qf_horizons.py`
  SHA-256 prefix `8af39ec8`.
- Binance Futures API returned HTTP 200 for 1h/15m candles and ticker.

### 4. Completed Milestones
- One complete read-only extraction covered five horizons, all nine factors,
  recent rows, historical cohorts, and peak-relative overshoots.
- Corrected close extraction used `ab._close_price(outcome)`.
- No worker run, Turso write, code edit, recalibration, commit, or push.
- All active horizon counts were one with zero duplicates; no new contract
  violation or double failure since 20:00Z.

### 5. Latest Audit Snapshot: All Horizons & Categories

|H|pre-Dec19 n / DIR / gross bps|Dec19+ n / DIR / gross bps|neutral RANGE pre / post|c68 / c95 post|wick68 / wick95 post|
|---|---|---|---|---|---|
|1h|225 / 50.7% / +5.75|95 / 47.2% / +12.41|66.7% / 65.2%|71.6% / 89.5%|42.1% / 86.3%|
|4h|91 / 41.6% / -5.63|23 / 40.0% / +8.41|100% / 75.0%|78.3% / 95.7%|43.5% / 91.3%|
|1d|16 / 43.8% / +75.10|3 / 50.0% / -78.39|NA / 100%|66.7% / 100%|33.3% / 100%|
|1w|2 / 100% / +163.52|0 / NA|NA / NA|NA|NA|
|1M|0 / NA|0 / NA|NA / NA|NA|NA|

- 1h category readout (pre / Dec19+): achieved Momentum, IV Skew, Dealer
  Gamma, Liquidation Pressure / Momentum, Taker Delta; lost Funding, Price
  Structure / Open Interest, Funding, IV Skew, Price Structure; all other
  categories are mixed by hit-rate vs signed gross.
- 4h: achieved Momentum, Value Area, Dealer Gamma, Liquidation Pressure,
  Price Structure / Taker Delta; lost Taker Delta, Funding / Momentum, Open
  Interest, Funding, IV Skew, Dealer Gamma, Price Structure; remaining
  categories are mixed.
- 1d: achieved Taker Delta, IV Skew, Price Structure / none established;
  lost Funding / only Momentum lost post-Dec19, remaining categories mixed
  at n=2. 1w: achieved Value Area, Taker Delta, IV Skew; lost Open Interest,
  Funding, Dealer Gamma; remaining mixed at n=2. 1M: no graded category
  outcome; live `id=104` scores are recorded in the audit.
- Band-flag audit: pre-Dec19 outcomes contain no stored b68/b95 close flags;
  Dec19+ eligible rows contain both flags. Payload-recomputed band membership
  matched all present flags (zero mismatches); this is distinct from `b68o_half`.
- Exact 1h miss: `id=486` A target `$48,144.29` hit at 22:03Z; peak `$49,580`
  printed at 22:15Z. Its H=`$48,469.50`, r68 ceiling `$48,475.87`, and r95
  ceiling `$48,845.26` were exceeded by `$1,110.50`, `$1,104.13`, and
  `$734.74` respectively. 4h r95 break=`$2,761.08`; 1d r95 break=`$978.01`.
- Velocity evidence: 1h `id=486` ratio `6.6021`, align `-0.1983`, sigma
  log-ratio `+0.1509`, signal `0`, expansion `1.0`, parent context `{}`.
  Helper gates expansion with `max(0, align_score)`; negative alignment, not
  low velocity or delayed input, zeroed the signal. Drift remains
  `net_score * 1.0 * 1.0 * 0.45 * sigmas`; id=486 net score was `0.358`.
### 6. Anomalies, Operations Health, Tomorrow's Priority & Readiness
- Stale legacy row: `1M id=104 v1`, create lag `14,002.88m`; one active row,
  not a new duplicate. No other active window was missing or stale.
- **MAIN MISS: Unforecasted bounce to `$49,xxx` — inspect exact velocity/sigma/drift/post-hit-target gaps with locked math held until human approval.**
- Requested-reference next run: `1h` 23:00Z / 04:00P; `4h` and `1d`
  00:00Z / 05:00P. Extraction completed after the 1h rollover; at capture,
  `1h id=487` was active and next `1h`, `4h`, `1d` boundaries are 00:00Z /
  05:00P.
- Readiness: Display/DB LIVE; Hands-off automated. Benchmark-ready: **NO**;
  hold live math until reviewed tomorrow.
### Tomorrow Start Checkpoint (23:26Z / 04:26P)
- Binance Futures spot at closeout check: `$48,181.70`; session peak remains
  `$49,580.00` at 22:15Z / 03:15P.
- Decision: **Stop live-trading 1h/4h QF direction; pause UI/DB chasing.**
  Tomorrow focus strictly on the three-item read-only-first queue in
  [QF_ACCURACY_AUDIT.md](./QF_ACCURACY_AUDIT.md), especially
  `qf_horizons.py:757` where `max(0, align_score)` muted velocity expansion.
- Keep `LOCK=True`, QFH `8af39ec8`, and `1M id=104` flagged legacy.
- Grade the final 4h id=483 and 1d id=457 closes after the 00:00Z / 05:00P
  rollover.
- Papu is separate: see [PAPU_NOTES.md](./PAPU_NOTES.md) and [PAPU_MEMORY.md](./PAPU_MEMORY.md).

### 2026-12-27 17:12Z / 22:12P — Dec 23-27 Queue Review (RO)
- Route/lock: live Turso (direct=T, ro=T), LOCK=T, QFH=8af39ec8.
- Live BTCUSDT: $49,916.10 (Binance Futures HTTP 200).
- Settled Dec 22-23: 4h 483, 1d 457, 1h 484-486 all DIR=T, A=T.
  4h 483 high +5.90% > r95 (+572.8 bps); 1d 457 r95 close IN.
- Ops Dec 23-27: 1h 114/114, 4h 29/29, 1d 5/5; 0 miss/dup/viol.
  Max lag: 1.04m/0.20m/0.06m. >1% r95 brk: 4h id=535 (+1.37%).
- Band flags: 145/145 log b68/b95_close_hit; cal_state absent.
- 1h Dec23-27: c68=79.6% c95=97.3%; skip maker4=-2.9 (PF4=0.85).
- 4h Dec23-27: c68=78.6% c95=96.4%; skip maker4=+12.1 (n=21).
  Dec19-27 4h skip n=37 (ex-483 gross=+12.9, maker4=+8.9 bps).
- 4h Funding/IV/Gamma flipped positive; Price Struct bled all 3.
- Shadow vr>=1.10 expands 34-42% (over-widens calm); hold lock.
- 1M id=104 A_tgt=$49,436 conflicts w/ proj C=$38,969 (legacy).
- Next: 1) approve display-only R95 BREAK->HTF MAGNET (app.py);
  2) offline candle replay w/ shock-only vr gate + inspect 4h 535;
  3) commit 5 MD files & PR; keep 1h live paused; 4h n=37->40.

## 2026-12-27 17:21Z / 22:21P — QF Handover Snapshot (RO)
### 1. Mission & Fixed-Math Contract
- Anchored QF (1h/4h/1d/1w/1M), A->B contract, 9 factors.
- Zero auto-recalibration; math locked until proof + approval.
### 2. Target Accuracy Benchmarks vs Current
- Bands Dec23-27: 1h 79.6%/97.3%, 4h 78.6%/96.4% (MET/WIDE).
- 1d Dec23-27: 75.0%/100% (n=4, small sample).
- Edge goal (skip-neutral >fees, n>=40): 1h NO; 4h n=37/40.
- Write lag ceiling met: max 1.04m / 0.20m / 0.06m.
### 3. Verified Environment & Lock State
- HEAD=ec76f76; dirty: 5 MD files only (no code edits).
- Live Turso (ro=T, direct=T), LOCK=T, QFH=8af39ec8.
- BTCUSDT=$49,916.10 (Binance Futures HTTP 200 at 17:12Z).
- Outcome flags: b68/b95_close_hit=145/145; cal_state=0/145.
- Auto-correction: NONE run (drift_bias=0 on Dec22; recheck
  Dec23-27 drift_bias + qfh:752-763 raw repr next pass).
### 4. Completed Milestones
- Graded Dec22-23 pump: 1h 484-486, 4h 483, 1d 457 DIR/A=T.
- Replayed 601 rows: 0 baseline EF mismatches vs stored.
- Verified Dec19-27 factors; 4h rotated, Price Struct bled.
- Intentionally left unchanged: all math, weights, UI, lock.
### 5. Latest Audit Snapshot (Live Turso, 17:12Z)
- 1h Dec23-27 (n=113): w95in=90.3%, wid=2.33%, skip n=84:
  gross=+1.1, maker4=-2.9, taker10=-8.9, PF4=0.85; neut=93.1%.
- 4h Dec23-27 (n=28): w95in=92.9%, wid=5.13%, skip n=21:
  gross=+16.1, maker4=+12.1, taker10=+6.1, PF4=1.36; neut=71%.
- 4h Dec19-27 skip n=37: +24.0 maker4 (ex-483: +8.9 maker4).
- 1d Dec19-27 skip n=7: +108.7 maker4 (n small). 1w: 0 scored.
- 1M id=104 (legacy): A=$49,436 vs projC=$38,969 (exp Jan 1).
- Active: 1h 635 (A-HIT), 4h 633, 1d 612, 1w 427 (A-HIT).
### 6. Anomalies, Health, Next Actions & Verdict
- Dec23-27 ops: 0 miss/dup/viol/dbl-fail; CATS_BAD=none.
- >1% r95 brk: 1h none, 1d none, 4h id=535 (+1.37%).
- Blocker: payloads lack unrounded net_score/sigmas (0/601).
- Next: 1) Copilot pass (id=535 + shock vr>=2/2.5 + drift_bias
  + app.py R95 BREAK->HTF MAGNET skip 1M 104); 2) commit 5 MD
  & PR; 3) track 4h to n=40 & optional cal_state/net_score log.
- Verdict: DB/Display=LIVE | Auto=READY (1h 23:00P, 4h 01:00P,
  1d/1w 05:00P) | Tradable=NO 1h, WATCH 4h (n=37/40), HOLD math.

## 2026-12-27 17:21Z / 22:21P — QF Handover Snapshot (RO)
### 1. Mission & Fixed-Math Contract
- Anchored QF (1h/4h/1d/1w/1M), A->B contract, 9 factors.
- Zero auto-recalibration; math locked until proof + approval.
### 2. Target Accuracy Benchmarks vs Current
- Bands Dec23-27: 1h 79.6%/97.3%, 4h 78.6%/96.4% (MET/WIDE).
- 1d Dec23-27: 75.0%/100% (n=4, small sample).
- Edge goal (skip-neutral >fees, n>=40): 1h NO; 4h n=37/40.
- Write lag ceiling met: max 1.04m / 0.20m / 0.06m.
### 3. Verified Environment & Lock State
- HEAD=ec76f76; dirty: 5 MD files only (no code edits).
- Live Turso (ro=T, direct=T), LOCK=T, QFH=8af39ec8.
- BTCUSDT=$49,916.10 (Binance Futures HTTP 200 at 17:12Z).
- Outcome flags: b68/b95_close_hit=145/145; cal_state=0/145.
- Auto-correction: NONE run (drift_bias=0 on Dec22; recheck
  Dec23-27 drift_bias + qfh:752-763 raw repr next pass).
### 4. Completed Milestones
- Graded Dec22-23 pump: 1h 484-486, 4h 483, 1d 457 DIR/A=T.
- Replayed 601 rows: 0 baseline EF mismatches vs stored.
- Verified Dec19-27 factors; 4h rotated, Price Struct bled.
- Intentionally left unchanged: all math, weights, UI, lock.
### 5. Latest Audit Snapshot (Live Turso, 17:12Z)
- 1h Dec23-27 (n=113): w95in=90.3%, wid=2.33%, skip n=84:
  gross=+1.1, maker4=-2.9, taker10=-8.9, PF4=0.85; neut=93.1%.
- 4h Dec23-27 (n=28): w95in=92.9%, wid=5.13%, skip n=21:
  gross=+16.1, maker4=+12.1, taker10=+6.1, PF4=1.36; neut=71%.
- 4h Dec19-27 skip n=37: +24.0 maker4 (ex-483: +8.9 maker4).
- 1d Dec19-27 skip n=7: +108.7 maker4 (n small). 1w: 0 scored.
- 1M id=104 (legacy): A=$49,436 vs projC=$38,969 (exp Jan 1).
- Active: 1h 635 (A-HIT), 4h 633, 1d 612, 1w 427 (A-HIT).
### 6. Anomalies, Health, Next Actions & Verdict
- Dec23-27 ops: 0 miss/dup/viol/dbl-fail; CATS_BAD=none.
- >1% r95 brk: 1h none, 1d none, 4h id=535 (+1.37%).
- Blocker: payloads lack unrounded net_score/sigmas (0/601).
- Next: 1) Copilot pass (id=535 + shock vr>=2/2.5 + drift_bias
  + app.py R95 BREAK->HTF MAGNET skip 1M 104); 2) commit 5 MD
  & PR; 3) track 4h to n=40 & optional cal_state/net_score log.
- Verdict: DB/Display=LIVE | Auto=READY (1h 23:00P, 4h 01:00P,
  1d/1w 05:00P) | Tradable=NO 1h, WATCH 4h (n=37/40), HOLD math.

### 2026-12-27 17:30Z / 22:30P — Copilot Final Delta (RO+UI)
- qfh:766 verified '*' (not '-'); def at :757; QFH=8af39ec8.
- Dec23-27 drift_bias nonzero: 0/145 (zero auto-correction).
- 4h id=535 (Dec24 12-16Z): H=49899.6 C=49349.9 > r95=49223;
  DIR=F A=F; calm start vr=0.525, align=-0.699, EF=1.0.
- Shock vr>=2.0/2.5 expands 1h 2.7-6.2%, 4h 0-4.2%, 1d 0%;
  486->1.18/1.32, 483->1.0, 535->1.0; math stays locked.
- app.py display-only R95 BREAK->HTF MAGNET shipped (:22,
  :1682, :1749); py_compile + 6 smoke checks + diff PASS.
- Blocker unchanged: net_score/sigmas/MC absent for replay.

### 2026-12-29 18:14Z / 23:14P — QF Dual-Book Audit
- Source: live Turso (ro=T, direct=T); HEAD=28a7c30.
- Lock: LOCK=True; QFH=8af39ec8f9efe853; spot=$47,953.90.
- HARD RULE: Auto-recalibration is STRICTLY OFF for QF.
  drift_bias!=0: 0/65; UI/state text scan queued next.
- Book 2 (App): 1h 50/50, 4h 13/13, 1d 3/3, 1w 2/2, 1M 1/1;
  0 miss/dup/stale/viol/dbl/bad_cats; max lag 2.08m.
  Docs tracked/clean; R95 magnet intact (UI unrendered).
- Book 1 (Closures): 1w 427 (Dec21-28) DIR=T A=T r68/r95 IN;
  1d 612 DIR=T A=T IN; 1d 644 DIR=T A=T IN (EF=1.07);
  0 >1% r95 wick breaks since Dec27 17:00Z.
- Accuracy (skip-neutral, dedup):
  1h all n=409 DIR=49.6% PF4=1.087 PF10=0.833 med=-0.4.
  1h fresh n=48 DIR=50.0% RANGE=72.9% PF4=1.196 PF10=0.783.
  4h all n=135 DIR=44.4% PF4=0.989 PF10=0.894 med=-4.2.
  4h fresh Dec27-29 n=13 (post-contract check queued).
  1d all n=25 PF4=1.686 ex-top=+27.8; 1w n=3 DIR=100%.
- 1M id=104 expires Jan 1 00:00Z / 05:00 PKT.
- Verdict: DB=LIVE | Auto=READY | 1h=PAUSE | 4h=WATCH |
  Math=LOCKED (no formula edit). Details: QF_ACCURACY_AUDIT.

### 2026-12-29 18:45Z / 23:45P — Policy Lock + Audit Fix
- Rectification owner: HAMMAD ONLY; auto-recal STRICTLY OFF.
  Contributors/bots: read/survey/audit only; send proposals
  to Hammad. No edits without explicit Hammad prompt.
- Screenshot/DB check: 0 live recalibrations; 0/341
  recalibrat text or auto_recovery. 337/341 nonzero
  proposed_rectification = unapplied shadows from Dec14-16
  4-row legacy state (4h: .9529/+.0338/.8939). Exceptions:
  4h 358 (+.0338) & 1w 207 (+.1500) legacy payload fields.
- 1h id=699 wick-vs-r95 confirmed expected design.
- 4h CORRECTION (open>=Dec19Z): skip-neutral PASSED 46/40
  (ALL=64); DIR=50.0% gross=+20.67 maker4=+16.67
  taker10=+10.67 PF4=1.470 PF10=1.275 med=+0.62
  ex-483=+8.40. Old 89 pre-Dec19 rows lost -9.63 maker4.
  Dec27-29 n=13 maker4=-16.8 (one ~-132 bps loss).
- 1h remains PAUSE (overall maker4=+1.87, taker10=-4.13).
- Audit gap to log: level-at-time / H-L hour error, candle
  path MAE, & internet spot cross-check (Dec21-29 spot
  matched Binance perp within $20-$50 / 0.05-0.10%).
- Stray file `1.0` flagged for cleanup. QFH=8af39ec8 LOCKED.

### 2026-12-29 19:00Z / 2026-12-30 00:00P — Final Delta
- Stray file 1.0 deleted; QFH=8af39ec8 LOCKED.
- UI/lock copy shipped (4 focused tests PASS):
  READ-ONLY Proposal header, Unchanged (rounded),
  auto-recal STRICTLY OFF, Hammad-only lock errors.
  Edited: ui/panels.py, core/framework_lock.py,
  core/qf_selfaudit.py, app.py (hunk 1), 3 tests.
- Level-at-Time audit (Dec19-29, RO Turso + Binance):
  1h (n=258): H=0.401h L=0.318h vs rand 0.313h;
    close MAE $217.26 (0.46%).
  4h (n=64): H=1.565h L=1.368h vs rand 1.328h;
    close MAE $423.84 (0.89%).
  1d (n=10): H=8.183h L=10.150h vs rand 7.999h;
    close MAE $1,170.35 (2.46%).
- Next (AFTER commit): add timeline MAE logging to
  run_qf_audit_books.py; inspect timing code before
  hiding random clock stamps or testing a timing fix.

### 2026-12-29 19:20Z / Dec 30 00:20P — X+Y Research Mandate
- Push verified: 4c6ff25 on origin/main; QFH=8af39ec8.
- UI timelines UNTOUCHED (no revert needed; Hammad keeps
  current clock displays, do NOT hide into vague bands).
- Local uncommitted (QF only): run_qf_audit_books.py
  (line 886 telemetry) + tests/test_qf_timeline_audit.py
  (4/4 PASS, 403/429 handled).
- Live baseline (Dec19-29):
  1h n=259: X H=0.402h L=0.317h (rand .313h), Y 0.4563%;
  4h n=64:  X H=1.565h L=1.368h (rand 1.328h), Y 0.8900%;
  1d n=10:  X H=8.183h L=10.15h (rand 7.999h), Y 2.4572%.
- Tolerance clarified: +/-0.5% fits Y (price); X (time)
  uses +/-10/20m (1h), +/-30/60m (4h), +/-2/4h (1d).
- Spillover hypothesis (shadow test ONLY, auto-recal OFF):
  missed 4h block may disturb next block (~1-5h overreact,
  ~2h post-funding spread tail, 5m/1h neg autocorr).
  Test S(dt)=g*e_(t-1)*exp(-dt/L), L={30,60,90,120}m.
- Timing formulas queued (shadow ONLY): Inverse Gaussian
  first-passage median/mode + UTC vol-weighted clock.

### 2026-12-29 20:05Z / Dec 30 01:05P
- PR ready: 4c6ff25; QFH=8af39ec8 LOCKED.
- Auto-recal OFF; silos strictly separate.
- Fixed audit (Dec19-29, RO Turso):
  1h 5m +-10m: X 66.3% vs rand 68.7%;
    Y avg 52.1%; X&Y 34.6% (Y caps it).
  4h 15m +-15/30m: X 19.2/46.5% vs
    rand 14.3/43.8%; X&Y 6.3/13.7%.
  1d 15m +-2h: X 41.7% vs 39.4%; X&Y 0%.
- Spillover (n=63 boundary): all p>=0.16
  (old r=0.6029 was fixed-dt anchor bug).
- Midpoint beats MC: 1h H .265 vs .347h,
  L .297 vs .352h; 4h H 1.09 vs 1.19h.
- Parked UI note (Hammad approval only):
  'Timeline invalidated — new below'.
- Next: 1 shadow test (drifted-BM median,
  2-barrier FPT, 90d UTC vol-clock).

### 2026-12-29 20:20Z / Dec 30 01:20P
- Shadow bench done (QFH=8af39ec8 LOCKED):
  Drift-BM & 90d vol-clock FAIL to beat
  both MC and Midpoint (Arcsine Law).
  1h n=146: MC .349/15.8% mid .290/0.7%
    BM .303/6.2% rand .355/12.3%.
  4h n=47: MC 1.327/4.3% mid 1.165/0.0%
    BM 1.140/4.3% (-1.5m noise) rand 7.4%.
  1d n=8: under-sampled (skip timing).
- Cond-IG A_tgt ETA (touched OOS only):
  1h n=78 .154 vs .335h; 4h n=24 .590 vs
  1.469h; 1d n=5 4.942 vs 10.725h.
  AUDIT FIRST: proximity / constant-early
  baseline & Spearman r (no live edit).
- Asymmetry bug-lead (Y-axis focus):
  1h/4h Step1 Low err ~3x High err;
  1d High MAE ~2.3x Low err (n=10).
- Silo verdicts (recal OFF, uncoupled):
  1h=PAUSE (PF10 .78-.83, range only);
  4h=WATCH/CAUTIOUS (PF4 1.47, tail risk);
  1d=ACCUMULATE n->40 (PF4 1.69);
  1w=ANCHOR n=3; 1M id=104 exp Jan1 05:00P.
- Permanent audit scale: PF4/PF10, H/L
  asym ratio, X-both vs rand, IG check.
- Stop wasting credits on UTC vol-clock.

### 2026-12-29 20:41Z / Dec 30 01:41P
- Verdict: WATCH (core LOCKED, 8af39ec8).
- Scope: Swing focus (4h/1d/2d/1w/1M); no
  1h fee/scalp talk. Main: levels+app OK.
- Live RO Turso: backend=turso, direct=T.
- UI/Discord/worker/drift: unverified now.
- 1M id=104 rollover: Jan 1 00Z / 05P.
- Cond-IG ETA PARKED (proximity illusion):
  1h n=39 dist=.131% touch=.125h (12.5%);
  IG .173 vs const .177 (14s), mid .324;
  Near const wins (.087 vs .096); r=.48.
  4h n=9 far IG 1.802 vs mid 1.062 (bad).
  Recheck >= 2027-01-08 or 4h n>=40.
- #1 BUG LEAD: Step-1 proj C & L too low:
  Actual C<orig: 1h 51.4%, 4h 51.6% (flat)
  1h n=259: H -$4, C +$96, L +$145;
    wick floor 131/259 (50.6%).
  4h n=64: H +$17, C +$213, L +$276;
    wick floor 38/64 (59.4% = all dn).
  -> 66-77% is Step-1 Close bias, not mkt.
- Next 1 RO check: Step-1 med/up-vs-dn +
  1d Step-1 + check QF_TIMELINE mtime.
  No math/UI edits until proven.

### 2026-12-29 20:48Z / Dec 30 01:48P
- Ops: WATCH (core/DB PASS); QFH=8af39ec8
  LOCKED; drift!=0 is 0 across all 5 silos.
- Active: 1h 702(63s) 4h 701(63s) 1d 675
  HIT(2.7s) 1w 643(2.9s) 1M 104 HIT(legacy).
- QF_TIMELINE_ACCURACY.md verified 19:59Z.
- UI/Discord/worker unverified; MCP OFF.
- Rollovers PKT: 1d/4h Dec30 05:00P;
  1M id=104 Jan1 05:00P (51h12m).
- Step-1 root-cause narrowed (align OK,
  proj_open-orig=$0.00 everywhere):
  4h n=65: up(27) C -$106 L +$135;
    dn(38) C +$430(+.93%) L +$368;
    med H -$15 L +$250 C +$48 (mean +208);
    wick floor 38/65 (=all dn candles).
  1h n=260: up(125) C -$86 L +$57;
    dn(135) C +$267 L +$228; floor 131/260.
  4h S2-3 C med -$112/-$129; S4 wide.
  1d n=10: S1-3 C -$198/-$424/-$611;
    S5-6 +$254/+$277 (hold until n=40).
- IG gap resolved: 78/24=90d vs 40/9=Dec19+.
- Next: 1 RO check of projected_candles[0]
  builder + proj vs actual Step-1 move.

### 2026-12-29 20:55Z / Dec 30 01:55P
- S1 dip-first SMOKING GUN (not wick
  floor, not alignment; QFH=8af39ec8):
- Up group has ~3x lower wick, normal
  upper wick (path dips hard first):
  4h >=0 n=27: lw $289 vs $98 (2.94x)
    uw $93 vs $86 (1.08x);
    L-orig -.598% vs -.245%.
  1h >=0 n=125: lw $138 vs $42 (3.31x)
    uw $45 vs $41 (1.11x).
- Dn group plunges 4.3-4.9x harder:
  4h <0 n=38: mv -.736% vs +.170% up
    (actual -.055%); H-brk 25/38(66%)
    L-brk 6/38(16%); drift 19+/19-!
  1h <0 n=135: mv -.514% vs +.105% up
    H-brk 79/135(59%); drift 53+/82-.
- Implied S1 mean move vs actual:
  4h -.398% vs +.048%; 1h -.207% vs 0.
- Copilot missed S1 dip-first shape.
- Ops: APPNOTES 20:48Z deduped (4x).
- Next: 1 RO read of MC path gen +
  drift/skew/selector in qf_horizons.

### 2026-12-29 21:01Z / Dec 30 02:01P
- Ops: WATCH | QFH=8af39ec8 LOCKED; dup=1.
- Rollover PKT: 1h 702 closed 02:00P;
  4h 701 & 1d 675 close 05:00P; 1M Jan1.
- Corrections:
  1) Wick floor NOT 0/27+38/38: actual
     4h up 9/27(33%) dn 29/38(76%);
     1h up 50/125(40%) dn 81/135(60%).
  2) Copilot r=.2472 invalid (raw $close
     vs drift); valid: 19/37(51.4%) 4h
     drift>0 still have S1 C<origin.
- NEW SMOKING GUN: identical ~2x-scaled
  4-step wave in 1h & 4h (sqrt4=2.0):
  drift>=0: S1 dips (L -.464/-.855% =
    3.2-3.4x H), S2-3 rally, S4 fades.
  drift<0: S1-2 drop, S3 POSITIVE spike
    (+.057/+.119%, 2.09x!), S4 drops.
  Suspect: fixed RNG seed / neg scale /
  iv_skew (not uniform skew+jump alone).
- Next: 1 RO check (RNG seed, iv_skew,
  argmin, drift vs %move). No edits.

### 2026-12-29 21:25Z / Dec 30 02:25P
- AUDIT CLOSED — NO MATH CHANGE.
- QFH=8af39ec8 LOCKED; recal OFF (0/5).
- Root cause proven (read-only code):
  1) L32 SEED=42; L3319 default_rng(42)
     + L3411-3417 argmin picks 1 jagged
     path from a frozen noise draw.
     Proof (Step % < origin, S1->S4):
     1h>=0: 42.1 37.3 30.2 0.8 (n=126)
     1h <0: 60.7 59.3 29.6 96.3 (n=135)
     4h>=0: 51.4 48.6 29.7 0.0 (n=37)
     4h <0: 67.9 67.9 32.1 96.4 (n=28)
     (S3 ~30% < orig in ALL 4 groups!)
  2) L3227 iv_skew >0 (90% of rows,
     +5.5/+5.8) via -skew*|student|
     adds left-tail downside stretch.
  3) Fixed r(drift, S1 %): 1h +.3034,
     4h +.3661, 1d -.3757 (n=10).
  4) sigma_total not stored (0/261,0/65).
- Decision: KEEP SEED=42 & math locked.
  Trust Inv/A_tgt/macro; ignore micro
  S1 dip & S3 spike shapes when trading.
- Stop probing; next: rollovers only.

### 2027-01-01 19:16Z / Jan 2 00:16P
- qf-quant-audit gate (NO live DB read;
  MCP=PENDING OFF; Dec29 baseline only).
- Math stays LOCKED (8af39ec8); recal OFF.
- Closed ledger skipped (recheck>=Jan 8).
- Overdue check: 1M id=104 Jan1 05:00P
  rollover (~19h ago) UNVERIFIED.
- Next: 1 RO pull (1M roll, drift=0,
  Dec19-Jan1 PF4/PF10, b68/b95, 1d->n=40).
### 2027-01-01 19:22Z / Jan 2 00:22P
- Live RO Turso (direct=T, ro=T); QFH=
  8af39ec8 LOCKED; recal OFF (0/5 drift).
- 1M ROLL PASS: id=104 HIT scored Jan 1;
  fresh id=768 ACTIVE (lag 3.9s).
- Active 5/5 (lag 1.9-3.9s, 0 dup/miss);
  0 missing flags; 0 CATS_BAD (9 cats).
- DEFECT: 4 CONTRACT VIOLATION rows
  (1h=2, 4h=2; 0 DOUBLE FAIL) -- triage!
- Dec19+ OOS (1h 331, 4h 82, 1d 13):
  1h PAUSE: Inv95.5 Dest53.8 DIR45.0
    PF4 .91 PF10 .68 wrst -214.6 bps.
    b68 76.4 b95 94.0 H/L .925.
  4h WATCH(thin): Inv91.5 Dest47.6
    DIR50.0 PF4 1.19 PF10 1.04 med +.62
    ex+ +1.66(-2.34n4) wrst -278.3 bps.
    b68 74.4 b95 92.7 H/L 1.066.
  1d ACCUM(27->40): Inv100 Dest61.5
    DIR58.3 PF4 1.41 ex+ -12.86 -400.1.
    H/L 2.114x ($1446/$684); b68 69.2.
  1w ANCHOR n=1; id=643 HIT(roll Jan4).
- Closed ledger skipped (>=2027-01-08).
- UI/Discord/worker UNVERIFIED; MCP OFF.
- Next: 1 RO inspect of 4 CV rows +
  worst 4h/1d losses. Dedupe 19:16Z.

### 2027-01-01 19:26Z / Jan 2 00:26P
- SCORING BUG SUSPECT (QFH=8af39ec8
  LOCKED; recal OFF; MCP=PENDING OFF).
- id=753 (4h Dec31, bull, orig 51051.2,
  InvA<50357.7, cls 49630.7, -278bps)
  logs invalidation_held=True! Inv%
  stats NOW SUSPECT until OHLC audit.
- 4 CV rows ALL Dec19-22 (0 last 10d):
  390/461/468/469. A_tgt 1-8bps from
  orig -> hit A -> swept InvA (+0.5%)
  -> forbidden A_HIT->B_ACT/HIT label.
  A_tgt==proj_close 4/4 (not math!).
- 1d id=706 (Dec30 bear, InvA>50265.3,
  cls 49973.8, -400.1bps): check wick.
- config/ = weekly_macro_config.json
  (NON-QF; keep out of QF commits).
- MEM 19:16Z dedupe verified (=1).
- Next: 1 RO selfaudit.py + true InvA
  recompute across Dec19+ (1h/4h/1d).

### 2027-01-01 19:33Z / Jan 2 00:33P
- INV AUDIT (QFH=8af39ec8 LOCK; recal
  OFF; RO Turso; MCP=PENDING OFF).
- 4 CV rows (Dec19-22) = pre-e9bb71f;
  0 CV since Dec23; no regression.
- qf_selfaudit tests InvA (not InvB)
  via confirmed closes (qf_invalidation
  .py), NOT endpoint close or wicks.
- Stored / Endpoint / Wick hold (Dec19+):
  1h(331): 95.5% / 94.3% / 87.0% (43w)
  4h(82):  91.5% / 90.2% / 79.3% (17w)
  1d(13): 100.0% /100.0% /100.0% (0w)
- 1d id=706 hi 50172.3 < InvA 50265.3.
- TRADER RISK: 20.7% 4h wick breach!
- 7 mismatches: 4 1h (424,563,585,595)
  3 4h (370,390 F/T,753). Need exact
  qf_invalidation rule to clear id=753.
- Closed ledger skipped (>=2027-01-08).
- Next: 0-credit read of confirm rule
  before any selfaudit edit or commit.

### 2027-01-01 19:44Z / Jan 2 00:44P
- BUG CONFIRMED (QFH=8af39ec8 LOCKED;
  recal OFF; MCP=PENDING OFF).
- qf_selfaudit.py:530 passes obs_start=
  max(start, created_ms) [+1.9-3.9s lag]
  to qf_invalidation.py:40, which tests
  stamps >= int(start_ms) (bar OPEN!).
- Drops on ALL normal on-time plans:
  1h: drops 1h bar + 1st 15m bar;
  4h: drops 4h bar + 1st 1h bar;
  1d: drops 00-04Z 1h/4h bars;
  1w: drops ALL Monday 1d bars;
  1M: Mon-1st months drop 1st 1w bar
  (id=768 opened Fri Jan1 = safe).
- Explains 4h id=753 (-$727<InvA,
  InvHeld=T) + 1h id=424,595.
- Streamlit booted :::8501 cleanly
  (19:36Z); browser UI still UNVER.
- Next: check lock json + call sites,
  then human-approved minimal fix
  (close_ms > start_ms vs start).
  HOLD commits until reviewed.

### 2027-01-01 19:47Z / Jan 2 00:47P
- ALL 5 EVAL CALLERS AUDITED (RO).
- LOCKED: qf_horizons.py (8af39ec8) +
  quant_forecast.py (already floors
  created_ms % HOUR_MS at L610!).
- NOT locked: qf_invalidation.py &
  qf_selfaudit.py (fix stays unlocked).
- BUG HIT (2 live sites + cascade):
  1) selfaudit:530 (Sec A grader) ->
     also cascades to a_breach_ms,
     target_hit_ms, Sec B (L650-668).
  2) selfaudit:1639 & 1656 (LIVE
     monitor + alerts + observed!).
- CLEAN: selfaudit:894 (uses opened),
  quant_forecast:608 (floors HOUR_MS).
- Recal OFF (0/5); MCP=PENDING OFF.
- Next: Hammad approve small grace
  helper in qf_selfaudit.py + RO flip
  count + pytest. NO DB writes yet.

### 2027-01-01 20:04Z / Jan 2 01:04P
- PATCH STAGED (UNCOMMITTED); LOCK
  QFH=8af39ec8 OK; recal OFF (0/5).
- Edited ONLY core/qf_selfaudit.py
  (+16/-5) + test_qf_audit_policy.py
  (+251/-0). MCP=PENDING OFF.
- Lag v0 (Dec19+): p50 2-3.9s; >60s:
  1h=7 (5 at 61.9-63.3s), 4h=1 (701
  63.3s), 1d=1 (428 3362s), 1w/1M=0.
- RO SHADOW FLIPS (0 A_tgt flips!):
  1h(331): 5 Inv T->F (424,595) ->94.0%
  4h(82):  2 Inv T->F (753)     ->89.0%
  1d(12/13): 0 flips (1 unplayed).
- TESTS: policy 12 PASS; broad 228P/
  1F (test_worker_rebuilds_an_
  unavailable_current_horizon: v0!=1).
- Next: 0-credit diff + worker test
  triage -> decide commit & 60s grace.

### 2027-01-01 20:06Z / Jan 2 01:06P
- DIFF REVIEW PASS (READY TO COMMIT).
- core/qf_selfaudit.py +16/-5 clean:
  helper L316-322; L539/1649/1664.
- Lock untouched: QFH=8af39ec8;
  quant_forecast/qf_invalidation clean.
- test_worker fail CLEARED unrelated:
  L1348/1356 anchored-v0 guard blocks
  overwrite of legacy_unverified v0.
  Track as separate old test debt.
- Keep grace=60s strict for now (6
  rows 61.9-63.3s watch item).
- Commit1: selfaudit + audit_policy
  test + MEMORY + APPNOTES only.
- Exclude app.py, config/, weekly_*,
  DASHBOARD_*, Dec29 scripts, Papu.
