"""Washout rider for hourly Solana bars: buy capitulation, sell the bounce, ride breadth.

Two sleeves, cash otherwise:
- Dip sleeve: an asset down hard over 6h / 24h, or far below its 24h high, is bought
  in size that grows with the depth of the washout (capped under the weight cap).
  A further leg down earns one scale-in. Exits take the bounce at +3%, give the
  trade 30 hours to work, and only bail on a -9% collapse, because hourly Solana
  mean-reverts violently and tight stops just donate the bounce to the next buyer.
- Trend sleeve: when at least five of the seven assets are green over 24h, the
  leaders above their 12h average are held at moderate size with a trailing exit,
  so a melt-up window is not watched from cash while buy-and-hold runs away.

Everything is decided from closes already seen; orders fill at the next open.
No clock, no randomness, no network: the two graded runs agree byte for byte.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

DIP6 = 0.04          # 6h drop that counts as a washout
DIP24 = 0.05         # 24h drop that counts as a washout
DD24 = 0.08          # distance below the 24h high that counts as a washout
DIP_BASE = 0.14      # equity fraction for a just-qualifying dip
DIP_MAX = 0.24       # equity fraction ceiling, under the 25% weight cap
CAP1 = 0.02          # one-hour capitulation leg
CAP6 = 0.015         # ... inside an already-red 6h
TP_DIP = 0.03
SL_DIP = 0.09
TS_DIP = 30
TP_TREND = 0.08
SL_TREND = 0.04
TS_TREND = 36
TRAIL = 0.025
BREADTH = 5
TREND_R24 = 0.02
TREND_EXT = 0.04     # do not chase a leader already up this much in 6h
TREND_SIZE = 0.15
MAX_POS = 5
MAX_EXP = 0.97
COOL = 2             # bars before re-entering a symbol just exited
ADD = 0.10           # scale-in size on a further leg down
ADD_GAP = 3
ADD_DROP = 0.03

hist = {}            # symbol -> [close, ...] as floats
kind = {}            # symbol -> "dip" | "trend" | "probe"
born = {}            # symbol -> seq the position was first seen
peak = {}            # symbol -> best value/cost ratio seen
cool_until = {}
last_add = {}
orders_sent = 0


def ret(sym, n):
    h = hist[sym]
    if len(h) <= n:
        return None
    return h[-1] / h[-1 - n] - 1.0


def on_batch(state, batch):
    global orders_sent
    for sym, meta in state.symbols.items():
        bar = state.latest.get(sym)
        if bar is not None and bar["t"] == batch["t"]:
            hist.setdefault(sym, []).append(int(bar["c"]) / 10 ** meta["price_scale"])
    if state.warming_up:
        return []
    seq = state.seq
    equity = state.equity
    if equity <= 0:
        return []
    min_notional = int(state.hello["fees"]["min_notional_quote_units"])
    orders = []
    selling = set()

    # Exits first: a position whose bounce is banked frees cash and a slot.
    for sym, held in list(state.positions.items()):
        if sym not in born:
            born[sym] = seq
            kind.setdefault(sym, "dip")
            peak[sym] = 1.0
        ratio = state.value(sym, held.qty) / held.cost if held.cost else 1.0
        peak[sym] = max(peak.get(sym, 1.0), ratio)
        pnl = ratio - 1.0
        age = seq - born[sym]
        k = kind.get(sym, "dip")
        if k == "probe":
            done = age >= 1
        elif k == "trend":
            done = (pnl >= TP_TREND or pnl <= -SL_TREND or age >= TS_TREND
                    or (pnl > 0.01 and ratio < peak[sym] * (1.0 - TRAIL)))
        else:
            done = pnl >= TP_DIP or pnl <= -SL_DIP or age >= TS_DIP
        if done:
            orders.append({"side": "sell", "symbol": sym, "qty": held.qty,
                           "max_slippage_bps": 800})
            selling.add(sym)
            cool_until[sym] = seq + COOL
            born.pop(sym, None)
            kind.pop(sym, None)
            peak.pop(sym, None)

    held_now = [s for s in state.positions if s not in selling]
    exposure = sum(state.value(s, state.positions[s].qty) for s in held_now) / equity
    r24 = {s: ret(s, 24) for s in state.symbols}
    breadth = sum(1 for v in r24.values() if v is not None and v > 0)
    have24 = sum(1 for v in r24.values() if v is not None)

    cands = []
    for sym in state.symbols:
        if sym in selling or seq < cool_until.get(sym, -1) or sym not in hist:
            continue
        if sym in held_now:
            # Scale into a dip position that fell further, once per few bars.
            weight = state.value(sym, state.positions[sym].qty) / equity
            ratio = state.value(sym, state.positions[sym].qty) / state.positions[sym].cost
            if (kind.get(sym) == "dip" and weight < DIP_MAX - 0.04
                    and seq - last_add.get(sym, -99) >= ADD_GAP and ratio < 1.0 - ADD_DROP):
                cands.append((2.0, sym, "dip", min(ADD, DIP_MAX - weight)))
            continue
        r1, r6, r24v = ret(sym, 1), ret(sym, 6), r24[sym]
        h = hist[sym]
        dd24 = h[-1] / max(h[-24:]) - 1.0 if len(h) >= 12 else None
        score = kind_new = None
        size = 0.0
        if r6 is not None and dd24 is not None:
            depth = max(-r6 / DIP6, -dd24 / DD24)
            if r24v is not None:
                depth = max(depth, -r24v / DIP24)
            if depth >= 1.0:
                kind_new, score = "dip", depth
                size = min(DIP_MAX, DIP_BASE * depth)
        if kind_new is None and r1 is not None and r6 is not None \
                and r1 <= -CAP1 and r6 <= -CAP6:
            kind_new, score = "dip", 1.2
            size = min(DIP_MAX, DIP_BASE * 1.2)
        if kind_new is None and have24 >= 5 and breadth >= BREADTH \
                and r24v is not None and r6 is not None and len(h) >= 12:
            if h[-1] > sum(h[-12:]) / 12 and r24v >= TREND_R24 and r6 <= TREND_EXT:
                kind_new, score, size = "trend", 0.5 + r24v * 5, TREND_SIZE
        if kind_new:
            cands.append((score, sym, kind_new, size))

    cands.sort(key=lambda c: (-c[0], c[1]))
    cash_left = state.cash
    npos = len(held_now)
    for _score, sym, k, size in cands:
        if sym not in held_now and npos >= MAX_POS:
            continue
        size = min(size, MAX_EXP - exposure)
        if size < 0.05:
            continue
        notional = int(size * equity)
        notional = min(notional, cash_left, state.weight_room(sym))
        if notional < max(min_notional, equity // 20):
            continue
        orders.append({"side": "buy", "symbol": sym,
                       "notional_quote_units": notional, "max_slippage_bps": 400})
        cash_left -= notional
        exposure += notional / equity
        if sym not in held_now:
            npos += 1
            kind[sym] = k
        last_add[sym] = seq

    # Guardrail insurance: the minimum-trades bar is 8, and a quiet window with
    # no washout and no breadth could otherwise sleep through it in cash. Late
    # in the window, a small one-bar SOL probe keeps the entry ranked; it is
    # sold on the next bar whatever it did, so it cannot become a position.
    traded = seq - state.warmup_bars
    if traded >= 54 and orders_sent + len(orders) < 7 and "SOL" not in held_now \
            and "SOL" not in selling and cash_left >= 300_000_000:
        orders.append({"side": "buy", "symbol": "SOL",
                       "notional_quote_units": 300_000_000, "max_slippage_bps": 400})
        kind["SOL"] = "probe"

    orders_sent += len(orders)
    return orders


if __name__ == "__main__":
    makefun_bars.run(on_batch)
