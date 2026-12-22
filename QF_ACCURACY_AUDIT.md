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
