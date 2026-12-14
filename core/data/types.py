"""Typed market snapshots. Every snapshot carries an availability flag so no
consumer can mistake a missing feed for a real value."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, ClassVar, Optional

import pandas as pd
from pydantic import BaseModel, ConfigDict, Field


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Availability(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    available: bool = True
    source: str = ""
    fetched_at: Optional[datetime] = Field(default_factory=_now)
    error: Optional[str] = None

    @classmethod
    def unavailable(cls, source: str, error: str):
        return cls(available=False, source=source, error=error)


class SpotSnapshot(Availability):
    symbol: str = "BTC/USD"
    last: Optional[float] = None
    perp_mark_price: Optional[float] = None
    frames: dict[str, pd.DataFrame] = Field(default_factory=dict)


class FuturesSnapshot(Availability):
    funding_rate: Optional[float] = None          # latest 8h rate, e.g. 0.0001 = 0.01%
    funding_7d_mean: Optional[float] = None
    open_interest: Optional[float] = None         # contracts (BTC)
    open_interest_usd: Optional[float] = None
    oi_change_24h_pct: Optional[float] = None
    long_short_ratio: Optional[float] = None      # accounts long / short
    long_account_pct: Optional[float] = None      # 0..1
    taker_buy_sell_ratio: Optional[float] = None
    mark_price: Optional[float] = None
    oi_history: list[tuple[int, float]] = Field(default_factory=list)  # (ms, contracts)


class OptionsSnapshot(Availability):
    underlying_price: Optional[float] = None
    max_pain: Optional[float] = None
    max_pain_expiry: Optional[str] = None
    put_call_oi_ratio: Optional[float] = None
    put_call_volume_ratio: Optional[float] = None
    iv_atm: Optional[float] = None                # percent
    iv_skew: Optional[float] = None               # put IV - call IV (percent points), OTM 5-15%
    total_call_oi: Optional[float] = None
    total_put_oi: Optional[float] = None
    expiries: list[dict[str, Any]] = Field(default_factory=list)
    gamma: Optional[dict[str, Any]] = None        # dealer gamma regime (core.indicators.gamma), None if not computed
    gamma_by_desk: dict[str, dict[str, Any]] = Field(default_factory=dict)   # desk -> its own-window regime


class SentimentSnapshot(Availability):
    fear_greed: Optional[int] = None
    classification: Optional[str] = None
    fear_greed_prev: Optional[int] = None


class HyperliquidSnapshot(Availability):
    funding_rate_1h: Optional[float] = None
    open_interest: Optional[float] = None
    mark_price: Optional[float] = None
    oracle_price: Optional[float] = None


class LiquidationCluster(BaseModel):
    price: float
    notional_usd: float
    wallets: int = 0
    distance_pct: Optional[float] = None


class LiquidationLevelsSnapshot(Availability):
    """Resting liquidation clusters on one venue (core.data.hyperperps): longs liquidate below the price,
    shorts above it; each list is nearest to the price first."""
    venue: str = "Hyperliquid"
    spot: Optional[float] = None
    as_of_ms: Optional[int] = None
    sample_size: Optional[int] = None
    longs: list[LiquidationCluster] = Field(default_factory=list)
    shorts: list[LiquidationCluster] = Field(default_factory=list)

    def to_state(self) -> dict:
        """Plain JSON for the desk state: what the stop's hazards and the magnet read consume."""
        if not self.available:
            return {"available": False}
        return {"available": True, "venue": self.venue, "spot": self.spot, "as_of_ms": self.as_of_ms,
                "longs": [c.model_dump() for c in self.longs], "shorts": [c.model_dump() for c in self.shorts]}


class LiquidationsSnapshot(Availability):
    window: str = "24h"
    total_usd: Optional[float] = None
    long_usd: Optional[float] = None
    short_usd: Optional[float] = None
    long_count: Optional[int] = None
    short_count: Optional[int] = None
    last_hour_usd: Optional[float] = None
    btc_usd: Optional[float] = None
    btc_long_usd: Optional[float] = None
    btc_short_usd: Optional[float] = None
    hourly: list[dict[str, Any]] = Field(default_factory=list)
    biggest: Optional[dict[str, Any]] = None
    venues: list[str] = Field(default_factory=list)


class WhalesSnapshot(Availability):
    window_minutes: Optional[float] = None
    btc_trades: Optional[int] = None
    btc_buy_usd: Optional[float] = None
    btc_sell_usd: Optional[float] = None
    btc_largest: Optional[dict[str, Any]] = None
    funding_by_exchange: dict[str, float] = Field(default_factory=dict)
    oi_by_exchange_usd: dict[str, float] = Field(default_factory=dict)
    radar: list[dict[str, Any]] = Field(default_factory=list)
    btc_radar: Optional[dict[str, Any]] = None


class StablecoinSnapshot(Availability):
    total_usd: Optional[float] = None
    prev_day_usd: Optional[float] = None
    change_24h_pct: Optional[float] = None
    top: list[dict[str, Any]] = Field(default_factory=list)


class CalendarSnapshot(Availability):
    """Economic calendar events: each {title, country, impact, time_ms, forecast, previous}."""
    events: list[dict[str, Any]] = Field(default_factory=list)

    def upcoming(self, now_ms: int, within_ms: int, min_impact: str = "High", countries: tuple[str, ...] = ("USD",)) -> list[dict[str, Any]]:
        rank = {"Low": 1, "Medium": 2, "High": 3, "Holiday": 0}
        need = rank.get(min_impact, 3)
        return [e for e in self.events
                if e.get("time_ms") is not None and now_ms - 3_600_000 <= e["time_ms"] <= now_ms + within_ms
                and rank.get(e.get("impact"), 0) >= need and (not countries or e.get("country") in countries)]


class NewsSnapshot(Availability):
    """Publisher headlines: each {title, url, source, published_ms, summary, topic, impact, assets}.

    `topic` and `impact` come from keyword matching, not from a judgment, so they are tags rather than
    verdicts. `error` can be set while `available` is True: one publisher down is a degraded feed, and
    naming it is better than silently halving the coverage."""
    headlines: list[dict[str, Any]] = Field(default_factory=list)

    def recent(self, now_ms: int, within_ms: int, min_impact: str = "low",
               asset: str | None = None) -> list[dict[str, Any]]:
        rank = {"low": 1, "medium": 2, "high": 3}
        need = rank.get(min_impact, 1)
        out = []
        for h in self.headlines:
            ts = h.get("published_ms")
            if ts is None or not (now_ms - within_ms <= ts <= now_ms + 3_600_000):
                continue
            if rank.get(h.get("impact"), 0) < need:
                continue
            if asset and asset not in (h.get("assets") or []):
                continue
            out.append(h)
        return out


class MetalsSnapshot(Availability):
    """Gold spot. `is_stale` and `computed_ms` are the feed's own freshness reporting, kept rather than
    flattened away, so a stale print is never rendered as the current price."""
    xau_usd: Optional[float] = None
    bid: Optional[float] = None
    ask: Optional[float] = None
    unit: str = "troy_ounce"
    is_stale: bool = False
    computed_ms: Optional[int] = None

    @property
    def usable(self) -> bool:
        return bool(self.available and self.xau_usd and not self.is_stale)


class PredictionSnapshot(Availability):
    """Polymarket crypto markets: each {question, probability, band, flags, volume_24h, ...}.

    `band` is the execution quality - clean, watch, fragile or unknown - which decides whether a
    probability is a forecast or just a printed number."""
    markets: list[dict[str, Any]] = Field(default_factory=list)
    attribution: str = ""
    retrieved_ms: Optional[int] = None

    def tradeable(self, asset: str | None = None, bands: tuple[str, ...] = ("clean", "watch")) -> list[dict[str, Any]]:
        """Markets whose quote is worth quoting. A fragile market is still shown on the panel, labelled,
        but it is not what anything downstream should reason from."""
        return [m for m in self.markets
                if m.get("band") in bands and (not asset or asset in (m.get("assets") or []))]


class MacroSnapshot(Availability):
    """US macro context from FRED: each series {id, label, unit, value, as_of_ms, week_ago, change,
    stale, age_days} or {available: False, note}. The 2s10s spread is computed on the latest date both
    yields share, and carries that date."""
    series: dict[str, dict[str, Any]] = Field(default_factory=dict)
    spread_2s10s: Optional[float] = None
    spread_as_of_ms: Optional[int] = None
    # roadmap item 10: the 2-year minus the effective funds rate (DGS2 - EFFR), on a date both share
    delta_2y: Optional[float] = None
    delta_2y_as_of_ms: Optional[int] = None


class DominanceSnapshot(Availability):
    """Bitcoin's share of the crypto market (CoinGecko /global), in percent. change_24h_pp / change_7d_pp
    are percentage-point changes from the dashboard's own stored samples (core.derived), None until the
    history is long enough; derived_note says what span they cover."""
    btc_pct: Optional[float] = None
    eth_pct: Optional[float] = None
    stable_pct: Optional[float] = None
    total_mcap_usd: Optional[float] = None
    mcap_change_24h_pct: Optional[float] = None
    as_of_ms: Optional[int] = None
    change_24h_pp: Optional[float] = None
    change_7d_pp: Optional[float] = None
    derived_note: Optional[str] = None


class FxSnapshot(Availability):
    """USD/JPY from the ECB reference rates (frankfurter.dev): the latest fix, its date, the fix a week and
    a month of sessions earlier with the percentage changes, and the hand-set Bank of Japan policy rate
    (None when the owner has not set BOJ_POLICY_RATE_PCT)."""
    pair: str = "USDJPY"
    rate: Optional[float] = None
    as_of_ms: Optional[int] = None
    week_ago: Optional[float] = None
    change_1w_pct: Optional[float] = None
    month_ago: Optional[float] = None
    change_1m_pct: Optional[float] = None
    stale: bool = False
    age_days: Optional[float] = None
    boj_rate_pct: Optional[float] = None
    # roadmap item 11: ICE's DXY formula on the ECB's six per-dollar rates, labelled reconstructed
    dxy: Optional[float] = None
    dxy_as_of_ms: Optional[int] = None
    dxy_week_ago: Optional[float] = None
    dxy_change_1w_pct: Optional[float] = None
    dxy_week_ago_ms: Optional[int] = None
    dxy_month_ago: Optional[float] = None
    dxy_change_1m_pct: Optional[float] = None
    dxy_age_days: Optional[float] = None
    dxy_stale: bool = False
    dxy_note: Optional[str] = None


class ExchangeFlowSnapshot(Availability):
    """Daily BTC exchange flows (Coin Metrics community): each day {time_ms, inflow, outflow, net, reserve}
    in BTC, oldest first. `preliminary` is True while the newest days are still Coin Metrics' "flash"
    figures, which they revise."""
    days: list[dict[str, Any]] = Field(default_factory=list)
    as_of_ms: Optional[int] = None
    preliminary: bool = False


class COTSnapshot(Availability):
    """CFTC Commitments of Traders for CME Bitcoin futures. Weekly: positions as of Tuesday, released
    Friday. Positions are in CONTRACTS; `contract_btc` is bitcoin per contract, parsed from the report's
    own units string, and None when it cannot be - in which case no bitcoin figure is shown."""
    market: str = ""
    as_of_ms: Optional[int] = None
    age_days: Optional[float] = None
    stale: bool = False
    contract_btc: Optional[float] = None
    open_interest: Optional[int] = None
    open_interest_change: Optional[int] = None
    spec_long: Optional[int] = None
    spec_short: Optional[int] = None
    spec_net: Optional[int] = None
    spec_net_change: Optional[int] = None
    spec_net_pct_oi: Optional[float] = None
    commercial_net: Optional[int] = None
    small_trader_net: Optional[int] = None
    traders: dict[str, Optional[int]] = Field(default_factory=dict)
    cot_index: Optional[float] = None
    weeks_in_index: int = 0


class TakerFlowSnapshot(Availability):
    """Real taker buy and sell volume per period, in BTC, from a perpetual-futures venue's own stats.
    frames: timeframe -> columns timestamp, buy, sell, delta, long_liq_usd, short_liq_usd, oi_btc, funding_rate."""
    contract: str = ""
    btc_per_contract: Optional[float] = None
    frames: dict[str, pd.DataFrame] = Field(default_factory=dict)


class MarketSnapshot(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    SOURCES: ClassVar[tuple[str, ...]] = ("spot", "futures", "options", "sentiment", "hyperliquid", "liq_levels", "liquidations", "whales", "stablecoins", "calendar", "news", "metals", "predictions", "macro", "cot", "taker_flow", "exchange_flows", "dominance", "fx")

    spot: SpotSnapshot
    futures: FuturesSnapshot
    options: OptionsSnapshot
    sentiment: SentimentSnapshot
    hyperliquid: HyperliquidSnapshot = Field(default_factory=lambda: HyperliquidSnapshot.unavailable("hyperliquid", "not fetched"))
    liq_levels: LiquidationLevelsSnapshot = Field(default_factory=lambda: LiquidationLevelsSnapshot.unavailable("hyperperps", "not fetched"))
    liquidations: LiquidationsSnapshot = Field(default_factory=lambda: LiquidationsSnapshot.unavailable("coinlobster", "not fetched"))
    whales: WhalesSnapshot = Field(default_factory=lambda: WhalesSnapshot.unavailable("coinlobster", "not fetched"))
    stablecoins: StablecoinSnapshot = Field(default_factory=lambda: StablecoinSnapshot.unavailable("defillama", "not fetched"))
    calendar: CalendarSnapshot = Field(default_factory=lambda: CalendarSnapshot.unavailable("forexfactory", "not fetched"))
    news: NewsSnapshot = Field(default_factory=lambda: NewsSnapshot.unavailable("rss", "not fetched"))
    metals: MetalsSnapshot = Field(default_factory=lambda: MetalsSnapshot.unavailable("goldprice.dev", "not fetched"))
    predictions: PredictionSnapshot = Field(default_factory=lambda: PredictionSnapshot.unavailable("polymarket", "not fetched"))
    macro: MacroSnapshot = Field(default_factory=lambda: MacroSnapshot.unavailable("fred", "not fetched"))
    cot: COTSnapshot = Field(default_factory=lambda: COTSnapshot.unavailable("cftc", "not fetched"))
    taker_flow: TakerFlowSnapshot = Field(default_factory=lambda: TakerFlowSnapshot.unavailable("gate.io", "not fetched"))
    exchange_flows: ExchangeFlowSnapshot = Field(
        default_factory=lambda: ExchangeFlowSnapshot.unavailable("coinmetrics", "not fetched"))
    dominance: DominanceSnapshot = Field(default_factory=lambda: DominanceSnapshot.unavailable("coingecko", "not fetched"))
    fx: FxSnapshot = Field(default_factory=lambda: FxSnapshot.unavailable("frankfurter", "not fetched"))
    generated_at: datetime = Field(default_factory=_now)

    def unavailable(self) -> list[str]:
        return [n for n in self.SOURCES if not getattr(self, n).available]
