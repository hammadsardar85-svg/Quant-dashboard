# Quant Forecast Accuracy Audit

Read-only live audit: 2026-12-22 19:44Z / 2026-12-23 00:44P.
Deduped by window; excluded SUPERSEDED and unscored rows.
b68o_half means close within half the range_68 width of origin.
origin_in_r68 is a separate origin-containment measurement.

Cohorts use UTC window-open date: before Dec 19 vs Dec 19 onward.
All horizons share the same locked forecast math; audit them
separately without per-horizon formula changes.

## Latest Live Price and Timeline Audit

### 1h

- Row id=482; status=SCENARIO A TARGET HIT.
- Prices O=45290.00 H=45429.53 L=45012.24 C=45244.32.
- Bands r68=[44933.16, 45522.19]; r95=[44574.52, 45800.51].
- Invalidation A: above=45710.93.
- Invalidation B: below=45290.00.
- Checks L<=min(O,C)=PASS; L<=H=PASS.
- Checks r68 ordered=PASS; r95 wraps r68=PASS.
- Origin in r68=PASS; A order=PASS; A distance=-0.101%.
- A target matches projected C=PASS.
- Open UTC=2026-12-22 19:00Z; PKT=2026-12-23 00:00P.
- Close UTC=2026-12-22 20:00Z; PKT=2026-12-23 01:00P.
- Create lag=0.03m; active_count=1; dups=0.
- H UTC=2026-12-22 19:52Z; PKT=2026-12-23 00:52P; bounds=PASS; +5h=PASS.
- L UTC=2026-12-22 19:17Z; PKT=2026-12-23 00:17P; bounds=PASS; +5h=PASS.
- C UTC=2026-12-22 20:00Z; PKT=2026-12-23 01:00P; bounds=PASS; +5h=PASS.
- target_hit_ms UTC=2026-12-22 19:03Z; PKT=2026-12-23 00:03P.
- target_hit bounds=PASS; +5h=PASS.

#### 9-category score health

- Newest rows checked: 20.
- Momentum: null=0; NaN=0; missing=0; stuck=no (20/20).
- Value Area: null=0; NaN=0; missing=0; stuck=no (20/20).
- Taker Delta: null=0; NaN=0; missing=0; stuck=no (20/20).
- Open Interest: null=0; NaN=0; missing=0; stuck=no (20/20).
- Funding: null=0; NaN=0; missing=0; stuck=no (20/20).
- IV Skew: null=0; NaN=0; missing=0; stuck=no (20/20).
- Dealer Gamma: null=0; NaN=0; missing=0; stuck=no (20/20).
- Liquidation Pressure: null=0; NaN=0; missing=0; stuck=no (20/20).
- Price Structure: null=0; NaN=0; missing=0; stuck=no (20/20).

### 4h

- Row id=478; status=SCENARIO A ACTIVE.
- Prices O=45538.00 H=45830.38 L=44934.86 C=45629.63.
- Bands r68=[44956.0, 46233.8]; r95=[44245.02, 46878.62].
- Invalidation A: below=44636.63.
- Invalidation B: above=45538.00.
- Checks L<=min(O,C)=PASS; L<=H=PASS.
- Checks r68 ordered=PASS; r95 wraps r68=PASS.
- Origin in r68=PASS; A order=PASS; A distance=+0.201%.
- A target matches projected C=PASS.
- Open UTC=2026-12-22 16:00Z; PKT=2026-12-22 21:00P.
- Close UTC=2026-12-22 20:00Z; PKT=2026-12-23 01:00P.
- Create lag=0.03m; active_count=1; dups=0.
- H UTC=2026-12-22 19:50Z; PKT=2026-12-23 00:50P; bounds=PASS; +5h=PASS.
- L UTC=2026-12-22 17:00Z; PKT=2026-12-22 22:00P; bounds=PASS; +5h=PASS.
- C UTC=2026-12-22 20:00Z; PKT=2026-12-23 01:00P; bounds=PASS; +5h=PASS.
- target_hit_ms UTC=NA; PKT=NA.
- target_hit bounds=NA; +5h=NA.

#### 9-category score health

- Newest rows checked: 20.
- Momentum: null=0; NaN=0; missing=0; stuck=no (20/20).
- Value Area: null=0; NaN=0; missing=0; stuck=no (20/20).
- Taker Delta: null=0; NaN=0; missing=0; stuck=no (20/20).
- Open Interest: null=0; NaN=0; missing=0; stuck=no (20/20).
- Funding: null=0; NaN=0; missing=0; stuck=no (20/20).
- IV Skew: null=0; NaN=0; missing=0; stuck=no (20/20).
- Dealer Gamma: null=0; NaN=0; missing=0; stuck=no (20/20).
- Liquidation Pressure: null=0; NaN=0; missing=0; stuck=no (20/20).
- Price Structure: null=0; NaN=0; missing=0; stuck=no (20/20).

### 1d

- Row id=457; status=SCENARIO A TARGET HIT.
- Prices O=45026.60 H=45832.68 L=43958.70 C=45254.56.
- Bands r68=[43600.87, 46985.28]; r95=[41780.58, 48601.99].
- Invalidation A: below=42670.74.
- Invalidation B: above=45026.60.
- Checks L<=min(O,C)=PASS; L<=H=PASS.
- Checks r68 ordered=PASS; r95 wraps r68=PASS.
- Origin in r68=PASS; A order=PASS; A distance=+0.506%.
- A target matches projected C=PASS.
- Open UTC=2026-12-22 00:00Z; PKT=2026-12-22 05:00P.
- Close UTC=2026-12-23 00:00Z; PKT=2026-12-23 05:00P.
- Create lag=0.05m; active_count=1; dups=0.
- H UTC=2026-12-22 22:00Z; PKT=2026-12-23 03:00P; bounds=PASS; +5h=PASS.
- L UTC=2026-12-22 08:00Z; PKT=2026-12-22 13:00P; bounds=PASS; +5h=PASS.
- C UTC=2026-12-23 00:00Z; PKT=2026-12-23 05:00P; bounds=PASS; +5h=PASS.
- target_hit_ms UTC=2026-12-22 02:23Z; PKT=2026-12-22 07:23P.
- target_hit bounds=PASS; +5h=PASS.

#### 9-category score health

- Newest rows checked: 20.
- Momentum: null=0; NaN=0; missing=0; stuck=no (20/20).
- Value Area: null=0; NaN=0; missing=0; stuck=no (20/20).
- Taker Delta: null=0; NaN=0; missing=0; stuck=no (20/20).
- Open Interest: null=0; NaN=0; missing=0; stuck=no (20/20).
- Funding: null=0; NaN=0; missing=0; stuck=no (20/20).
- IV Skew: null=0; NaN=0; missing=0; stuck=no (20/20).
- Dealer Gamma: null=0; NaN=0; missing=0; stuck=no (20/20).
- Liquidation Pressure: null=0; NaN=0; missing=0; stuck=no (20/20).
- Price Structure: null=0; NaN=0; missing=0; stuck=no (20/20).

### 1w

- Row id=427; status=SCENARIO A ACTIVE.
- Prices O=46416.30 H=50497.19 L=42700.57 C=47134.81.
- Bands r68=[42357.84, 51955.81]; r95=[37637.16, 56889.09].
- Invalidation A: below=39763.57.
- Invalidation B: above=46416.30.
- Checks L<=min(O,C)=PASS; L<=H=PASS.
- Checks r68 ordered=PASS; r95 wraps r68=PASS.
- Origin in r68=PASS; A order=PASS; A distance=+1.548%.
- A target matches projected C=PASS.
- Open UTC=2026-12-21 00:00Z; PKT=2026-12-21 05:00P.
- Close UTC=2026-12-28 00:00Z; PKT=2026-12-28 05:00P.
- Create lag=0.05m; active_count=1; dups=0.
- H UTC=2026-12-26 08:00Z; PKT=2026-12-26 13:00P; bounds=PASS; +5h=PASS.
- L UTC=2026-12-23 08:00Z; PKT=2026-12-23 13:00P; bounds=PASS; +5h=PASS.
- C UTC=2026-12-28 00:00Z; PKT=2026-12-28 05:00P; bounds=PASS; +5h=PASS.
- target_hit_ms UTC=NA; PKT=NA.
- target_hit bounds=NA; +5h=NA.

#### 9-category score health

- Newest rows checked: 4.
- Momentum: null=0; NaN=0; missing=0; stuck=no (4/4).
- Value Area: null=0; NaN=0; missing=0; stuck=no (4/4).
- Taker Delta: null=0; NaN=0; missing=0; stuck=no (4/4).
- Open Interest: null=0; NaN=0; missing=0; stuck=no (4/4).
- Funding: null=0; NaN=0; missing=0; stuck=no (4/4).
- IV Skew: null=0; NaN=0; missing=0; stuck=no (4/4).
- Dealer Gamma: null=0; NaN=0; missing=0; stuck=no (4/4).
- Liquidation Pressure: null=0; NaN=0; missing=0; stuck=no (4/4).
- Price Structure: null=0; NaN=0; missing=0; stuck=no (4/4).

### 1M

- Row id=104; status=SCENARIO A ACTIVE.
- Prices O=47627.80 H=50247.07 L=37138.43 C=38968.79.
- Bands r68=[29598.33, 49436.36]; r95=[21814.84, 63894.17].
- Invalidation A: above=66766.93.
- Invalidation B: below=47627.80.
- Checks L<=min(O,C)=PASS; L<=H=PASS.
- Checks r68 ordered=PASS; r95 wraps r68=PASS.
- Origin in r68=PASS; A order=FAIL; A distance=+3.797%.
- A target matches projected C=FAIL.
- Open UTC=2026-12-01 00:00Z; PKT=2026-12-01 05:00P.
- Close UTC=2027-01-01 00:00Z; PKT=2027-01-01 05:00P.
- Create lag=14002.88m; active_count=1; dups=0.
- H UTC=2026-12-17 17:22Z; PKT=2026-12-17 22:22P; bounds=PASS; +5h=PASS.
- L UTC=2027-01-01 00:00Z; PKT=2027-01-01 05:00P; bounds=PASS; +5h=PASS.
- C UTC=2027-01-01 00:00Z; PKT=2027-01-01 05:00P; bounds=PASS; +5h=PASS.
- target_hit_ms UTC=NA; PKT=NA.
- target_hit bounds=NA; +5h=NA.

#### 9-category score health

- Newest rows checked: 1.
- Momentum: null=0; NaN=0; missing=0; stuck=n/a (1/1).
- Value Area: null=0; NaN=0; missing=0; stuck=n/a (1/1).
- Taker Delta: null=0; NaN=0; missing=0; stuck=n/a (1/1).
- Open Interest: null=0; NaN=0; missing=0; stuck=n/a (1/1).
- Funding: null=0; NaN=0; missing=0; stuck=n/a (1/1).
- IV Skew: null=0; NaN=0; missing=0; stuck=n/a (1/1).
- Dealer Gamma: null=0; NaN=0; missing=0; stuck=n/a (1/1).
- Liquidation Pressure: null=0; NaN=0; missing=0; stuck=n/a (1/1).
- Price Structure: null=0; NaN=0; missing=0; stuck=n/a (1/1).

### Check summary

|H|Price levels|Window/clocks|active_count|dups|
|---|---|---|---:|---:|
|1h|PASS|PASS|1|0|
|4h|PASS|PASS|1|0|
|1d|PASS|PASS|1|0|
|1w|PASS|PASS|1|0|
|1M|FAIL|PASS|1|0|

### New contract violations since Dec 22 18:36Z

- None found in the queried plan history.

## 1h

### Pre-Dec 19

- n=225; DIR=51.1%
- HIT=48 MET=2 MISSED=149 INV=26
- b68c=38.2%; b68o_half=69.3%
- origin_in_r68=15.6%
- b95c=81.3%; H=73.3%; L=38.2%
- proj-origin=-0.696%; act-origin=-0.042%
- Factor attribution (correct/total; other):
- Momentum: 116/225 51.6%; other=0
- Value Area: 118/225 52.4%; other=0
- Taker Delta: 114/225 50.7%; other=0
- Open Interest: 113/225 50.2%; other=0
- Funding: 102/225 45.3%; other=0
- IV Skew: 113/225 50.2%; other=0
- Dealer Gamma: 120/225 53.3%; other=0
- Liquidation Pressure: 123/225 54.7%; other=0
- Price Structure: 105/225 46.7%; other=0
- target_hit_ms latency: p50=21.0m n=101

### Dec 19+

- n=91; DIR=50.5%
- HIT=28 MET=0 MISSED=58 INV=5
- b68c=73.6%; b68o_half=75.8%
- origin_in_r68=100.0%
- b95c=91.2%; H=79.1%; L=71.4%
- proj-origin=-0.076%; act-origin=-0.009%
- Factor attribution (correct/total; other):
- Momentum: 45/91 49.5%; other=0
- Value Area: 37/91 40.7%; other=0
- Taker Delta: 50/91 54.9%; other=0
- Open Interest: 45/91 49.5%; other=0
- Funding: 42/91 46.2%; other=0
- IV Skew: 42/91 46.2%; other=0
- Dealer Gamma: 46/91 50.5%; other=0
- Liquidation Pressure: 46/91 50.5%; other=0
- Price Structure: 32/91 35.2%; other=0
- target_hit_ms latency: p50=6.9m n=70

- Current-window row: id=482; status=SCENARIO A TARGET HIT.
- Active H clock PKT: 2026-12-23 00:52.
- Active L clock PKT: 2026-12-23 00:17.
- Active C clock PKT: 2026-12-23 01:00.
- Dec 15 crash benchmark, 05:33 PKT: high $59,672.51,
  close $52,739.41, low $52,739.40; invalidation $61,167.31.
- Self-audit: review this horizon's outcomes separately.
- Shared fixed math applies; no horizon-specific math.

## 2026-12-22 22:48Z / 2026-12-23 03:48P — Unforecasted $49k Bounce Full Audit

Requested reference stamp: 22:48Z / 03:48P. The final live extraction
completed at 2026-12-22 23:13Z / 2026-12-23 04:13P; do not treat this as a
22:48Z price snapshot. Source labels: live Turso (`quant-ezzyeak`,
`readonly=True`, `direct=True`) for plans/outcomes; Binance Futures API for
BTCUSDT price/candles. Both Binance kline intervals and ticker returned HTTP
200. Captured price was $48,408.10; peak since 20:00Z was **$49,580.00** in
the 22:15Z 15m candle; session low was $45,405.50. No request URLs or
credentials were recorded.

### Headline and Horizon Outcome

Main miss: the 1h, 4h, and 1d forecasts in force before the burst materially
understated the move. The 1h A target had already hit at 22:03Z; the exact
$49,580 peak printed in the 22:15Z candle. The 1w projected high covered the
peak. The legacy 1M r68 ceiling was exceeded by $143.64, though its r95
ceiling was not. “Actual” for still-open windows is window-to-capture; 1h
id=486 is closed and fully graded.

|H|row|forecast A / projected H|actual high / low / close|peak over A / projected H|peak over r68 / r95|achieved vs lost|
|---|---:|---|---|---|---|---|
|1h|486|$48,144.29 / $48,469.50|$49,580.00 / $47,942.80 / $48,740.50|+$1,435.71 (+2.982%) / +$1,110.50 (+2.291%)|+$1,104.13 (+2.278%) / +$734.74 (+1.504%)|A hit at 22:03Z; direction and target hit true, but surge and r95 tail lost.|
|4h|483|$45,607.78 / $45,829.45|$49,580.00 / $45,405.50 / $48,408.10|+$3,972.22 (+8.710%) / +$3,750.55 (+8.184%)|+$3,386.63 (+7.331%) / +$2,761.08 (+5.897%)|A hit at 20:27Z; peak exceeded projected H, r68 and r95.|
|1d|457|$45,254.56 / $45,832.68|$49,580.00 / $44,610.00 / $48,408.10|+$4,325.44 (+9.558%) / +$3,747.32 (+8.176%)|+$2,594.72 (+5.522%) / +$978.01 (+2.012%)|A hit at 02:23Z; peak exceeded projected H, r68 and r95.|
|1w|427|$47,134.81 / **$50,497.19**|$49,580.00 / $44,413.90 / $48,408.10|+$2,445.19 (+5.188%) / -$917.19 (-1.816%)|-$2,375.81 (-4.573%) / -$7,309.09 (-12.848%)|Projected H and both bands covered the peak; A hit at 21:05Z.|
|1M|104 v1|$38,968.79 / $50,247.07|$61,479.00 / $40,797.10 / $48,408.10|+$10,611.21 (+27.230%) / -$667.07 (-1.328%)|**+$143.64 (+0.291%)** / -$14,314.17 (-22.403%)|Legacy row; peak barely broke r68, remained inside r95; not a current calibrated monthly forecast.|

The 1h post-peak id=487 must not be used to grade the earlier move: it was
created at 23:00Z, after the 22:15Z peak. Its $49,584.08 r95 ceiling is
post-event context, not evidence that id=486 forecast the surge.

### Full Recent Row Ledger

Rows were selected when their windows intersected 19:00Z through capture, plus
the required legacy IDs. Times are UTC / PKT; each row records version/status,
window, lag/active/duplicates, origin and projected H/L/C/exact target, bands,
A/B targets and invalidations, regimes, factor scores, drift/IV/GARCH, velocity
diagnostics, calibration bias, target-hit time, realized H/L/C, and outcome
flags. Actuals for open windows are Binance window-to-capture aggregates.

|H/id|v/status; open -> close UTC (PKT)|lag/active/dups|origin; H/L/C; exact|r68; r95|A target/invalidation; B target/invalidation|direction / volatility regime / tier; fa_net/raw; drift; IV ann/spread|GARCH method, alpha/beta/rv; velocity ratio/align/sigma-log/signal/expansion; parent velocity context; calibration bias|target-hit UTC; actual H/L/C; direction/A/target/B hit|
|---|---|---|---|---|---|---|---|---|
|1h/481|v0 CLOSED; 18:00->19:00Z (23:00->00:00P)|0.03m/1/0|45042.80; 45208.92/44654.76/44941.89; 44941.89|[44618.92,45233.36]; [44247.49,45521.23]|44941.89/above 45481.50; 45620.04/below 45042.80|bearish / VOL EXPANSION / High; -.467/-.467; 1; .5596/.0422|GARCH(1,1), .12/.71/.5174; 1.5751/-.6111/.5745/0/1; parent {}; bias 0|NA; 45299/44982.10/45290; F/F/F/F|
|1h/482|v0 SCENARIO A TARGET HIT; 19:00->20:00Z (00:00->01:00P)|0.03m/1/0|45290; 45429.53/45012.24/45244.32; 45244.32|[44933.16,45522.19]; [44574.52,45800.51]|45244.32/above 45710.93; 45815.25/below 45290|bearish / NORMAL / High; -.138/-.138; 1; .5227/.0280|GARCH(1,1), .12/.72/.4947; .8223/-.7570/.6185/0/1; parent {}; bias 0|19:03Z; 45546.30/45163.20/45418.60; F/F/F/F|
|1h/484|v0 SCENARIO A TARGET HIT; 20:00->21:00Z (01:00->02:00P)|0.06m/1/0|45419.50; 45603.12/45084.06/45489.44; 45489.44|[45175.05,45768.50]; [44841.22,46064.16]|45489.44/below 45001.24; 44871.47/above 45419.50|bullish / NORMAL / High; .307/.307; 1; .5262/.0403|GARCH(1,1), .12/.71/.4859; 1.6106/-.6885/.6365/0/1; parent {}; bias 0|20:09Z; 47088.20/45400/47042.80; T/T/T/F|
|1h/485|v0 SCENARIO A TARGET HIT; 21:00->22:00Z (02:00->03:00P)|0.03m/1/0|47042.80; 47528.11/46700.85/47180.36; 47180.36|[46768.56,47542.56]; [46340.21,47947.23]|47180.36/below 46497.17; 46290.35/above 47042.80|bullish / VOL EXPANSION / High; .420/.420; 1; .6481/-.3388|GARCH(1,1), .07/.73/.9869; 5.7542/-.5368/-.0651/0/1; parent {}; bias 0|21:06Z; 48231/46846.70/48025.60; T/T/T/F|
|1h/486|v0 SCENARIO A TARGET HIT; 22:00->23:00Z (03:00->04:00P)|0.03m/1/0|48025.60; 48469.50/47781.52/48144.29; 48144.29|[47776.93,48475.87]; [47397.18,48845.26]|48144.29/below 47533.94; 47361.94/above 48025.60|bullish / VOL EXPANSION / High; .358/.358; 1; .6788/-.1178|GARCH(1,1), .08/.71/.7966; 6.6021/-.1983/.1509/0/1; parent {}; bias 0|22:03Z; 49580/47942.80/48740.50; T/T/T/F|
|1h/487|v0 SCENARIO A ACTIVE; 23:00->00:00Z (04:00->05:00P)|0.03m/1/0|48740.50; 49136.32/48478.39/48850.84; 48850.84|[48459.91,49198.53]; [48058.29,49584.08]|48850.84/below 48221.42; 48056.94/above 48740.50|bullish / VOL EXPANSION / High; .302/.302; 1; .6865/-.1462|GARCH(1,1), .08/.75/.8327; 5.3600/-.4042/.1085/0/1; parent {}; bias 0|NA; 48782/48340/48408.10; NA/NA/NA/NA|
|4h/478|v0 CLOSED; 16:00->20:00Z (21:00->01:00P)|0.03m/1/0|45538; 45830.38/44934.86/45629.63; 45629.63|[44956,46233.80]; [44245.02,46878.62]|45629.63/below 44636.63; 44412.75/above 45538|bullish / NORMAL / Very High; .103/.103; 1; .5486/.0576|GARCH(1,1), .13/.68/.4910; 1.3201/-.6841/.6262/0/1; parent {}; bias 0|NA; 45648.90/44916.50/45418.60; F/F/F/F|
|4h/483|v0 SCENARIO A TARGET HIT; 20:00->00:00Z (01:00->05:00P)|0.06m/1/0|45419.50; 45829.45/44779.58/45607.78; 45607.78|[44952.72,46193.37]; [44260.11,46818.92]|45607.78/below 44545.72; 44283.25/above 45419.50|bullish / NORMAL / Very High; .291/.291; 1; .5262/.0403|GARCH(1,1), .12/.71/.4859; 1.6106/-.6885/.6365/0/1; parent {}; bias 0|20:27Z; 49580/45405.50/48408.10; NA/T/T/NA|
|1d/457|v0 SCENARIO A TARGET HIT; 00:00->00:00Z next day (05:00P->05:00P)|0.05m/1/0|45026.60; 45832.68/43958.70/45254.56; 45254.56|[43600.87,46985.28]; [41780.58,48601.99]|45254.56/below 42670.74; 42202.24/above 45026.60|bullish / IV CRUSH-OVERPRICED / Very High; .193/.193; 1; .5820/.1123|GARCH(1,1), .14/.83/.4697; .2632/-.6050/.2199/0/1; parent {}; bias 0|02:23Z; 49580/44610/48408.10; NA/T/T/NA|
|1w/427|v0 SCENARIO A TARGET HIT; Dec 21 00:00->Dec 28 00:00Z (05:00P->05:00P)|0.05m/1/0|46416.30; 50497.19/42700.57/47134.81; 47134.81|[42357.84,51955.81]; [37637.16,56889.09]|47134.81/below 39763.57; 37814.42/above 46416.30|bullish / IV CRUSH-OVERPRICED / Very High; .125/.125; 1; .7031/.2902|GARCH(1,1), .16/.79/.4129; .5620/-.7362/.1249/0/1; parent {}; bias 0|21:05Z; 49580/44413.90/48408.10; NA/T/T/NA|
|1M/1|v0 SUPERSEDED; Dec 1 00:00->Jan 1 00:00Z (05:00P->05:00P)|2.87m/1/0|59431.10; 60784.09/47517.72/50060.57; NA|[41226.38,57989.52]; [34889.46,67857.54]|NA/above 67070.50; NA/none|bearish / IV CRUSH-OVERPRICED / Moderate; -.288/NA; 1; .4778/.1574|GARCH(1,1), .18/.63/.3204; NA; bias NA|Dec 4 20:32Z; 61479/40797.10/48408.10; NA/NA/NA/NA|
|1M/104|v1 SCENARIO A TARGET HIT; Dec 1 00:00->Jan 1 00:00Z (05:00P->05:00P)|14002.88m/1/0|47627.80; 50247.07/37138.43/38968.79; 38968.79|[29598.33,49436.36]; [21814.84,63894.17]|38968.79/above 66766.93; 70044.09/below 47627.80|bearish / VOL EXPANSION / Very High; .004/NA; 1; .7101/-.0701|GARCH(1,1), .22/.50/.7802; 1.8217/-.9143/-.2420/0/1; parent {}; bias NA|Dec 22 22:24Z; 61479/40797.10/48408.10; NA/T/T/NA|

All active horizon counts at capture were one; no active duplicates were found.
No new `CONTRACT VIOLATION` or `DOUBLE FAILURE` appeared since 20:00Z.
The 1M id=104 v1 row is a stale legacy window (14,002.88m create lag), not a
new duplicate. The displayed 1M actual high is month-to-capture and predates
tonight's session peak.

### Historical Accuracy by Horizon

Scored rows are deduplicated by window, exclude `SUPERSEDED`, and use
`ab._close_price(outcome)`. Directional hit rate is reported only for
bullish/bearish rows; neutral RANGE success is separate. Gross bps is mean
forecast-direction-signed close return; maker4/taker10 subtract 4/10 bps.
Band close flags were independently recomputed from payload ranges; wick-in
means both realized high and low stayed inside the band. Outcome-flag cells
show `b68/b95 present (mismatch counts)`.

|H|cohort|n|non-neutral n / DIR%|neutral n / RANGE%|gross / maker4 / taker10 bps avg|c68in / c95in|wick68in / wick95in|A/B hits|invalidations|b68/b95 flags (mismatch)|v_exp !=1|calibration state|
|---|---|---:|---|---|---|---|---|---|---:|---|---:|---|
|1h|pre-Dec19|225|219 / 50.7%|6 / 66.7%|5.75 / 1.75 / -4.25|38.2% / 81.3%|1.3% / 51.6%|62/16|22|0/0 (0/0)|78|sigma .9452; drift -.0100; elasticity .9069|
|1h|Dec19+|95|72 / 47.2%|23 / 65.2%|12.41 / 8.41 / 2.41|71.6% / 89.5%|42.1% / 86.3%|31/4|5|95/95 (0/0)|19|same|
|4h|pre-Dec19|91|89 / 41.6%|2 / 100%|-5.63 / -9.63 / -15.63|40.7% / 78.0%|1.1% / 60.4%|26/8|14|0/0 (0/0)|40|sigma .9529; drift .0338; elasticity .8939|
|4h|Dec19+|23|15 / 40.0%|8 / 75.0%|8.41 / 4.41 / -1.59|78.3% / 95.7%|43.5% / 91.3%|6/2|3|23/23 (0/0)|3|same|
|1d|pre-Dec19|16|16 / 43.8%|0 / NA|75.10 / 71.10 / 65.10|31.2% / 81.2%|0% / 43.8%|4/1|2|0/0 (0/0)|5|sigma .9000; drift .0729; elasticity .8634|
|1d|Dec19+|3|2 / 50.0%|1 / 100%|-78.39 / -82.39 / -88.39|66.7% / 100%|33.3% / 100%|1/0|0|3/3 (0/0)|2|same; very small n|
|1w|pre-Dec19|2|2 / 100%|0 / NA|163.52 / 159.52 / 153.52|50% / 100%|0% / 50%|1/0|0|1/1 (0/0)|0|sigma 1.0610; drift .1500; elasticity .9422; n=2|
|1w|Dec19+|0|0 / NA|0 / NA|NA / NA / NA|NA / NA|NA / NA|0/0|0|0/0 (0/0)|0|same; no scored sample|
|1M|pre-Dec19|0|0 / NA|0 / NA|NA / NA / NA|NA / NA|NA / NA|0/0|0|0/0 (0/0)|0|missing; no scored sample|
|1M|Dec19+|0|0 / NA|0 / NA|NA / NA / NA|NA / NA|NA / NA|0/0|0|0/0 (0/0)|0|missing; no scored sample|

### Nine-Factor Audit Across All Horizons

Effective weight is the mean stored payload weight over deduplicated scored
rows; null/NaN/missing counts are across those rows. Pump scores are
`id:score@effective-weight`. Signed hit rate compares factor-score sign with
realized close-origin direction when both are directional and the factor score
is nonzero; signed gross is the mean factor-sign-signed return in bps. Readout
labels: achieved = hit rate above 50% and positive signed gross; lost = below
50% and non-positive gross; mixed = split evidence. Small samples are not
robust conclusions.

|H|category|mean weight|null/NaN/missing|pre hit/n; gross bps|Dec19+ hit/n; gross bps|pump row score@weight|
|---|---|---:|---|---|---|---|
|1h|Momentum|.1979|0/0/0|51.6%/219; +4.80|51.4%/72; +8.12|481:-.855@.19, 482:.775@.19, 484:.496@.19, 485:.999@.19, 486:.978@.19, 487:.901@.19|
|1h|Value Area|.1972|0/0/0|52.5%/219; -1.13|47.2%/72; +10.99|481:-.106@.19, 482:.440@.19, 484:.776@.19, 485:1@.19, 486:1@.19, 487:1@.19|
|1h|Taker Delta|.1856|0/0/0|50.7%/219; -1.12|52.8%/72; +16.09|481:-1@.19, 482:-1@.19, 484:1@.19, 485:1@.19, 486:1@.19, 487:.862@.19|
|1h|Open Interest|.1322|0/0/0|50.9%/218; -2.79|44.4%/72; -3.14|481:.325@.14, 482:-.402@.14, 484:.009@.14, 485:-.851@.14, 486:-.961@.14, 487:-.869@.14|
|1h|Funding|.1334|0/0/0|47.3%/207; -8.33|41.7%/72; -17.03|481:-.296@.14, 482:-.171@.14, 484:-.266@.14, 485:-.169@.14, 486:-.720@.14, 487:-.771@.14|
|1h|IV Skew|.0936|0/0/0|50.7%/219; +5.45|41.7%/72; -9.22|481:-.854@.09, 482:-1@.09, 484:-1@.09, 485:-.583@.09, 486:-.239@.09, 487:-.456@.09|
|1h|Dealer Gamma|.0199|0/0/0|54.1%/218; +1.97|52.8%/72; -.76|481:-.591@.02, 482:-.422@.02, 484:-.210@.02, 485:.442@.02, 486:.494@.02, 487:.498@.02|
|1h|Liquidation Pressure|.0208|0/0/0|55.3%/219; +2.77|50.0%/72; +12.82|481:-.054@.02, 482:.263@.02, 484:.444@.02, 485:.874@.02, 486:.912@.02, 487:.899@.02|
|1h|Price Structure|.0193|0/0/0|47.0%/219; -.09|37.5%/72; -13.51|481:-.506@.02, 482:-.276@.02, 484:-.169@.02, 485:.997@.02, 486:1@.02, 487:1@.02|
|4h|Momentum|.1908|0/0/0|50.6%/89; +12.08|33.3%/15; -14.17|478:.253@.19, 483:.496@.19|
|4h|Value Area|.2060|0/0/0|55.1%/89; +23.85|46.7%/15; +2.38|478:.847@.19, 483:.776@.19|
|4h|Taker Delta|.1718|0/0/0|37.1%/89; -33.00|60.0%/15; +35.39|478:.611@.19, 483:1@.19|
|4h|Open Interest|.1416|0/0/0|47.2%/89; +5.26|40.0%/15; -19.60|478:-.373@.14, 483:.009@.14|
|4h|Funding|.1298|0/0/0|46.4%/84; -16.87|40.0%/15; -4.36|478:-.485@.14, 483:-.266@.14|
|4h|IV Skew|.0959|0/0/0|49.4%/89; +10.34|40.0%/15; -21.55|478:-.993@.09, 483:-1@.09|
|4h|Dealer Gamma|.0216|0/0/0|54.7%/86; +28.46|46.7%/15; -3.75|478:-1@.02, 483:-1@.02|
|4h|Liquidation Pressure|.0214|0/0/0|52.8%/89; +15.53|46.7%/15; +13.13|478:.388@.02, 483:.444@.02|
|4h|Price Structure|.0211|0/0/0|50.6%/89; +8.20|26.7%/15; -44.89|478:-.051@.02, 483:-.169@.02|
|1d|Momentum|.1860|0/0/0|50.0%/16; -145.26|0%/2; -214.32|457:.440@.19|
|1d|Value Area|.1706|0/0/0|50.0%/16; -8.28|50.0%/2; +78.39|457:-.087@.19|
|1d|Taker Delta|.2007|0/0/0|75.0%/16; +237.55|50.0%/2; -78.39|457:-.075@.19|
|1d|Open Interest|.1599|0/0/0|56.2%/16; -34.19|50.0%/2; -78.39|457:.943@.14|
|1d|Funding|.1382|0/0/0|46.7%/15; -7.26|50.0%/2; -78.39|457:.827@.14|
|1d|IV Skew|.0894|0/0/0|56.2%/16; +78.44|50.0%/2; -78.39|457:-.756@.09|
|1d|Dealer Gamma|.0182|0/0/0|43.8%/16; +48.42|50.0%/2; +78.39|457:-.685@.02|
|1d|Liquidation Pressure|.0171|0/0/0|37.5%/16; +39.51|50.0%/2; +78.39|457:-.385@.02|
|1d|Price Structure|.0199|0/0/0|62.5%/16; +117.22|50.0%/2; +78.39|457:-.913@.02|
|1w|Momentum|.1945|0/0/0|50.0%/2; +81.08|NA/0; NA|427:-.092@.19|
|1w|Value Area|.1872|0/0/0|100%/2; +163.52|NA/0; NA|427:-.085@.19|
|1w|Taker Delta|.2141|0/0/0|100%/2; +163.52|NA/0; NA|427:.432@.19|
|1w|Open Interest|.1166|0/0/0|0%/2; -163.52|NA/0; NA|427:.985@.14|
|1w|Funding|.1338|0/0/0|0%/2; -163.52|NA/0; NA|427:.109@.14|
|1w|IV Skew|.0955|0/0/0|100%/2; +163.52|NA/0; NA|427:-.973@.09|
|1w|Dealer Gamma|.0190|0/0/0|0%/2; -163.52|NA/0; NA|427:0@.02|
|1w|Liquidation Pressure|.0192|0/0/0|50%/2; +81.08|NA/0; NA|427:.093@.02|
|1w|Price Structure|.0204|0/0/0|50%/2; -81.08|NA/0; NA|427:.511@.02|
|1M|Momentum|NA|0/0/0|NA/0; NA|NA/0; NA|1:-.421@.20, 104:.878@.19|
|1M|Value Area|NA|0/0/0|NA/0; NA|NA/0; NA|1:-.456@.20, 104:-1@.19|
|1M|Taker Delta|NA|0/0/0|NA/0; NA|NA/0; NA|1:-1@.20, 104:-.592@.19|
|1M|Open Interest|NA|0/0/0|NA/0; NA|NA/0; NA|1:.997@.15, 104:1@.14|
|1M|Funding|NA|0/0/0|NA/0; NA|NA/0; NA|1:.221@.15, 104:.209@.14|
|1M|IV Skew|NA|0/0/0|NA/0; NA|NA/0; NA|1:-.959@.10, 104:-1@.09|
|1M|Dealer Gamma|NA|0/0/0|NA/0; NA|NA/0; NA|1:NA, 104:-1@.02|
|1M|Liquidation Pressure|NA|0/0/0|NA/0; NA|NA/0; NA|1:NA, 104:-.348@.02|
|1M|Price Structure|NA|0/0/0|NA/0; NA|NA/0; NA|1:NA, 104:-.969@.02|

- Live selected rows have no null/NaN factor scores. Legacy superseded 1M id=1
    lacks score fields for Dealer Gamma, Liquidation Pressure, and Price
    Structure; active 1M id=104 has all nine finite scores. Historical null /
    NaN / missing counts above apply only to deduplicated scored rows.

Readout by timeframe (pre-Dec19 / Dec19+): 1h achieved Momentum, IV Skew,
Dealer Gamma, Liquidation Pressure / Momentum, Taker Delta; mixed Value Area,
Taker Delta, Open Interest / Value Area, Dealer Gamma, Liquidation Pressure;
lost Funding, Price Structure / Open Interest, Funding, IV Skew, Price
Structure. 4h achieved Momentum, Value Area, Dealer Gamma, Liquidation
Pressure, Price Structure / Taker Delta; mixed Open Interest, IV Skew / Value
Area, Liquidation Pressure; lost Taker Delta, Funding / Momentum, Open
Interest, Funding, IV Skew, Dealer Gamma, Price Structure. 1d achieved Taker
Delta, IV Skew, Price Structure / none; mixed Momentum, Value Area, Open
Interest, Dealer Gamma, Liquidation Pressure / Value Area, Taker Delta, Open
Interest, Funding, IV Skew, Dealer Gamma, Liquidation Pressure, Price
Structure; lost Funding / Momentum. Post-Dec19 1d is n=2. 1w achieved Value
Area, Taker Delta, IV Skew; mixed Momentum, Liquidation Pressure, Price
Structure; lost Open Interest, Funding, Dealer Gamma (n=2; no Dec19+ rows).
1M has no deduplicated scored outcomes; no achievement/loss conclusion is
supported.

### Top r95 Breakouts and Anomaly Check

|H|rank|row|window open UTC|realized extreme|r95 boundary|signed break / boundary %|
|---|---:|---:|---|---:|---:|---|
|1h|1|351|Dec 18 14:00Z|45,503.50|44,219.73|+1,283.77 / +2.903%|
|1h|2|133|Dec 11 15:00Z|46,991.20|45,853.59|+1,137.61 / +2.481%|
|1h|3|484|Dec 22 20:00Z|47,088.20|46,064.16|+1,024.04 / +2.223%|
|1h|4|294|Dec 16 18:00Z|43,575.80|42,790.38|+785.42 / +1.836%|
|1h|5|486|Dec 22 22:00Z|49,580.00|48,845.26|+734.74 / +1.504%|
|4h|1|483|Dec 22 20:00Z|49,580.00|46,818.92|+2,761.08 / +5.897%|
|4h|2|34|Dec 4 20:00Z|41,692.80|43,726.39|-2,033.59 / -4.651%|
|4h|3|27|Dec 3 20:00Z|54,563.60|52,548.08|+2,015.52 / +3.836%|
|4h|4|68|Dec 9 12:00Z|50,904.80|49,036.90|+1,867.90 / +3.809%|
|4h|5|46|Dec 6 12:00Z|47,318.80|45,629.87|+1,688.93 / +3.701%|
|1d|1|64|Dec 9 00:00Z|51,185.30|48,319.05|+2,866.25 / +5.932%|
|1d|2|42|Dec 6 00:00Z|47,318.80|45,182.60|+2,136.20 / +4.728%|
|1d|3|301|Dec 17 00:00Z|46,469.60|45,077.58|+1,392.02 / +3.088%|
|1d|4|28|Dec 4 00:00Z|41,692.80|43,007.39|-1,314.59 / -3.057%|
|1d|5|50|Dec 7 00:00Z|48,744.70|47,670.98|+1,073.72 / +2.252%|
|1d|Tonight (additional)|457|Dec 22 00:00Z|49,580.00|48,601.99|+978.01 / +2.012%|

- Since 20:00Z: zero new contract violations and zero double failures.
- Active rows at capture: 1 per horizon; duplicates: zero per active window.
- Stale-window anomaly: legacy 1M id=104 v1 remains active with 14,002.88m
    create lag. No other active window was missing or stale.
- Band outcome flags: pre-Dec19 rows have no stored b68/b95-close flags;
    post-Dec19 eligible rows have flags on every row. Recomputed payload band
    membership matched every stored flag (zero mismatches). These outcome flags
    are not the separate historical `b68o_half` metric.

### Locked-Math Root Cause (Read-Only)

- In `core/qf_horizons.py:3250-3262`, the builder computes alignment and calls
    `_velocity_tail_scaling`. Its helper at lines 757-768 multiplies the
    velocity activation and sigma gate by `max(0, align_score)`. On 1h id=486,
    `velocity_ratio=6.6021`, `align_score=-0.1983`,
    `velocity_sigma_log_ratio=+0.1509`, `velocity_sigma_signal=0`, and
    `velocity_expansion_factor=1.0`. Velocity was not below threshold; the
    helper signal is `max(0,tanh(log(ratio)+0.5*sigma_log_ratio)) *`
    `max(0,tanh(log(ratio))) * max(0,align_score)`. Ratio and sigma terms were
    positive; negative directional alignment zeroed the expansion signal.
- The id=486 `top_down_velocity_context` was empty `{}`. Parent log-space
    blending at lines 3268-3272 therefore did not cause this row's 1.0 result.
    The selected rows also had `drift_scale=1.0`; there was no HTF drift clamp.
- The exact drift term at line 3283 is
    `net_score * drift_scale * velocity_expansion_factor * 0.45 * sigmas`.
    Thus id=486's net score was only 0.358 and its tail multiplier stayed 1.0;
    id=483 net=0.291 and id=457 net=0.193 also stayed small, with expansion
    1.0. Opposing inputs on id=486 included Open Interest -0.961, Funding -0.720,
    and IV Skew -0.239 despite positive Momentum, Value Area, Taker Delta,
    Liquidation Pressure and Price Structure.
- Observed labels were id=486 `VOL EXPANSION`, id=483 `NORMAL`, and id=457 / 427
    `IV CRUSH / OVERPRICED`; their iv_rv_spread values were -0.1178, +0.0403,
    +0.1123 and +0.2902 respectively. The label alone did not expand the
    projected targets. GARCH/IV bands remained narrower than the realized burst.
- Early target completion is independently time-stamped: id=486 A target
    `$48,144.29` hit at 22:03Z, 12 minutes before the peak's 22:15Z candle.
    The committed A-hit row remained terminal; it was not recalculated against
    later prices. The 4h and 1d A targets also hit at 20:27Z and 02:23Z.

### Tomorrow Worklist (Human Approval Required)

No math, weights, calibration, or locked code was changed. Review these
evidence-backed options before authorizing any implementation:

1. Reproduce the id=486 alignment calculation and trace why the IV-skew /
     directional-alignment gate was negative while velocity ratio was 6.6021.
2. Walk-forward test the existing alignment gate, sigma gate, and 0.45 drift
     factor separately; compare tail coverage and direction by horizon before
     proposing any formula change.
3. Audit the locked A-hit terminal lifecycle against post-hit moves; preserve
     the committed row and evaluate any prospective display/update policy only
     with an approved contract and tests.
4. Verify OI, Funding, IV Skew, and higher-timeframe inputs/availability on
     surge rows; do not manually override factor scores or auto-recalibrate.
5. Keep 1M id=104 flagged as legacy/stale; request explicit human approval
     before any replacement or database write.
6. Re-run the same read-only five-horizon audit after the next rollovers and
     compare observed bands, flags, and category samples.

## 4h

### Pre-Dec 19

- n=91; DIR=42.9%
- HIT=13 MET=0 MISSED=65 INV=13
- b68c=40.7%; b68o_half=69.2%
- origin_in_r68=14.3%
- b95c=78.0%; H=54.9%; L=20.9%
- proj-origin=-2.090%; act-origin=-0.112%
- Factor attribution (correct/total; other):
- Momentum: 38/91 41.8%; other=13
- Value Area: 43/91 47.3%; other=13
- Taker Delta: 29/91 31.9%; other=13
- Open Interest: 39/91 42.9%; other=13
- Funding: 34/91 37.4%; other=13
- IV Skew: 38/91 41.8%; other=13
- Dealer Gamma: 41/91 45.1%; other=13
- Liquidation Pressure: 44/91 48.4%; other=13
- Price Structure: 40/91 44.0%; other=13
- target_hit_ms latency: p50=124.0m n=34

### Dec 19+

- n=22; DIR=54.5%
- HIT=6 MET=0 MISSED=13 INV=3
- b68c=77.3%; b68o_half=72.7%
- origin_in_r68=100.0%
- b95c=95.5%; H=59.1%; L=31.8%
- proj-origin=-0.059%; act-origin=-0.012%
- Factor attribution (correct/total; other):
- Momentum: 9/22 40.9%; other=0
- Value Area: 10/22 45.5%; other=0
- Taker Delta: 14/22 63.6%; other=0
- Open Interest: 10/22 45.5%; other=0
- Funding: 9/22 40.9%; other=0
- IV Skew: 10/22 45.5%; other=0
- Dealer Gamma: 8/22 36.4%; other=0
- Liquidation Pressure: 12/22 54.5%; other=0
- Price Structure: 5/22 22.7%; other=0
- target_hit_ms latency: p50=16.0m n=19

- Current-window row: id=478; status=SCENARIO A ACTIVE.
- Active H clock PKT: 2026-12-23 00:50.
- Active L clock PKT: 2026-12-22 22:00.
- Active C clock PKT: 2026-12-23 01:00.
- Dec 15 crash benchmark, 05:33 PKT: high $59,672.51,
  close $52,739.41, low $52,739.40; invalidation $61,167.31.
- Self-audit: review this horizon's outcomes separately.
- Shared fixed math applies; no horizon-specific math.

## 1d

### Pre-Dec 19

- n=16; DIR=43.8%
- HIT=2 MET=0 MISSED=12 INV=2
- b68c=31.2%; b68o_half=68.8%
- origin_in_r68=6.2%
- b95c=81.2%; H=25.0%; L=12.5%
- proj-origin=-6.105%; act-origin=-0.784%
- Factor attribution (correct/total; other):
- Momentum: 7/16 43.8%; other=2
- Value Area: 6/16 37.5%; other=2
- Taker Delta: 10/16 62.5%; other=2
- Open Interest: 8/16 50.0%; other=2
- Funding: 7/16 43.8%; other=2
- IV Skew: 7/16 43.8%; other=2
- Dealer Gamma: 5/16 31.2%; other=2
- Liquidation Pressure: 4/16 25.0%; other=2
- Price Structure: 8/16 50.0%; other=2
- target_hit_ms latency: p50=903.0m n=5

### Dec 19+

- n=3; DIR=66.7%
- HIT=1 MET=0 MISSED=2 INV=0
- b68c=66.7%; b68o_half=66.7%
- origin_in_r68=100.0%
- b95c=100.0%; H=0.0%; L=33.3%
- proj-origin=-0.334%; act-origin=-0.475%
- Factor attribution (correct/total; other):
- Momentum: 1/3 33.3%; other=0
- Value Area: 1/3 33.3%; other=0
- Taker Delta: 1/3 33.3%; other=0
- Open Interest: 1/3 33.3%; other=0
- Funding: 1/3 33.3%; other=0
- IV Skew: 2/3 66.7%; other=0
- Dealer Gamma: 1/3 33.3%; other=0
- Liquidation Pressure: 2/3 66.7%; other=0
- Price Structure: 2/3 66.7%; other=0
- target_hit_ms latency: p50=137.0m n=1

- Current-window row: id=457; status=SCENARIO A TARGET HIT.
- Active H clock PKT: 2026-12-23 03:00.
- Active L clock PKT: 2026-12-22 13:00.
- Active C clock PKT: 2026-12-23 05:00.
- Dec 15 crash benchmark, 05:33 PKT: high $59,672.51,
  close $52,739.41, low $52,739.40; invalidation $61,167.31.
- Self-audit: review this horizon's outcomes separately.
- Shared fixed math applies; no horizon-specific math.

## 1w

### Pre-Dec 19

- n=2; DIR=100.0%
- HIT=1 MET=0 MISSED=1 INV=0
- b68c=50.0%; b68o_half=100.0%
- origin_in_r68=50.0%
- b95c=100.0%; H=50.0%; L=50.0%
- proj-origin=-6.854%; act-origin=-1.635%
- Factor attribution (correct/total; other):
- Momentum: 1/2 50.0%; other=0
- Value Area: 2/2 100.0%; other=0
- Taker Delta: 2/2 100.0%; other=0
- Open Interest: 0/2 0.0%; other=0
- Funding: 0/2 0.0%; other=0
- IV Skew: 2/2 100.0%; other=0
- Dealer Gamma: 0/2 0.0%; other=0
- Liquidation Pressure: 1/2 50.0%; other=0
- Price Structure: 1/2 50.0%; other=0
- target_hit_ms latency: no latched target timestamps

### Dec 19+

- n=0; DIR=NA
- HIT=0 MET=0 MISSED=0 INV=0
- b68c=NA; b68o_half=NA
- origin_in_r68=NA
- b95c=NA; H=NA; L=NA
- proj-origin=NA; act-origin=NA
- Factor attribution (correct/total; other):
- Momentum: 0/0 NA; other=0
- Value Area: 0/0 NA; other=0
- Taker Delta: 0/0 NA; other=0
- Open Interest: 0/0 NA; other=0
- Funding: 0/0 NA; other=0
- IV Skew: 0/0 NA; other=0
- Dealer Gamma: 0/0 NA; other=0
- Liquidation Pressure: 0/0 NA; other=0
- Price Structure: 0/0 NA; other=0
- target_hit_ms latency: no latched target timestamps

- Current-window row: id=427; status=SCENARIO A ACTIVE.
- Active H clock PKT: 2026-12-26 13:00.
- Active L clock PKT: 2026-12-23 13:00.
- Active C clock PKT: 2026-12-28 05:00.
- Dec 15 crash benchmark, 05:33 PKT: high $59,672.51,
  close $52,739.41, low $52,739.40; invalidation $61,167.31.
- Self-audit: review this horizon's outcomes separately.
- Shared fixed math applies; no horizon-specific math.

## 1M

### Pre-Dec 19

- n=0; DIR=NA
- HIT=0 MET=0 MISSED=0 INV=0
- b68c=NA; b68o_half=NA
- origin_in_r68=NA
- b95c=NA; H=NA; L=NA
- proj-origin=NA; act-origin=NA
- Factor attribution (correct/total; other):
- Momentum: 0/0 NA; other=0
- Value Area: 0/0 NA; other=0
- Taker Delta: 0/0 NA; other=0
- Open Interest: 0/0 NA; other=0
- Funding: 0/0 NA; other=0
- IV Skew: 0/0 NA; other=0
- Dealer Gamma: 0/0 NA; other=0
- Liquidation Pressure: 0/0 NA; other=0
- Price Structure: 0/0 NA; other=0
- target_hit_ms latency: no latched target timestamps

### Dec 19+

- n=0; DIR=NA
- HIT=0 MET=0 MISSED=0 INV=0
- b68c=NA; b68o_half=NA
- origin_in_r68=NA
- b95c=NA; H=NA; L=NA
- proj-origin=NA; act-origin=NA
- Factor attribution (correct/total; other):
- Momentum: 0/0 NA; other=0
- Value Area: 0/0 NA; other=0
- Taker Delta: 0/0 NA; other=0
- Open Interest: 0/0 NA; other=0
- Funding: 0/0 NA; other=0
- IV Skew: 0/0 NA; other=0
- Dealer Gamma: 0/0 NA; other=0
- Liquidation Pressure: 0/0 NA; other=0
- Price Structure: 0/0 NA; other=0
- target_hit_ms latency: no latched target timestamps

- Current-window row: id=104; status=SCENARIO A ACTIVE.
- Active H clock PKT: 2026-12-17 22:22.
- Active L clock PKT: 2027-01-01 05:00.
- Active C clock PKT: 2027-01-01 05:00.
- Dec 15 crash benchmark, 05:33 PKT: high $59,672.51,
  close $52,739.41, low $52,739.40; invalidation $61,167.31.
- Self-audit: review this horizon's outcomes separately.
- Shared fixed math applies; no horizon-specific math.

### 2026-12-22 23:26Z / 2026-12-23 04:26P — Critique Addendum & Tomorrow Engineering Queue

- **No invalidation / Scenario B:** During the burst, the active 1h/4h/1d/1w
    plans were bullish and had already hit Scenario A. Their invalidations were
    below price; Scenario B is the downside reversal plan. There is no upside
    breakout or `R95 BREAK EXPANSION OVERRIDE` state in the current contract.
- **Primary math flaw, `core/qf_horizons.py:757`:** 1h id=486 had
    `velocity_ratio=6.6021`, but `align_score=-0.1983`; `max(0, align_score)`
    forced the velocity expansion signal to 0 and left the multiplier at 1.0.
    This muted tail expansion during a violent squeeze, where contrarian factors
    can diverge from the move.
- **Magnitude/drift flaw, `core/qf_horizons.py:3283`:** The `0.45` damping
    multiplied by low net scores left 4h id=483 target only +$188.28 over origin
    and 1d id=457 +$227.96, versus realized peak moves of +$4,160.50 and
    +$4,553.40. Historical Dec19+ 1h/4h losses in OI, Funding, IV Skew, and Price
    Structure, plus 4h Momentum, are documented above; these are associations,
    not causal proof.
- **What worked:** 1w id=427 projected H=$50,497.19, covering the $49,580.00
    peak by $917.19; both 1w bands held.
- **Reality benchmark:** Drop any 98% single-sided expectation. Live money on
    1h/4h QF calls remains PAUSED until shadow-tested out-of-sample with fees and
    at least n=40-60 observations.

#### Tomorrow: Read-Only-First Design Queue (Human Approval Required)

1. Shadow-test decoupling velocity tail expansion from directional
     `max(0, align_score)` at `qf_horizons.py:757`.
2. Design an `R95 BREAK / EXPANSION OVERRIDE` display/state linking early-hit
     horizons to HTF or structural magnets; do not activate it in live math.
3. Run out-of-sample factor ablations for losing 1h/4h categories: OI,
     Funding, IV Skew, Price Structure, and 4h Momentum. Keep math locked until
     the results are independently verified.

- Morning follow-up: inspect final close scores for 4h id=483 and 1d id=457
    after the 00:00Z / 05:00P rollover.

**File ownership contract:** `QF_ACCURACY_AUDIT.md` owns full numbers, tables,
category verdicts, and code forensics; `MEMORY.md` owns the QF handover and
checkpoints; `APPNOTES.md` is a short app/ops changelog; the separate parked-
context memory owns external analyst context, and its companion notes file is
pointer-only.
