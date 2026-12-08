from dataclasses import asdict, dataclass
from zoneinfo import ZoneInfo
import hashlib, json

@dataclass(slots=True)
class MarketCoreConfig:
    volume_length: int = 20
    order_block_volume_ratio: float = 1.20
    max_order_blocks: int = 20
    enable_order_blocks: bool = True
    enable_breakers: bool = True
    remove_overlapping_breakers: bool = True
    atr_length: int = 14
    consolidation_length: int = 20
    consolidation_mode: str = "volatility_contraction"
    consolidation_atr_max: float = 2.5
    directional_efficiency_max: float = 0.30
    structural_density_min: int = 5
    target_multipliers: tuple[float, float, float] = (0.5, 1.0, 1.5)
    enable_liquidity_voids: bool = True
    void_atr_multiple: float = 1.0
    aggressive_volume_ratio: float = 1.5
    max_liquidity_voids: int = 40
    void_fill_alert_pct: float = 20.0
    cvd_source: str = "auto"
    cvd_smoothing: int = 5
    pivot_left: int = 3
    pivot_right: int = 3
    min_pivot_spacing: int = 5
    divergence_atr_filter: float = 0.0
    sequence_max_bars: int = 50
    sequence_session: str | None = None
    sequence_timezone: str = "UTC"

    def __post_init__(self):
        for name in ("volume_length","max_order_blocks","atr_length","consolidation_length","max_liquidity_voids","cvd_smoothing","pivot_left","pivot_right","min_pivot_spacing","sequence_max_bars"):
            if getattr(self, name) < 1: raise ValueError(f"{name} must be >= 1")
        if self.consolidation_mode not in {"volatility_contraction","directional_efficiency","structural_density"}: raise ValueError("invalid consolidation_mode")
        if len(self.target_multipliers) != 3 or any(x <= 0 for x in self.target_multipliers): raise ValueError("three positive target multipliers required")
        if self.cvd_source not in {"auto","aggressor_only","candle_estimate"}: raise ValueError("invalid cvd_source")
        if not 0 < self.void_fill_alert_pct <= 100: raise ValueError("void_fill_alert_pct must be in (0,100]")
        if self.order_block_volume_ratio <= 0 or self.void_atr_multiple <= 0 or self.aggressive_volume_ratio <= 0:
            raise ValueError("volume and ATR thresholds must be positive")
        if self.atr_length < 1 or self.consolidation_atr_max <= 0 or self.directional_efficiency_max < 0:
            raise ValueError("invalid consolidation/ATR thresholds")
        ZoneInfo(self.sequence_timezone)
        if self.sequence_session:
            parts=self.sequence_session.split("-")
            if len(parts)!=2: raise ValueError("sequence_session must use HH:MM-HH:MM")
            from datetime import time
            time.fromisoformat(parts[0]);time.fromisoformat(parts[1])

    @property
    def config_hash(self):
        raw=json.dumps(asdict(self),sort_keys=True,separators=(",",":"))
        return hashlib.sha256(raw.encode()).hexdigest()
