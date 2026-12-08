# CATCH Market Core PRO+ — Engineering Specification

**Status:** Specification baseline / implementation not started  
**Target repository:** `sachin7x/CATCH`  
**Target branch:** `feature/market-core-pro-spec`  
**Base commit:** `3cd8fa758d96f7e98921545b4aee7d25d6c1bcf2`  
**Product intent:** Independently implement the publicly documented feature set of BigBeluga MARKET CORE PRO+ as a deterministic market-analysis package, then integrate it with CATCH's agent/environment and independent-evaluation architecture.

> **Parity statement:** This document defines documented-feature coverage, not a claim of source-code, formula, or output equivalence. The original proprietary Pine Script and a complete set of reference outputs are not available in this repository. Every behavior below is classified as documented, derived engineering behavior, or unresolved. Do not silently turn an unresolved item into a claimed vendor formula.

---

## 1. Goals and non-goals

### Goals

1. Implement independently testable engines for:
   - Fair Value Gaps (FVG), volume-qualified order blocks, breaker blocks, and zone lifecycle.
   - Consolidation detection and breakout targets/stops.
   - Liquidity void detection and mitigation tracking.
   - Cumulative Volume Delta (CVD), smoothing, and divergence.
   - Unified alerts and configurable multi-step alert sequences.
2. Preserve deterministic, event-sourced calculations and historical replay.
3. Make data limitations explicit, especially the distinction between exchange-provided aggressor-side trade data and candle-derived volume estimates.
4. Keep the indicator package usable without the CATCH RL training stack.
5. Integrate through an adapter/environment boundary, not by coupling indicator code to reward code.
6. Provide fixture-based tests and a parity evidence ledger before describing the implementation as equivalent.

### Non-goals

- Copying BigBeluga Pine Script, protected assets, branding, or proprietary implementation.
- Claiming exact vendor parity without vendor source or sufficiently comprehensive reference outputs.
- Executing live trades, managing exchange credentials, or placing orders in the initial phases.
- Treating any indicator event as a guaranteed trade recommendation.
- Training an RL agent before deterministic calculations and independent evaluation are trustworthy.

---

## 2. Evidence and confidence classification

Every requirement, config field, formula, and test must carry one of these labels:

- **D — Documented:** Explicitly described in the public MARKET CORE PRO+ documentation.
- **I — Inferred:** Necessary implementation detail inferred from documented behavior; must be configurable and tested.
- **U — Unresolved:** Public description does not specify enough to reproduce exact behavior. Must not be presented as vendor-identical.

The implementation must maintain `docs/market-core/PARITY_LEDGER.md` with columns: feature, vendor-described behavior, implementation behavior, evidence/reference, confidence (D/I/U), fixture IDs, mismatch, and status.

### Public documentation references

- Product overview: https://docs.bigbeluga.org/toolkits-pro-plus/market-core-pro
- Fair Value Order Blocks: https://docs.bigbeluga.org/toolkits-pro-plus/market-core-pro
- Consolidation Breakouts: https://docs.bigbeluga.org/toolkits-pro-plus/market-core-pro
- Liquidity Voids: https://docs.bigbeluga.org/toolkits-pro-plus/market-core-pro
- CVD Divergence: https://docs.bigbeluga.org/toolkits-pro-plus/market-core-pro
- Alerts / Custom Step Alerts: https://docs.bigbeluga.org/toolkits-pro-plus/market-core-pro

The product documentation URL is the source of truth for public claims. If a dedicated section URL becomes available, add it to the ledger rather than inventing anchors.

---

## 3. Architecture and package boundaries

Proposed package:

```text
market_core/
  __init__.py
  config.py
  domain/
    candles.py
    trades.py
    events.py
    zones.py
    signals.py
    provenance.py
  data/
    providers.py
    normalizer.py
    validation.py
    replay.py
  engines/
    fvg.py
    volume_profile.py
    order_blocks.py
    breakers.py
    consolidation.py
    liquidity_voids.py
    cvd.py
    divergence.py
  alerts/
    event_router.py
    sequence_engine.py
    predicates.py
    session_filter.py
    webhook.py
  evaluation/
    replay.py
    backtest.py
    costs.py
    leakage.py
    metrics.py
  adapters/
    tradingview_reference.py
    rllm_env.py
  tests/
    fixtures/
    unit/
    integration/
    parity/
```

The market package must not import `rllm`, trainer, model-serving, reward-monitor, or CATCH execution internals from its domain/engine layers. The optional `adapters/rllm_env.py` is the only planned bridge to rLLM abstractions.

### CATCH integration boundary

CATCH documents modular `BaseAgent` / `BaseEnv` abstractions and asynchronous agent-environment execution. Implement an optional market environment adapter only after the standalone API and deterministic replay are stable. Do not modify existing reward functions or coding-task execution paths to accommodate trading.

---

## 4. Canonical domain model

### 4.1 Candle

A normalized candle contains:

- `symbol`, `venue`, `timeframe`
- `open_time`, `close_time` as timezone-aware UTC timestamps
- `open`, `high`, `low`, `close` as finite decimals or consistently configured numeric values
- `volume` as non-negative value or null
- optional `trade_count`, `buy_volume`, `sell_volume`
- `is_final` and source/provenance metadata

Validation: high >= max(open, close), low <= min(open, close), high >= low, volume >= 0 when present, timestamps monotonic per symbol/timeframe. Never silently repair malformed market data.

### 4.2 Trade

Where available, a trade record includes exchange timestamp, price, quantity, venue, symbol, trade ID, and aggressor side as supplied by the venue. Preserve unknown/ambiguous side; do not fabricate it.

### 4.3 Event envelope

Every emitted event must include:

- stable `event_id` derived from deterministic event identity
- `event_type`, `direction`, `symbol`, `timeframe`
- `event_time`, `source_bar_time`, `confirmation_time`
- `engine_name`, `engine_version`, `config_hash`
- `source_data_ids` or reproducible bar range
- `payload`, `confidence_class`, and `data_quality`

Events are append-only in replay. Corrections to provisional candles must be represented as explicit revisions/retractions, not silent historical mutation.

### 4.4 Zone

A zone contains stable ID, kind, bullish/bearish direction, upper/lower bounds, creation bar, status, mitigation progress, retest count, age, source event IDs, and optional volume breakdown. Zone lifecycle transitions must be explicit and auditable.

---

## 5. Engine requirements

## 5.1 FVG and Fair Value Order Blocks

### Documented behavior (D)

- Detect three-candle Fair Value Gaps.
- Evaluate volume traded/represented inside the gap against average volume.
- Use volume-qualified imbalance/order-block logic.
- Distinguish bullish and bearish zones.
- Display buying versus selling participation.
- Track volume, age, and retest count.
- A close through an order block can invalidate it and convert it into an opposite-direction breaker.
- An optional overlap filter can remove overlapping breakers.

### Required implementation behavior

1. Implement bullish and bearish three-candle FVG candidate detection as a pure function.
2. Keep FVG detection separate from the vendor-specific order-block qualification rule.
3. Implement configurable rolling volume baselines with explicit warm-up behavior.
4. Preserve source bars and the exact volume inputs used for qualification.
5. Maintain zone states: `ACTIVE`, `TOUCHED`, `INVALIDATED`, `CONVERTED_TO_BREAKER`, `MITIGATED`, `EXPIRED`.
6. Count retests using a documented, configurable definition (for example, first transition from outside to intersecting); do not count every candle inside a zone as a new retest.
7. Define invalidation based on confirmed candle close, not intrabar wick, unless configuration/reference evidence explicitly requires otherwise.
8. Breaker creation must retain a link to the source order block.
9. Overlap resolution must be deterministic and configurable; record which zone was retained and why.

### Unresolved vendor details (U)

- Exact bullish/bearish FVG boundary convention and any wick/body variants.
- Exact mapping from FVG to order-block candle/zone.
- Whether volume is candle volume, lower-timeframe reconstructed volume, or trade-level volume.
- Exact buying/selling participation split.
- Exact averaging window, smoothing, normalization, thresholds, and warm-up.
- Exact invalidation and retest counting rules.
- Overlap precedence and deletion policy.

Do not hardcode a guessed vendor threshold. Expose parameters and record selected defaults as implementation defaults, not vendor defaults.

## 5.2 Consolidation and breakout engine

### Documented behavior (D)

Three detection modes are described:

1. Volatility Contraction.
2. Directional Efficiency.
3. Structural Density.

After a breakout, the documented display includes direction, three take-profit levels, an opposite-side stop, and buying/selling volume delta within the range. The documented default target multipliers are TP1 = 0.5x, TP2 = 1.0x, TP3 = 1.5x of range height.

### Required implementation behavior

- Each detection mode is an independent strategy with its own config and diagnostic output.
- A consolidation object records start/end bars, high/low, range height, detection mode, and validity.
- Breakout confirmation uses a final candle close by default to avoid intrabar repainting.
- Long breakout targets: breakout reference + range_height * multiplier.
- Short breakout targets: breakout reference - range_height * multiplier.
- Stop placement is the opposite range boundary, subject to exact reference convention.
- TP/SL events are generated in chronological replay. If stop and target are both touched within one OHLC candle and intrabar order is unknown, classify the outcome as ambiguous; do not assume the favorable order.
- Delta inside the range must identify whether it came from true aggressor-side trades or an approximation.

### Unresolved vendor details (U)

- Exact formula and parameters for each of the three consolidation modes.
- Range lookback, minimum duration, volatility estimator, efficiency formula, density scoring.
- Exact breakout confirmation, buffer, and retest logic.
- Whether targets anchor to range boundary, close, or another breakout price.
- Intrabar TP/SL ordering and session behavior.
- Delta classification and normalization.

## 5.3 Liquidity voids

### Documented behavior (D)

- Identify price regions associated with strong movement and relatively low trading activity.
- Normalize a minimum gap/void threshold using average volatility.
- Track zone size, percentage filled, and age.
- Display a 50% midpoint.
- Visually track mitigation/fill.
- Support up to 40 active zones.
- Mark aggressive-volume voids when volume is at least 1.5x average volume.

### Required implementation behavior

- Separate candidate detection, qualification, lifecycle, and rendering data.
- Store original boundaries and calculate midpoint as (upper + lower) / 2.
- Define fill percentage from the original zone size and a documented directional fill convention.
- Track partial fill monotonically unless the reference behavior explicitly permits reversal.
- Enforce active-zone cap through an explicit eviction policy with audit events.
- Apply 1.5x aggressive-volume threshold only to the documented comparison baseline; baseline window remains configurable until confirmed.
- Keep voids as context zones, not automatic entry recommendations.

### Unresolved vendor details (U)

- Exact void pattern definition and directionality.
- Exact volatility estimator, lookback, and multiplier.
- Whether the volume threshold applies to one candle, a zone aggregate, or another measure.
- Exact fill percentage formula, mitigation completion condition, and eviction order.

## 5.4 CVD and divergence

### Documented behavior (D)

- Cumulative Volume Delta is used to compare directional volume pressure with price.
- Bullish divergence: price lower low while CVD makes higher low.
- Bearish divergence: price higher high while CVD makes lower high.
- Smoothing and ATR-related filtering are described as configurable/documented concepts in the product material.

### Data-quality contract

Priority order:

1. Exchange-provided aggressor-side trade data.
2. Venue-provided buy/sell volume fields with documented semantics.
3. Lower-timeframe or quote/trade reconstruction, explicitly labelled estimated.
4. Candle-direction volume proxy, explicitly labelled low-confidence approximation.

Never call a candle proxy “true CVD” or “bid/ask delta”.

### Required implementation behavior

- Base delta = buy_aggressor_volume - sell_aggressor_volume when actual side data exists.
- CVD is the cumulative sum of base delta over the configured reset/session scope.
- Preserve raw delta, cumulative delta, and smoothed series separately.
- Pivot detection must expose pivot bar and confirmation bar separately.
- Divergence events are emitted only when all required right-side bars have closed.
- ATR filter and pivot parameters must be configurable.
- Handle missing/unknown aggressor side without silently treating it as zero.

### Unresolved vendor details (U)

- Exact side-classification source and fallback.
- Session/reset behavior and CVD initialization.
- Smoothing type and period.
- Pivot left/right lengths, ATR length, threshold, and matching rules.
- Divergence expiration and duplicate suppression.

## 5.5 Unified alert engine

### Documented behavior (D)

Unified alerts can combine event types from the indicator modules, including order-block creation/touch/break, breaker events, breakout, TP1/TP2/TP3, stop loss, liquidity void retest/fill, and bullish/bearish CVD divergence. Webhook payload documentation describes symbol/ticker, exchange, timeframe, price, volume, timestamp, and event name.

### Requirements

- Route typed events through a single deterministic event bus.
- Support per-event enable/disable and filters by symbol/timeframe/session/direction.
- Deduplicate by event ID and delivery destination.
- Separate event creation from delivery retries.
- Persist delivery attempts and response status; never block calculation engines on webhook latency.
- Sign outbound webhook payloads when configured; never log secrets.
- Version the payload schema.

## 5.6 Custom multi-step alert sequences

### Documented behavior (D)

- Up to five numbered steps.
- Same-step repeated conditions must occur on the same candle.
- Different numbered steps execute sequentially on later candles.
- Sequence expires/resets after a configurable maximum bar window.
- External indicator sources and session/timezone filters are supported.

### Requirements

- Model a sequence as a finite-state machine with explicit state and transition history.
- Conditions assigned to the same step are ANDed and evaluated against one candle/event-time snapshot.
- Steps advance only in configured order; define whether multiple later steps can advance on one candle as a configurable unresolved behavior, default false.
- Enforce max-bars expiry using bar indices per symbol/timeframe, not wall-clock seconds.
- Session filters use IANA timezone identifiers and explicit daylight-saving handling.
- External source adapter must declare source name, timestamp, symbol/timeframe mapping, and missing-data policy.
- Sequence reset, expiry, completion, and duplicate-event behavior must be covered by tests.

### Unresolved vendor details (U)

- Whether steps can advance multiple times on one bar.
- Exact sequence reset semantics after partial match or expiry.
- Whether external conditions use current-bar, prior-bar, or confirmed values.
- Exact comparison operators, cross/crossover semantics, and alert frequency throttling.

---

## 6. Configuration contract

All configuration must be typed, validated, serializable, and versioned. Initial config groups:

- `data`: source, venue, timezone, candle-finalization policy, missing-data policy.
- `fvg`: enabled, gap convention, minimum size, confirmation policy.
- `order_blocks`: enabled, volume baseline, threshold, zone extension, invalidation policy.
- `breakers`: enabled, close-through policy, overlap policy, active cap.
- `consolidation`: enabled, detection modes, lookbacks, thresholds, breakout confirmation.
- `targets`: multipliers [0.5, 1.0, 1.5] as documented defaults; stop convention.
- `liquidity_voids`: enabled, volatility lookback/multiplier, active cap 40, aggressive volume ratio 1.5.
- `cvd`: source quality, reset scope, smoothing, pivot and ATR parameters.
- `alerts`: event toggles, filters, webhook destinations, retry policy.
- `sequences`: max steps 5, max bars, same-bar grouping, session/timezone.
- `rendering`: colors/styles/labels kept independent from calculation.

Every default must be tagged as documented or implementation-selected. Never label an inferred value as a vendor default.

---

## 7. Non-repainting, replay, and determinism

1. Engines process finalized bars by default.
2. Any provisional/intrabar mode is explicitly opt-in and events are marked provisional.
3. Historical signals cannot use bars that were not yet available at their confirmation time.
4. Pivot signals preserve pivot time and confirmation time.
5. Replay from identical normalized inputs, config, and engine version must produce byte-equivalent canonical event payloads (excluding non-deterministic delivery metadata).
6. Late or corrected data creates explicit revisions and replay invalidation boundaries.
7. Every event can be traced to input bars/trades and configuration hash.

---

## 8. Evaluation and backtesting contract

The evaluator is independent from signal generation and strategy policy.

Required metrics:

- Net and gross return.
- Fees, spread, slippage, and funding where relevant.
- Maximum drawdown and drawdown duration.
- Sharpe/Sortino with declared sampling assumptions.
- Win rate, expectancy, profit factor.
- Exposure, turnover, holding time.
- TP/SL ambiguity count.
- Signal count and event-to-trade conversion.
- Results by symbol, venue, timeframe, regime, and out-of-sample period.

Required safeguards:

- Chronological train/validation/test splits.
- Purged/embargoed splits where overlapping labels or holding periods create leakage.
- No future data in feature calculations.
- No same-bar optimistic fills when OHLC cannot establish intrabar ordering.
- Delisted/survivorship and venue-selection caveats.
- Baselines and ablations for every engine contribution.
- Stress tests for fees, slippage, latency, missing data, and volatility shifts.

RL reward functions must not be the source of truth for P&L. An independent evaluator computes outcomes from the recorded action, market data, execution model, and cost model.

---

## 9. Test strategy and acceptance criteria

### Unit tests

- FVG bullish/bearish boundary fixtures.
- Volume baseline warm-up, zero-volume, missing-volume, and threshold-boundary tests.
- Zone touch/retest/invalidation/expiry transitions.
- Breaker conversion and overlap tie-breaking.
- Each consolidation mode's positive/negative/boundary cases.
- Target/stop arithmetic and same-bar ambiguity.
- Void boundaries, midpoint, partial fill, full fill, cap eviction.
- CVD accumulation, reset, missing-side data, smoothing.
- Pivot confirmation and divergence filtering.
- Same-step AND conditions, sequential steps, expiry, session boundaries, duplicate events.
- Webhook serialization, idempotency, retry behavior.

### Integration tests

- Multi-engine event ordering on the same candle.
- Deterministic replay over a fixed dataset.
- Config serialization and stable config hashes.
- Provider disconnect/reconnect and late candles.
- External-source missing/stale data.
- Adapter contract against the actual CATCH BaseEnv interface.

### Acceptance gates

**Gate A — Correctness:** All unit and integration tests pass; no known look-ahead leakage.

**Gate B — Determinism:** Identical data/config/version produces identical canonical events.

**Gate C — Data honesty:** Every volume-derived result identifies actual versus estimated data quality.

**Gate D — Reference parity:** Each documented behavior has a fixture or explicit unresolved status. No fabricated parity claims.

**Gate E — Backtest integrity:** Costs, ambiguous fills, leakage checks, and out-of-sample reporting are present.

**Gate F — CATCH isolation:** Standalone package imports and tests without loading the RL training stack.

---

## 10. Delivery phases

1. **Specification (this document):** establish domain, confidence labels, interfaces, and acceptance gates.
2. **Reference capture:** collect TradingView screenshots/exports for each feature and setting, with symbol/timeframe/date/config recorded.
3. **Core primitives:** candle normalization, events, provenance, replay.
4. **Structure engines:** FVG, volume qualification, order blocks, breakers.
5. **Context engines:** consolidation, liquidity voids, CVD, divergence.
6. **Alert system:** unified routing and five-step finite-state machine.
7. **Visualization/API:** chart data contracts and rendering adapter.
8. **CATCH integration:** optional rLLM environment and independent verifier.
9. **Parity and release:** run reference fixtures, document mismatches, version the implementation.

### Definition of done for the specification phase

- This specification is committed on an isolated feature branch.
- No existing CATCH reward, environment, or training code is modified.
- No production deployment, live trading, exchange connection, or credential handling occurs.
- Implementation work starts only against the acceptance contract above.
