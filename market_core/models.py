from __future__ import annotations
from dataclasses import asdict, dataclass, field
from datetime import datetime
from math import isfinite
from typing import Any, Literal

Direction = Literal["bullish", "bearish"]

@dataclass(frozen=True, slots=True)
class Candle:
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float
    symbol: str = "UNKNOWN"
    venue: str = "UNKNOWN"
    timeframe: str = "UNKNOWN"
    buy_volume: float | None = None
    sell_volume: float | None = None

    def __post_init__(self):
        if self.timestamp.tzinfo is None or self.timestamp.utcoffset() is None:
            raise ValueError("timestamp must be timezone-aware")
        if not all(isfinite(float(x)) for x in (self.open, self.high, self.low, self.close, self.volume)):
            raise ValueError("OHLCV values must be finite")
        if self.high < max(self.open, self.close, self.low) or self.low > min(self.open, self.close, self.high):
            raise ValueError("invalid OHLC bounds")
        if self.volume < 0:
            raise ValueError("volume cannot be negative")
        if (self.buy_volume is None) != (self.sell_volume is None):
            raise ValueError("buy_volume and sell_volume must be supplied together")
        if self.buy_volume is not None and (self.buy_volume < 0 or self.sell_volume < 0):
            raise ValueError("aggressor volumes cannot be negative")

    def delta(self, source: str = "auto") -> tuple[float, str]:
        if self.buy_volume is not None and source != "candle_estimate":
            return self.buy_volume - self.sell_volume, "exchange_aggressor"
        if source == "aggressor_only":
            return 0.0, "missing_aggressor_data"
        return (self.volume if self.close > self.open else -self.volume if self.close < self.open else 0.0), "candle_direction_estimate"

@dataclass(slots=True)
class Zone:
    zone_id: str
    kind: str
    direction: Direction
    upper: float
    lower: float
    created_index: int
    created_at: datetime
    volume_ratio: float | None = None
    touched: bool = False
    inside: bool = False
    retests: int = 0
    fill_pct: float = 0.0
    active: bool = True

    @property
    def midpoint(self): return (self.upper + self.lower) / 2

@dataclass(frozen=True, slots=True)
class MarketEvent:
    event_id: str
    name: str
    timestamp: datetime
    symbol: str
    venue: str
    timeframe: str
    price: float
    direction: Direction | None = None
    zone_id: str | None = None
    data_quality: str | None = None
    payload: dict[str, Any] = field(default_factory=dict)

    def to_dict(self):
        data = asdict(self)
        data["timestamp"] = self.timestamp.isoformat()
        return data

@dataclass(slots=True)
class EngineResult:
    index: int
    candle: Candle
    events: list[MarketEvent]
    zones: list[Zone]
    metrics: dict[str, Any]

    def event_names(self): return {event.name for event in self.events}
