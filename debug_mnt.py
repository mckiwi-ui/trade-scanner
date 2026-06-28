"""
Verbose MNT/USDT analysis — prints every step of the scoring.
"""
import sys, numpy as np
sys.path.insert(0, "/opt/data/home/trade-scanner")

from data import fetch_all_data
from indicators import ema, atr, find_pivot_highs, nearest_resistance_above
from config import PULLBACK_SHORT as CFG

data = fetch_all_data("MNT/USDT:USDT")
df4h = data["ohlcv_4h"]
oi = data["oi"]
funding = data["funding"]
ticker = data["ticker"]
oi_history = data["oi_history"]

close4h = df4h['close'].values
high4h = df4h['high'].values
low4h = df4h['low'].values
last_price = float(close4h[-1])

print(f"═══ MNT/USDT ANALYSIS ═══")
print(f"Current Price: ${last_price:.4f}")
print(f"24H High: ${ticker['high']:.4f}")
print(f"24H Low: ${ticker['low']:.4f}")
print(f"OI: ${oi/1e6:.2f}M")
print(f"Funding: {funding:.4f}%")
print(f"4H candles: {len(df4h)}")
print()

# ─── 1. TREND ───────────────────────────────────────────────────────
ema20 = ema(close4h, 20)
ema50 = ema(close4h, 50)

trend_score = 0
print("═══ 1. TREND (max 3) ═══")
print(f"  4H EMA20: ${ema20[-1]:.4f}")
print(f"  4H EMA50: ${ema50[-1]:.4f}")
if last_price < ema20[-1]:
    trend_score += 1
    print(f"  ✓ Price < EMA20 (${last_price:.4f} < ${ema20[-1]:.4f})")
else:
    print(f"  ✗ Price NOT < EMA20")
if last_price < ema50[-1]:
    trend_score += 1
    print(f"  ✓ Price < EMA50")
else:
    print(f"  ✗ Price NOT < EMA50")
if ema20[-1] < ema50[-1]:
    trend_score += 1
    print(f"  ✓ EMA20 < EMA50 (bearish alignment)")
else:
    print(f"  ✗ EMA20 NOT < EMA50")
print(f"  → Score: {trend_score}/3")
print()

# ─── 2. RETRACEMENT ─────────────────────────────────────────────────
print("═══ 2. RETRACEMENT (max 2) ═══")
lookback = min(20, len(low4h))
recent_low = float(np.min(low4h[-lookback:]))
retrace_pct = (last_price - recent_low) / recent_low * 100
print(f"  Recent 20-candle low: ${recent_low:.4f}")
print(f"  Retrace: {retrace_pct:.2f}%")
print(f"  Target range: {CFG['retrace_min_pct']*100:.1f}% – {CFG['retrace_max_pct']*100:.1f}%")

retrace_score = 0
in_range = CFG["retrace_min_pct"] <= retrace_pct/100 <= CFG["retrace_max_pct"]
if in_range:
    retrace_score = 2
    print(f"  ✓ Inside range → score 2")
elif retrace_pct/100 < CFG["retrace_min_pct"]:
    print(f"  ✗ Too small (<{CFG['retrace_min_pct']*100:.1f}%)")
else:
    print(f"  ✗ Too large (>{CFG['retrace_max_pct']*100:.1f}%)")
print(f"  → Score: {retrace_score}/2")
print()

# ─── 3. SUPPLY ZONE ─────────────────────────────────────────────────
print("═══ 3. SUPPLY ZONE (max 2) ═══")
pivots = find_pivot_highs(high4h)
print(f"  Pivot highs on 4H: {len(pivots)} found")

nearest_res = nearest_resistance_above(last_price, pivots)
supply_candidates = []
if nearest_res:
    supply_candidates.append(("4H pivot", nearest_res))
    print(f"    4H pivot: ${nearest_res:.4f}")
if ticker and ticker.get('high'):
    supply_candidates.append(("24H high", ticker['high']))
    print(f"    24H high: ${ticker['high']:.4f}")

best_supply = min(s[1] for s in supply_candidates) if supply_candidates else None
supply_score = 0

if best_supply:
    dist = (best_supply - last_price) / last_price * 100
    print(f"  Nearest supply: ${best_supply:.4f} ({dist:.2f}% above)")
    print(f"  Threshold: within {CFG['supply_zone_distance_pct']*100:.1f}%")
    
    if dist/100 <= CFG["supply_zone_distance_pct"]:
        supply_score = 2
        print(f"  ✓ In supply zone → score 2")
    elif dist/100 <= CFG["supply_zone_distance_pct"] * 2:
        supply_score = 1
        print(f"  ○ Moderate distance → score 1")
    else:
        print(f"  ✗ Too far")
else:
    print(f"  ✗ No supply found")
print(f"  → Score: {supply_score}/2")
print()

# ─── 4. OI CONFIRMATION ─────────────────────────────────────────────
print("═══ 4. OI CONFIRMATION (max 2) ═══")
oi_change = 0
if oi_history is not None and len(oi_history) > 1:
    oi_vals = oi_history['openInterestAmount'].values
    print(f"  Last 10 OI values:")
    for i in range(max(0, len(oi_vals)-10), len(oi_vals)):
        pct = (oi_vals[i]/oi_vals[i-1] - 1) * 100 if i > 0 else 0
        print(f"    [{i}] {oi_vals[i]:10.0f} {'▲' if pct>0 else '▼'} {abs(pct):.2f}%")
    
    oi_change = float((oi_vals[-1]/oi_vals[-2] - 1) * 100)
    print(f"  Latest bar change: {oi_change:+.2f}%")
    print(f"  Threshold: < {CFG['oi_decline_threshold_pct']:.1f}%")

oi_score = 0
if oi_change < CFG["oi_decline_threshold_pct"]:
    oi_score = 2
    print(f"  ✓ Declining → score 2")
elif oi_change < 0:
    oi_score = 1
    print(f"  ○ Slightly negative → score 1")
else:
    print(f"  ○ Flat/rising → score 1")
print(f"  → Score: {oi_score}/2")
print()

# ─── 5. FUNDING ──────────────────────────────────────────────────────
print("═══ 5. FUNDING (max 2) ═══")
funding_score = 0
if funding is not None:
    print(f"  Funding: {funding:+.4f}%")
    if funding > 0:
        funding_score += 1
        print(f"  ✓ Positive → shorts paid")
    else:
        print(f"  ✗ Negative → shorts pay")
    if funding > 0.005:
        funding_score += 1
        print(f"  ✓ Meaningfully positive (>{0.005:.4f}%)")
    else:
        print(f"  ○ Neutral/weak positive")
else:
    print(f"  ✗ No funding data")
print(f"  → Score: {funding_score}/2")
print()

# ─── TOTAL ───────────────────────────────────────────────────────────
total = trend_score + retrace_score + supply_score + oi_score + funding_score
max_possible = 11
print(f"═══ TOTAL: {total}/{max_possible} ═══")
print(f"  Trend:     {trend_score}/3")
print(f"  Retrace:   {retrace_score}/2")
print(f"  Supply:    {supply_score}/2")
print(f"  OI:        {oi_score}/2")
print(f"  Funding:   {funding_score}/2")
print(f"  ─────────────────")
print(f"  Total:     {total}/{max_possible}")

grade = "A" if total >= 6 else "B" if total >= 4 else "C"
maturity = "Ready" if total >= 6 else "Forming"
print(f"  Grade: {grade}")
print(f"  Maturity: {maturity}")
print()

# ─── ENTRY DETAILS ──────────────────────────────────────────────────
if supply_score > 0:
    entry_low = last_price * 0.998
    entry_high = best_supply
    stop = entry_high * 1.012
    atr14 = atr(high4h, low4h, close4h)
    if not np.isnan(atr14[-1]):
        atr_val = float(atr14[-1])
    else:
        atr_val = last_price * 0.02
    t1 = entry_low - atr_val * 1.0
    t2 = entry_low - atr_val * 2.0
    risk = stop - entry_low
    rr1 = (entry_low - t1) / risk
    rr2 = (entry_low - t2) / risk

    print(f"═══ ENTRY CONSTRUCTION ═══")
    print(f"  Entry zone: ${entry_low:.4f} – ${entry_high:.4f}")
    print(f"    (entry_low = price × 0.998 = ${last_price:.4f} × 0.998 = ${entry_low:.4f})")
    print(f"    (entry_high = supply zone = ${entry_high:.4f})")
    print(f"  Stop: ${stop:.4f}")
    print(f"    (entry_high × 1.012 = ${entry_high:.4f} × 1.012 = ${stop:.4f})")
    print(f"  Risk: ${risk:.4f} per unit")
    print(f"  4H ATR: ${atr_val:.4f}")
    print(f"  TP1: ${t1:.4f} (entry_low - ATR)")
    print(f"  TP2: ${t2:.4f} (entry_low - 2× ATR)")
    print(f"  R:R TP1: 1:{rr1:.1f}")
    print(f"  R:R TP2: 1:{rr2:.1f}")
else:
    print(f"  No setup — supply zone not found")
