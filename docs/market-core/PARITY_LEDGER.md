# MARKET CORE PRO+ Parity Ledger

Last reviewed: 2026-12-08  
Implementation branch: `feature/market-core-pro-spec`  
Reference: BigBeluga MARKET CORE PRO+ public documentation.

This ledger separates documented product behavior from implementation choices and unavailable proprietary details. A visual resemblance is not evidence of calculation parity.

## Status key

- **D** — Publicly documented behavior.
- **I** — Implementation inferred from documentation; not proven vendor-identical.
- **U** — Public documentation does not disclose enough to reproduce the vendor's exact method.
- **Implemented** — Present in the current Pine implementation, subject to TradingView compilation and reference-chart validation.
- **Partial** — Some behavior exists, but important documented behavior is missing or approximated.
- **Blocked** — Requires unavailable source data, proprietary formula, or TradingView reference validation.

## Feature ledger

| Feature | Publicly described behavior | Current CATCH implementation | Confidence | Status / gap |
|---|---|---|---|---|
| FVG | Three-candle imbalance gaps; volume associated with the gap; bullish/bearish zones | Conventional three-candle wick-gap boundaries; three-bar formation-volume ratio proxy used for qualification | D / I | Partial: gap-volume aggregation and exact qualification are unresolved |
| Order-block calculation modes | Volume, Price Action, Beluga Peak | One volume-qualified FVG-derived zone path | D / U | Blocked: modes are not all implemented; Beluga Peak is proprietary/undisclosed |
| Order-block activity | Buy/sell activity bars, total volume, delta, age, rating | Candle-direction volume proxy exists; no faithful per-zone activity bar, volume share or rating | D / I | Partial |
| Order-block lifecycle | Age, retests, close-through conversion to breaker | Age and outside-to-inside retest count; close-through breaker conversion | D / I | Partial: exact mitigation modes and lifecycle are unresolved |
| Breaker overlap | Remove breaker when it overlaps an active order block | Breaker is removed when overlapping a non-breaker OB | D | Implemented, pending chart validation |
| Consolidation modes | Volatility Contraction, Directional Efficiency, Structural Density | Configurable approximations of all three | D / I | Partial: exact formula, buffer and range qualification are undisclosed |
| Consolidation delta | Buy/sell split within the range; breakout direction and delta variants | Candle-direction volume proxy over the preceding range | D / I | Partial: not aggressor-side delta |
| Breakout targets | Three range-height targets, default 0.5x / 1.0x / 1.5x; stop at opposite range side | Three configurable targets and opposite-side stop; hit events | D | Partial: exact target anchor and ambiguous intrabar ordering need reference validation |
| Liquidity void detection | Volatility-normalized imbalance zones; up to 40 active | Three-candle gap with ATR threshold; three-bar formation-volume ratio proxy for aggressive highlight; configurable cap up to 50 | D / I | Partial: exact void candidate pattern and volatility estimator unresolved |
| Void metrics | Size %, fill %, age, 50% midpoint | Size %, monotonic partial fill, age and optional midpoint | D / I | Partial: directional fill convention inferred |
| Aggressive voids | Highlight at 1.5x average volume | Three-bar formation-volume ratio proxy >= configurable 1.5 default | D / I | Partial: exact volume baseline and aggregation unresolved |
| CVD | Aggressive buy minus aggressive sell volume; smoothed pivot divergence | Candle-direction volume estimate, EMA smoothing, pivot divergence and spacing | D / I | Partial: not true aggressor-side CVD |
| Unified alerts | Module-specific selectors through one Any alert() call; OB, breaker, breakout, TP/SL, void, CVD events | Individual alertcondition events plus independent dynamic JSON webhook events for OB create/touch, breaker, breakout, each TP/SL, void create/retest/fill threshold and estimated CVD | D / I | Partial: configurable per-module alert dropdowns, placeholders and original message templates not yet matched |
| Custom step alerts | Up to five steps; same-step AND conditions on same candle; sequential steps on later candles | Five sequential steps, two same-bar event selectors per step, external-source conditions can be assigned to steps, unconfigured intermediate steps are skipped | D / I | Partial: maximum two native event selectors per step; TradingView execution and edge cases need validation |
| External sources | Three external series with comparison operators and step assignment | Three Pine input.source series with equality, greater/less, cross and boolean predicates; each assigned to a step | D / I | Partial: no explicit missing/stale source policy or cross-symbol/timeframe normalization |
| Session/time filter | Timezone-aware session filter for sequence evaluation | Pine session input plus IANA timezone string gates sequence evaluation | D / I | Partial: DST/session edge cases and chart-timeframe behavior need TradingView fixtures |
| Reference visuals | Zone colors, activity bars, labels, target ticks and sequence tracker | Basic zones, labels, target lines and dashboard | D / I | Partial: full layout/style parity not validated |

## Python engine implementation status

The standalone Python package lives in the repository root under market_core/ and is included in the setuptools package build. It does not import the rLLM training stack.

- Implemented: normalized timezone-aware candles, deterministic chronological replay, three-candle FVG zones, volume-qualified FVG-derived OBs, breaker conversion/overlap cleanup, three configurable consolidation approximations, breakout targets/stops, liquidity-void mitigation, CVD quality labelling and pivot divergence, five-step same-candle AND sequencing, external callable predicates, session/timezone gating, JSONL export, and HMAC webhook serialization.
- Runtime: CPU-only Python standard library. No NumPy, PyTorch, Ray or TradingView runtime required by the standalone package.
- Validation: GitHub Actions run 48006863904 completed successfully; 14 Python tests passed.
- Not implemented yet: live exchange/TradingView feed, persistent event store, webhook retry worker, FastAPI dashboard, full backtest/evaluation suite, original proprietary calculation modes and reference-fixture parity.

The Python implementation moves compute out of Pine, but it does not run inside TradingView. TradingView can be used as a chart/reference source while the Python service runs independently.

## Source references

1. Product overview: https://docs.bigbeluga.org/toolkits-pro-plus/market-core-pro
2. Fair Value Order Blocks: https://docs.bigbeluga.org/toolkits-pro-plus/market-core-pro/fair-value-order-blocks
3. Consolidation Breakouts: https://docs.bigbeluga.org/toolkits-pro-plus/market-core-pro/consolidation-breakouts
4. Liquidity Voids: https://docs.bigbeluga.org/toolkits-pro-plus/market-core-pro/liquidity-voids
5. CVD Divergence: https://docs.bigbeluga.org/toolkits-pro-plus/market-core-pro/cvd-divergence
6. Any alert() Function Call: https://docs.bigbeluga.org/toolkits-pro-plus/market-core-pro/any-alert-function-call
7. Custom Step Alerts: https://docs.bigbeluga.org/toolkits-pro-plus/market-core-pro/custom-step-alerts

## Data honesty constraints

- OHLCV candle direction is not exchange aggressor-side trade classification.
- A candle-direction volume proxy must never be described as true bid/ask delta or true CVD.
- The public documentation describes Beluga Peak as a proprietary method but does not publish its formula. Do not invent an equivalent formula or claim parity.
- The exact FVG-to-order-block mapping, volume allocation, ratings, consolidation formulas, and some mitigation semantics remain unresolved.
- Pine Script source inspection and static checks do not establish that TradingView compiles the script.

## Release gates

- [x] Standalone Python package installs without the RL training stack; GitHub Actions: 14 tests passed.\n- [ ] TradingView Pine v6 compiler accepts the script with zero errors and warnings reviewed.
- [ ] Run same symbol, venue, timeframe, date range and settings against the original indicator.
- [ ] Capture reference fixtures for every engine and alert mode.
- [ ] Compare zone boundaries, event bars, fill percentages, targets and labels.
- [x] Implement same-step AND selectors, three external sources, and timezone/session filter in Pine; [ ] validate them in TradingView against reference fixtures.
- [ ] Replace estimated CVD only when a documented aggressor-side data source is available.
- [ ] Mark unresolved proprietary behavior explicitly; do not claim 100% vendor identity without evidence.
