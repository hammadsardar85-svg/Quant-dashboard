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
- Env keys (names only): DISCORD, GEMINI, TURSO, PAPU_* (no GCP/VM).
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
  TURSO_DATABASE_URL, TURSO_AUTH_TOKEN, PAPU_* (no GCP/VM keys).
- VM reality: deploy/*.service authored by Ezzam Khan (Oct-Nov 2026)
  from qaiserquant upstream. Codespace lacks gcloud, /opt/quant, gh.
- Workflows: tests.yml, papu_cloud.yml (Papu only), auto-sync-main.yml.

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
- Influencer 1w volatility: Mon Mod / Tue High.
- Influencer 1w volatility: Wed Ext / Thu High / Fri Mod.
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
