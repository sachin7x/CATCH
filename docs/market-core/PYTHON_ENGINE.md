# CATCH Market Core Python Engine

## Why Python

The Python engine moves calculations outside TradingView's Pine runtime. It is a standalone package at market_core/ and does not import the CATCH RL training stack. It processes OHLCV history, maintains zones and trade state, emits structured events, and supports deterministic replay.

Python does not execute as an indicator inside TradingView. The Python engine runs as a separate process or service. This delivery includes historical CSV replay, not a connected TradingView feed, exchange adapter, web server or live trading.

## Quick start

Install the project development dependencies, then run:

    pytest -q tests/market_core
    python -m market_core.cli BTCUSDT_15m.csv --symbol BTCUSDT --venue BINANCE --timeframe 15m

CSV columns required: timestamp,open,high,low,close,volume. Optional buy_volume and sell_volume columns supply aggressor-side volume only when the upstream provider documents those fields' semantics. Otherwise CVD is labelled candle_direction_estimate.

The CLI writes emitted events to market_core_events.jsonl.

## API

    from market_core import Candle, MarketCoreConfig, MarketCoreEngine
    engine = MarketCoreEngine(MarketCoreConfig())
    results = engine.replay(candles)
    for result in results:
        for event in result.events:
            print(event.to_dict())

Custom sequences are lists of steps. All condition names in one step must be true on the same candle. Steps advance in order on subsequent processed candles. A step can include external callables receiving the current Candle.

## Feature behavior and limitations

- FVG: conventional three-candle wick-gap boundaries.
- Order blocks: volume-qualified FVG-derived zones using a three-bar formation-volume proxy, not the undisclosed BigBeluga calculation modes or Beluga Peak formula.
- Breakers: close-through conversion and overlap cleanup.
- Consolidation: explicit approximations of volatility contraction, directional efficiency and structural density.
- Targets: default 0.5x, 1.0x and 1.5x stored range height from breakout close; stop at opposite range boundary. Stop wins when stop and target are both touched in one OHLC candle.
- Liquidity voids: three-candle gap normalized by ATR, with monotonic directional fill, age, midpoint and threshold events.
- CVD: consumes documented aggressor-side buy/sell fields when present; otherwise uses and labels a candle-direction estimate.
- Divergence: pivot confirmation waits for configured right-side bars.
- Webhook delivery, exchange ingestion and a live dashboard are not part of this first Python milestone.

Exact proprietary formulas and output parity remain unresolved. This implementation is independent, not a source-code copy or a claim of 100% vendor equivalence.
