"""The Active Trade desk's arithmetic: the stop, the timed targets, the pullback band, the schedule.

The spec asks for four things a trader can act on, and every one of them is a measurement rather than an
opinion, so all of it lives here in code and none of it is asked of a model:

* *Stop-loss verification.* A stop is not judged by its distance but by what sits between it and price.
  Resting liquidity gets swept before a level gives way, so a stop placed nearer than the pool below a
  long is a stop that will be hunted on the way to a move that then goes the trader's way. When the given
  stop is unsafe the engine proposes one beyond the protective structure instead.
* *Timed take-profits.* The price of a target comes from the volatility bands - where price can actually
  reach inside the horizon - and its *time* comes from the Fibonacci time zones already computed for the
  charts. A target with no date is a wish, so a target that cannot be dated says so.
* *The pullback band.* Measured, not assumed: the distribution of adverse excursions over the lookback,
  so the card can say which drawdown is ordinary and which one breaks the thesis. This is the number that
  stops a trader closing a good position during a normal retracement.
* *The monitoring schedule.* The exact candle closes to look at, in PKT and UTC, from the same arithmetic
  the war rooms anchor to.

Nothing here decides whether a trade is good; that is the trade desk's ten sub-agents and their Head."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from core.agents.recon_profiles import DAY_MS, HOUR_MS, MONDAY_OFFSET_MS, WEEK_MS
# one definition, imported rather than repeated: app.py reached for trades.DEFAULT_ATR_PCT on the
# no-ATR path and got an AttributeError, because the constant only existed in core.traps
from core.traps import DEFAULT_ATR_PCT

LONG, SHORT = "LONG", "SHORT"
# A stop has to sit beyond the structure that protects it, by enough that the wick which takes the
# structure does not also take the stop. Half an ATR is the same buffer the trap desk invalidates on.
STOP_BUFFER_ATR = 0.5
# Inside a major print's window (FOMC, an election: core.indicators.event_regime) the buffer is this instead,
# for the spread and slippage of the print (his v28 macro-event expansion).
EVENT_STOP_BUFFER_ATR = 1.5
# Closer than this to price and the stop is inside the noise: normal bar range alone would trigger it.
MIN_STOP_ATR = 0.75
# Levels within this of one another are one cluster, and a stop belongs beyond the whole cluster rather
# than between two levels that price will take in a single move.
CLUSTER_ATR = 1.0
# A stop is hunted when liquidity sits this close beyond it: near enough that the wick which takes the
# liquidity also takes the stop. Anything further beyond is just a level further away.
HUNT_ATR = 1.0
# A resting liquidation cluster smaller than this (notional, one venue) is not enough forced flow to move
# price, so it is not a hazard; above it, the flush that forces those positions out is where price trades to.
MIN_CLUSTER_USD = 5_000_000
TARGET_SIGMAS = (1.0, 2.0, 3.0)
# The plan's layout. TREND is the usual three targets off the volatility bands. MEAN_REVERSION is the
# conservative plan a counter-trend trade gets (his v28: against the higher desks' bias): what a return
# to value gives - the point of control, then the far edge of value - and no third target reaching for
# expansion against the higher timeframes.
TREND, MEAN_REVERSION = "trend", "mean-reversion"
# Percentiles of the measured adverse excursion: the first is an ordinary pullback, the second is the
# edge of ordinary, and past the third the move that was expected is not happening.
PULLBACK_PCTILES = (50, 80, 95)

TF_MS = {"15m": 15 * 60_000, "1h": HOUR_MS, "4h": 4 * HOUR_MS, "1d": DAY_MS, "1w": WEEK_MS}


# Pakistan Standard Time is UTC+5 and has had no daylight saving since 2009, so a fixed offset is exact
# for every date. Deliberately not `zoneinfo`: that needs a timezone database, which is an undeclared
# dependency here, and a missing one on the deploy host would be a crash rather than a wrong label.
LOCAL_OFFSET_MS = 5 * HOUR_MS
LOCAL_LABEL = "PKT"


def _utc(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000, timezone.utc)


def _local(ms: int) -> datetime:
    """The same instant, read in PKT. Display only - every boundary in this module stays UTC, because
    the exchange candles it aligns to are UTC candles."""
    return _utc(ms + LOCAL_OFFSET_MS)


# ---------- pre-invalidation (his Section 6): what the entry rests on, and when it shifts ----------
FLOW_AGAINST = {LONG: ("bearish absorption", "confirming down"), SHORT: ("bullish absorption", "confirming up")}
FLOW_WORD = {"bearish absorption": "sellers met every bid as price rose",
             "confirming down": "sellers are winning at market as price falls",
             "bullish absorption": "buyers took everything offered as price fell",
             "confirming up": "buyers are winning at market as price rises"}
WALL_FOR = {LONG: ("put_wall", "put wall"), SHORT: ("call_wall", "call wall")}


@dataclass(frozen=True)
class Shift:
    kind: str     # flow | wall
    key: str      # the dedup key: one alert per distinct shift, not one per pass
    note: str


def flow_and_walls(state: dict, timeframe: str, gamma: dict | None) -> dict:
    """The desk's read of what a position rests on, side-free: the order-flow state on the trade's chart and
    both dealers' walls. Built the same way at open and on every later pass, so the two can be compared."""
    cd = (((state or {}).get("liquidity") or {}).get(timeframe) or {}).get("cumulative_delta") or {}
    g = gamma or {}
    return {"timeframe": timeframe, "flow_state": cd.get("state") or None,
            "put_wall": g.get("put_wall"), "call_wall": g.get("call_wall")}


def entry_basis(ctx: dict, side: str) -> dict:
    """What this side's entry rests on, recorded in the plan: the flow read and the wall on its side."""
    key, name = WALL_FOR.get(side, WALL_FOR[LONG])
    return {"timeframe": ctx.get("timeframe"), "flow_state": ctx.get("flow_state"), "wall": ctx.get(key),
            "wall_kind": name}


def shifts(plan: dict, side: str, stop: float, now: dict) -> list[Shift]:
    """What has turned against an open position before its stop is touched.

    flow: the order flow on the trade's chart now reads against the side when it did not at entry.
    wall: the dealers' wall the entry rested on is gone, or has moved beyond the stop, so the floor (or
    ceiling) the stop was placed under is no longer there. A card opened before the basis was recorded
    warns of nothing: there is nothing to compare."""
    basis = (plan or {}).get("basis") or {}
    out: list[Shift] = []
    if not basis:
        return out
    against = FLOW_AGAINST.get(side, ())
    fs = now.get("flow_state")
    if fs in against and basis.get("flow_state") not in against:
        tf = now.get("timeframe") or basis.get("timeframe") or "trade"
        was = f" (at entry: {basis['flow_state']})" if basis.get("flow_state") else ""
        out.append(Shift("flow", f"shift:flow:{fs}",
                         f"the order flow on the {tf} chart has turned against the position: {FLOW_WORD[fs]}{was}"))
    then = basis.get("wall")
    if then is not None:
        key, name = WALL_FOR.get(side, WALL_FOR[LONG])
        name = basis.get("wall_kind") or name
        wall_now = now.get(key)
        where, edge = ("under", "floor") if side == LONG else ("over", "ceiling")
        if wall_now is None:
            out.append(Shift("wall", "shift:wall:gone",
                             f"the {name} that stood {where} the entry at ${float(then):,.0f} is no longer there: "
                             f"the dealers' {edge} is gone"))
        elif (float(wall_now) != float(then)
              and ((side == LONG and float(wall_now) < float(stop))
                   or (side == SHORT and float(wall_now) > float(stop)))):
            out.append(Shift("wall", f"shift:wall:{int(float(wall_now))}",
                             f"the {name} has moved from ${float(then):,.0f} to ${float(wall_now):,.0f}, beyond your "
                             f"stop at ${float(stop):,.0f}: the dealers' {edge} is no longer yours"))
    return out


def fmt_when(ms: int | None, seconds: bool = False) -> str:
    """A time a trader can set an alarm by: UTC first, PKT after it in brackets, with the date.

        14:00 UTC (19:00 PKT - Thu 15 Oct)
        23:00 UTC Wed 14 Oct (04:00 PKT - Thu 15 Oct)     when the two fall on different dates

    UTC leads because every candle, close and checkpoint in this system is a UTC boundary - it is the
    time the engine works in. PKT follows in brackets so the trader never adds five hours in their head.
    The UTC date is written only when it differs from the PKT date."""
    if ms is None:
        return "no date"
    local, utc = _local(ms), _utc(ms)
    clock = "%H:%M:%S" if seconds else "%H:%M"
    utc_date = "" if local.strftime("%d %b") == utc.strftime("%d %b") else f" {utc:%a %d %b}"
    return f"{utc:{clock}} UTC{utc_date} ({local:{clock}} {LOCAL_LABEL} - {local:%a %d %b})"


def fmt_date(ms: int | None) -> str:
    """A calendar date, for values that are a date and not a moment (a daily close, a weekly report).
    It is the UTC date: these are UTC calendar days, and a clock time beside them would be invented."""
    if ms is None:
        return "no date"
    return f"{_utc(ms):%a %d %b}"


# ---------- the stop ----------
@dataclass(frozen=True)
class StopVerdict:
    side: str
    given: float | None
    proposed: float
    verdict: str                 # sound | would be hunted | inside the noise | on the wrong side | supplied
    protects_at: float | None    # the structure the proposed stop sits beyond
    protects_kind: str
    reasons: tuple[str, ...] = ()

    @property
    def sound(self) -> bool:
        return self.verdict == "sound"

    @property
    def stop(self) -> float:
        """What to actually trade: the given stop when it is sound, otherwise the proposed one."""
        return self.given if (self.given is not None and self.sound) else self.proposed


def _hazards(state: dict, side: str, entry: float, timeframe: str) -> list[tuple[float, str]]:
    """Everything between entry and a stop that price is likely to reach for first, nearest last.

    For a long these are the levels *below* entry: resting sellside liquidity, the last swing low, the
    value-area low. Each one is a place price can trade to and recover from."""
    long = side == LONG
    out: list[tuple[float, str]] = []

    def add(level, kind):
        if level is None:
            return
        try:
            value = float(level)
        except (TypeError, ValueError):
            return
        if value <= 0:
            return
        if (value < entry) if long else (value > entry):
            out.append((value, kind))

    liq = ((state.get("liquidity") or {}).get(timeframe) or {})
    pools = liq.get("pools") or {}
    pool = pools.get("sellside" if long else "buyside") or {}
    add(pool.get("price"), "resting liquidity")

    vp = liq.get("volume_profile") or {}
    add(vp.get("value_area_low" if long else "value_area_high"), "the value area edge")

    # swing_low / swing_high live on the structure block, which is also where the last BOS or CHoCH
    # carries the level it broke
    structure = ((state.get("smc") or {}).get(timeframe) or {}).get("structure") or {}
    add(structure.get("swing_low" if long else "swing_high"), "the last swing")
    add((structure.get("last_event") or {}).get("level"), "the structural level")

    # resting liquidation clusters (Hyperliquid, on-chain positions; state["liquidation_levels"]): a stop
    # just beyond one is taken by the flush that forces those positions out
    levels = state.get("liquidation_levels") or {}
    if levels.get("available"):
        venue = levels.get("venue") or "Hyperliquid"
        for c in levels.get("longs" if long else "shorts") or []:
            try:
                notional = float(c.get("notional_usd") or 0)
            except (TypeError, ValueError):
                continue
            if notional >= MIN_CLUSTER_USD:
                add(c.get("price"), f"{venue} {'long' if long else 'short'} liquidations (${notional / 1e6:,.0f}M)")

    # nearest to entry first, so the first hazard is the one price meets soonest
    return sorted(out, key=lambda pair: -pair[0] if long else pair[0])


def _protective(hazards: list[tuple[float, str]], long: bool, entry: float,
                atr: float) -> tuple[float | None, str]:
    """The structure a stop should sit beyond: the nearest hazard far enough from entry to be outside the
    noise, extended through any cluster of levels within CLUSTER_ATR of it.

    Taking the deepest hazard instead put the stop five ATR from entry on real candles, which leaves no
    trade worth taking; taking the nearest put it inside a single bar's range."""
    usable = [(lvl, kind) for lvl, kind in hazards if abs(entry - lvl) >= atr * MIN_STOP_ATR]
    if not usable:
        return None, ""
    anchor, kind = usable[0]
    kinds = [kind]
    changed = True
    while changed:                      # walk outwards through levels that price would take in one move
        changed = False
        for lvl, k in usable:
            beyond = (lvl < anchor) if long else (lvl > anchor)
            if beyond and abs(lvl - anchor) <= atr * CLUSTER_ATR:
                anchor, changed = lvl, True
                kinds.append(k)
    label = kinds[0] if len(kinds) == 1 else f"a cluster of {len(kinds)} levels ending at {kinds[-1]}"
    return anchor, label


def verify_stop(state: dict, side: str, entry: float, given: float | None, timeframe: str,
                atr: float) -> StopVerdict:
    """Is this stop structurally sound, or will it be hunted on the way to the trade working?"""
    long = side == LONG
    hazards = _hazards(state, side, entry, timeframe)
    regime = state.get("event_regime") or {}
    buffer = atr * (EVENT_STOP_BUFFER_ATR if regime.get("active") else STOP_BUFFER_ATR)
    anchor, protects_kind = _protective(hazards, long, entry, atr)
    if anchor is not None:
        proposed = anchor - buffer if long else anchor + buffer
    else:
        # nothing to hide behind: fall back to a multiple of range, which is honest about being a default
        proposed = entry - 2 * atr if long else entry + 2 * atr
        protects_kind = "no structure far enough from entry, so a two-ATR default"
    proposed = round(proposed, 2)

    reasons: list[str] = []
    if regime.get("active"):
        reasons.append(f"Event regime ({regime.get('title') or 'major print'}): the stop sits {EVENT_STOP_BUFFER_ATR:g} "
                       f"ranges behind the structure instead of {STOP_BUFFER_ATR:g}, for the print's spread and slippage.")
    if anchor is not None:
        reasons.append(f"{protects_kind} sits at {anchor:,.0f}; a stop belongs "
                       f"{'below' if long else 'above'} it, not inside it")

    if given is None:
        return StopVerdict(side, None, proposed, "supplied", anchor, protects_kind,
                           tuple(reasons + ["No stop was given, so the engine placed one from structure."]))

    if (given >= entry) if long else (given <= entry):
        return StopVerdict(side, given, proposed, "on the wrong side", anchor, protects_kind,
                           tuple(reasons + [f"A {side.lower()} stop has to sit "
                                            f"{'below' if long else 'above'} the entry."]))

    if abs(entry - given) < atr * MIN_STOP_ATR:
        reasons.append(f"The stop is {abs(entry - given):,.0f} from entry, inside a single {timeframe} "
                       f"range of {atr:,.0f}: ordinary noise would take it out.")
        return StopVerdict(side, given, proposed, "inside the noise", anchor, protects_kind, tuple(reasons))

    hunted = [(lvl, kind) for lvl, kind in hazards
              if ((lvl < given) if long else (lvl > given)) and abs(given - lvl) <= atr * HUNT_ATR]
    if hunted:
        lvl, kind = max(hunted, key=lambda p: p[0]) if long else min(hunted, key=lambda p: p[0])
        reasons.append(f"{kind} at {lvl:,.0f} sits just {abs(given - lvl):,.0f} beyond the stop, so the "
                       f"wick that takes that liquidity takes the stop with it - the sweep that usually "
                       f"precedes the move.")
        return StopVerdict(side, given, proposed, "would be hunted", anchor, protects_kind, tuple(reasons))

    reasons.append(f"The stop sits beyond the levels price reaches for first on the {timeframe}, with no "
                   f"resting liquidity within {atr * HUNT_ATR:,.0f} beyond it.")
    return StopVerdict(side, given, proposed, "sound", anchor, protects_kind, tuple(reasons))


# ---------- the targets ----------
@dataclass(frozen=True)
class TimedTarget:
    name: str
    price: float
    basis: str                   # where the price came from
    due_ms: int | None
    reward_r: float
    due_from: str = ""           # where the time came from

    @property
    def when(self) -> str:
        return fmt_when(self.due_ms)

    @property
    def dated_by_fib(self) -> bool:
        return self.due_from.startswith("Fibonacci")


def _band_target(bands: dict, sigma: float, entry: float, long: bool, atr: float, timeframe: str) -> tuple[float, str]:
    """The sigma band ahead of the entry, or a multiple of range that says the band was behind it."""
    band = bands.get(f"sigma{int(sigma)}_{'up' if long else 'dn'}")
    try:
        if band is not None and ((float(band) > entry) if long else (float(band) < entry)):
            return float(band), f"the {int(sigma)} sigma band on the {timeframe}"
    except (TypeError, ValueError):
        pass
    return (entry + sigma * atr if long else entry - sigma * atr,
            f"{sigma:g} x the {timeframe} range (the {int(sigma)} sigma band is behind the entry)")


def _value_targets(state: dict, bands: dict, entry: float, long: bool, atr: float, timeframe: str) -> list[tuple[float, str]]:
    """The mean-reversion pair: the point of control if it is ahead of the entry (else the 1-sigma band,
    saying why), then the far edge of value if it is beyond the first target (else the 2-sigma band)."""
    vp = ((state.get("liquidity") or {}).get(timeframe) or {}).get("volume_profile") or {}
    vp = vp if vp.get("available", True) else {}

    def ahead(level, beyond):
        try:
            v = float(level)
        except (TypeError, ValueError):
            return None
        return v if ((v > beyond) if long else (v < beyond)) else None

    poc = ahead(vp.get("point_of_control"), entry)
    if poc is not None:
        first = (poc, f"the point of control on the {timeframe} (value mid)")
    else:
        price, basis = _band_target(bands, TARGET_SIGMAS[0], entry, long, atr, timeframe)
        first = (price, basis + ("; the value mid is behind the entry" if vp else ""))
    edge = ahead(vp.get("value_area_high" if long else "value_area_low"), first[0])
    second = ((edge, f"the {'top' if long else 'bottom'} of value on the {timeframe}") if edge is not None
              else _band_target(bands, TARGET_SIGMAS[1], entry, long, atr, timeframe))
    return [first, second]


def timed_targets(state: dict, side: str, entry: float, stop: float, timeframe: str, atr: float,
                  fib=None, now_ms: int | None = None, layout: str = TREND) -> list[TimedTarget]:
    """The targets: the time from the Fibonacci time zones, the price from the layout.

    TREND: three targets off the volatility bands. A band that sits behind the entry is no target at all,
    so it falls back to a multiple of range; the fallback says so in its basis rather than pretending the
    band produced it. MEAN_REVERSION: two targets off value (see _value_targets), no third."""
    long = side == LONG
    bands = ((state.get("volatility") or {}).get(timeframe) or {}).get("bands") or {}
    risk = abs(entry - stop) or atr
    # only windows still ahead of us: a target dated in the past is worse than an undated one
    zones = [z for z in (list(getattr(fib, "upcoming", []) or []) if fib is not None else [])
             if now_ms is None or z.timestamp_ms > now_ms]
    if layout == MEAN_REVERSION:
        prices = _value_targets(state, bands, entry, long, atr, timeframe)
    else:
        prices = [_band_target(bands, sigma, entry, long, atr, timeframe) for sigma in TARGET_SIGMAS]

    out: list[TimedTarget] = []
    for i, (price, basis) in enumerate(prices):
        if i < len(zones):
            due, due_from = zones[i].timestamp_ms, "Fibonacci time window"
        elif now_ms is not None:
            # the candle a trader would be watching anyway, so the target is still monitorable
            due, due_from = nth_close(now_ms, timeframe, i + 1), f"the {_ordinal(i + 1)} {timeframe} close"
        else:
            due, due_from = None, ""
        out.append(TimedTarget(f"TP{i + 1}", round(price, 2), basis, due,
                               round(abs(price - entry) / risk, 2) if risk else 0.0, due_from))
    return out


# ---------- the pullback band ----------
@dataclass(frozen=True)
class Pullback:
    ordinary: float          # the median adverse excursion, in price
    edge: float              # the 80th percentile: still normal
    breaking: float          # the 95th: past this the thesis is in question
    horizon_bars: int
    timeframe: str
    available: bool = True
    note: str = ""

    def levels(self, side: str, entry: float) -> dict[str, float]:
        sign = -1.0 if side == LONG else 1.0
        return {"ordinary": round(entry + sign * self.ordinary, 2),
                "edge": round(entry + sign * self.edge, 2),
                "breaking": round(entry + sign * self.breaking, 2)}


def pullback_band(df: pd.DataFrame, side: str, horizon_bars: int = 12, lookback: int = 300,
                  timeframe: str = "") -> Pullback:
    """How far this market normally goes against a position before continuing.

    Measured from the candles: for every bar in the lookback, the deepest adverse excursion over the next
    `horizon_bars`. The percentiles of that distribution are what "a normal pullback" means here, rather
    than a number chosen because it sounds reasonable."""
    if df is None or len(df) < horizon_bars + 20:
        return Pullback(0.0, 0.0, 0.0, horizon_bars, timeframe, False,
                        f"fewer than {horizon_bars + 20} {timeframe} candles")
    d = df.tail(lookback).reset_index(drop=True)
    closes = d["close"].to_numpy(dtype=float)
    lows, highs = d["low"].to_numpy(dtype=float), d["high"].to_numpy(dtype=float)
    excursions = []
    for i in range(len(closes) - horizon_bars):
        window_low, window_high = lows[i + 1:i + 1 + horizon_bars], highs[i + 1:i + 1 + horizon_bars]
        adverse = closes[i] - float(window_low.min()) if side == LONG else float(window_high.max()) - closes[i]
        excursions.append(max(0.0, adverse))
    if not excursions:
        return Pullback(0.0, 0.0, 0.0, horizon_bars, timeframe, False, "no complete windows")
    p50, p80, p95 = (float(np.percentile(excursions, p)) for p in PULLBACK_PCTILES)
    return Pullback(round(p50, 2), round(p80, 2), round(p95, 2), horizon_bars, timeframe)


# ---------- the schedule ----------
def _ordinal(n: int) -> str:
    return {1: "next", 2: "second", 3: "third", 4: "fourth", 5: "fifth"}.get(n, f"{n}th")


def _month_start(ms: int, months_ahead: int = 0) -> int:
    from datetime import datetime, timezone
    d = datetime.fromtimestamp(ms / 1000, timezone.utc)
    m = d.month - 1 + months_ahead
    return int(datetime(d.year + m // 12, m % 12 + 1, 1, tzinfo=timezone.utc).timestamp() * 1000)


def nth_close(now_ms: int, timeframe: str, n: int) -> int:
    """The n-th close of that candle from now, n=1 being the next one."""
    if timeframe == "1M":
        return _month_start(now_ms, max(1, n))
    step = {"1w": WEEK_MS, "2w": 2 * WEEK_MS}.get(timeframe) or TF_MS.get(timeframe)
    if step is None:
        raise ValueError(f"unknown timeframe {timeframe!r}")
    return next_close(now_ms, timeframe) + (max(1, n) - 1) * step


def next_close(now_ms: int, timeframe: str) -> int:
    """The next close of that candle, UTC-aligned the same way the war rooms anchor their windows."""
    if timeframe == "1w":
        return now_ms - (now_ms - MONDAY_OFFSET_MS) % WEEK_MS + WEEK_MS
    if timeframe == "2w":
        # the same pairing core.data.spot uses to build the candles, so a checkpoint lands on a close
        # the chart actually draws
        from core.data.spot import EPOCH_MONDAY_MS
        return now_ms - (now_ms - EPOCH_MONDAY_MS) % (2 * WEEK_MS) + 2 * WEEK_MS
    if timeframe == "1M":
        return _month_start(now_ms, 1)
    step = TF_MS.get(timeframe)
    if step is None:
        raise ValueError(f"unknown timeframe {timeframe!r}")
    return now_ms - now_ms % step + step


@dataclass(frozen=True)
class Checkpoint:
    timeframe: str
    at_ms: int
    reason: str

    @property
    def when(self) -> str:
        return fmt_when(self.at_ms)


def monitoring_schedule(now_ms: int, timeframes, targets: list[TimedTarget] | None = None,
                        limit: int = 5) -> list[Checkpoint]:
    """The exact candle closes to look at, soonest first, plus any target's own due time."""
    out = [Checkpoint(tf, next_close(now_ms, tf), f"the {tf} close") for tf in timeframes if tf in TF_MS]
    seen = {c.at_ms for c in out}
    for t in targets or []:
        # only the windows that add a time the candle closes do not already cover, and named after what
        # actually dated them rather than after the Fibonacci zones in every case
        if t.due_ms and t.due_ms > now_ms and t.due_ms not in seen:
            seen.add(t.due_ms)
            out.append(Checkpoint("", t.due_ms, f"{t.name} is due ({t.due_from})" if t.due_from
                                  else f"{t.name} is due"))
    return sorted(out, key=lambda c: c.at_ms)[:limit]


# ---------- live position arithmetic ----------
@dataclass(frozen=True)
class Progress:
    price: float
    pnl_pct: float
    pnl_r: float
    to_stop_pct: float
    hit: tuple[str, ...] = ()        # targets price has already reached
    stopped: bool = False
    distances: dict[str, float] = field(default_factory=dict)


def progress(side: str, entry: float, stop: float, targets: list[TimedTarget], price: float) -> Progress:
    """Where the position stands now. Refresh updates this and nothing else."""
    long = side == LONG
    risk = abs(entry - stop) or 1e-9
    move = (price - entry) if long else (entry - price)
    hit = tuple(t.name for t in targets if ((price >= t.price) if long else (price <= t.price)))
    stopped = (price <= stop) if long else (price >= stop)
    return Progress(price=price,
                    pnl_pct=round(move / entry * 100, 3) if entry else 0.0,
                    pnl_r=round(move / risk, 2),
                    to_stop_pct=round(abs(price - stop) / price * 100, 3) if price else 0.0,
                    hit=hit, stopped=stopped,
                    distances={t.name: round(abs(t.price - price) / price * 100, 3) for t in targets})
