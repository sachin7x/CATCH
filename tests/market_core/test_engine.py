from datetime import datetime,timedelta,timezone
import pytest
from market_core import Candle,MarketCoreConfig,MarketCoreEngine

def bar(i,o,h,l,c,v=100,buy=None,sell=None):
    return Candle(datetime(2026,1,1,tzinfo=timezone.utc)+timedelta(minutes=i),o,h,l,c,v,"BTCUSDT","TEST","15m",buy,sell)

def test_ohlc_validation():
    with pytest.raises(ValueError):bar(0,10,9,8,9)

def test_volume_qualified_fvg_order_block():
    e=MarketCoreEngine(MarketCoreConfig(volume_length=2,order_block_volume_ratio=.1,enable_liquidity_voids=False))
    r=e.replay([bar(0,10,11,9,10),bar(1,10,11,9,10),bar(2,12,14,12,13)])
    assert "bullish_ob_created" in r[-1].event_names()
    z=next(x for x in r[-1].zones if x.kind=="order_block")
    assert (z.upper,z.lower)==(12,11)

def test_breaker_conversion():
    e=MarketCoreEngine(MarketCoreConfig(volume_length=2,order_block_volume_ratio=.1,enable_liquidity_voids=False))
    r=e.replay([bar(0,10,11,9,10),bar(1,10,11,9,10),bar(2,12,14,12,13),bar(3,10,11,9,10),bar(4,10,10.5,8,8.5)])
    assert any("bearish_breaker_created" in x.event_names() for x in r)
    assert any(z.kind=="breaker" and z.direction=="bearish" for z in r[-1].zones)

def test_aggressor_cvd():
    e=MarketCoreEngine(MarketCoreConfig(cvd_smoothing=1,enable_order_blocks=False,enable_liquidity_voids=False))
    r=e.process(bar(0,10,12,9,11,100,80,20))
    assert r.metrics["cvd"]==60
    assert r.metrics["cvd_data_quality"]=="exchange_aggressor"

def test_estimated_cvd_is_labelled():
    e=MarketCoreEngine(MarketCoreConfig(cvd_smoothing=1,enable_order_blocks=False,enable_liquidity_voids=False))
    r=e.process(bar(0,10,12,9,11,100))
    assert r.metrics["cvd"]==100
    assert r.metrics["cvd_data_quality"]=="candle_direction_estimate"

def test_chronology_is_enforced():
    e=MarketCoreEngine();e.process(bar(2,10,11,9,10))
    with pytest.raises(ValueError):e.process(bar(1,10,11,9,10))

def test_config_hash_stable():
    assert MarketCoreConfig().config_hash==MarketCoreConfig().config_hash

def test_same_step_conditions_are_anded():
    e=MarketCoreEngine(MarketCoreConfig(enable_order_blocks=False,enable_liquidity_voids=False))
    seq=[{"conditions":["a","b"]}]
    assert "custom_sequence_complete" not in e.process(bar(0,10,11,9,10),seq).event_names()
