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
