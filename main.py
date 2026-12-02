#!/usr/bin/env python3
"""BTC race 24h, v3: one-ride level breakout + late coverage buy.

Strategy (walk-forward on 121 Coinbase 24h windows, Nov 1-Dec 2 2026):
  EMA(45) vs EMA(135), both seeded at the first close. Entry when EMA45
  is at least 20 bps above EMA135 AND the close breaks the trailing
  60-bar high (max close of the 60 bars before this bar). Warmup 140
  bars, at most 2 rides, 60-bar cooldown after a sell decision. Exit on
  a 240 bps trailing stop from the ride high (closes) or a 2% drawdown
  guard on equity (peak tracked from the account snapshot). If no ride
  has happened by bar 1200, buy once unconditionally (full cash) with a
  200 bps trail, so the window is never left flat. Long only, full size,
  one position. Walk-forward: P(PnL > $21) 0.157, P(PnL > $0) 0.339,
  fires 1.00, mean -$2.00, worst -$30.36, worst DD 3.0% (v2: 0.107 /
  0.248 / 0.73; v1: 0.074 / 0.240). Deterministic, standard library
  only, no model calls, no randomness.
Protocol: agent-fun/bars-replay/v1 NDJSON. Orders decided on a batch
fill at the next bar open; max_slippage_bps 500 on every order (the
harness rejects a fill whose price moved more than that from the
decision close). The harness flattens any open position at the last
close, so no final sell is sent.
"""

import json
import sys

PRICE_SCALE = 5
QUOTE_SCALE = 6
START_CASH_U = 1000000000  # $1,000 in micro-USDC

FAST = 45
SLOW = 135
GAP_BPS = 20
CONFIRM = 60
TRAIL_BPS = 240
COVER_TRAIL_BPS = 200
DD_GUARD = 0.02
MAX_RIDES = 2
COOLDOWN = 60
WARMUP = 140
COVERAGE_BAR = 1200
MAX_SLIP_BPS = 500


def main():
    symbol = "CBBTC"
    closes = []          # closes seen so far, floats
    ema_fast = None      # seeded at first close
    ema_slow = None
    alpha_fast = 2.0 / (FAST + 1)
    alpha_slow = 2.0 / (SLOW + 1)
    rides = 0
    cooldown_until = -1
    ride_trail = TRAIL_BPS
    ride_high = 0.0
    peak = 1000.0        # peak equity in dollars
    bar = -1             # index of the bar being decided on

    out = sys.stdout
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except Exception:
            continue
        typ = msg.get("type")
        if typ == "hello":
            syms = msg.get("symbols") or []
            if syms:
                symbol = syms[0].get("symbol", symbol)
            continue
        if typ == "done":
            break
        if typ != "batch":
            continue
        seq = msg.get("seq", 0)
        bars = msg.get("bars") or []
        b = None
        for cand in bars:
            if cand.get("symbol", symbol) == symbol:
                b = cand
                break
        if b is None:
            out.write(json.dumps({"type": "reply", "seq": seq,
                                  "orders": []}) + "\n")
            out.flush()
            continue
        bar += 1
        c = int(b["c"]) / 10 ** PRICE_SCALE
        closes.append(c)
        if ema_fast is None:
            ema_fast = c
            ema_slow = c
        else:
            ema_fast = alpha_fast * c + (1.0 - alpha_fast) * ema_fast
            ema_slow = alpha_slow * c + (1.0 - alpha_slow) * ema_slow
        # account snapshot (after this bar's fills)
        acct = msg.get("account") or {}
        cash_u = int(acct.get("cash_quote_units", "0"))
        positions = acct.get("positions") or []
        qty_u = 0
        for p in positions:
            if p.get("symbol", symbol) == symbol:
                qty_u = int(p.get("qty", "0"))
                break
        in_pos = qty_u > 0
        equity = cash_u / 10 ** QUOTE_SCALE + (qty_u / 10 ** 8) * c
        if equity > peak:
            peak = equity
        dd = (peak - equity) / 1000.0
        # a buy fill on this bar (re)starts the ride high at this close
        for f in msg.get("fills") or []:
            if f.get("side") == "buy" and f.get("status") == "filled":
                ride_high = c
        orders = []
        if in_pos:
            if c > ride_high:
                ride_high = c
            do_sell = False
            if c < ride_high * (1.0 - ride_trail / 10000.0):
                do_sell = True
            if dd >= DD_GUARD:
                do_sell = True
            if do_sell:
                orders.append({"side": "sell",
                               "client_id": "v3-sell-%d" % bar,
                               "symbol": symbol, "qty": str(qty_u),
                               "max_slippage_bps": MAX_SLIP_BPS})
                cooldown_until = bar + COOLDOWN
        else:
            if rides < MAX_RIDES and bar >= WARMUP and bar >= cooldown_until:
                fire = False
                trail = TRAIL_BPS
                if ema_fast >= ema_slow * (1.0 + GAP_BPS / 10000.0):
                    lo = bar - CONFIRM
                    if lo < 0:
                        lo = 0
                    if bar > lo and c > max(closes[lo:bar]):
                        fire = True
                if fire:
                    pass
                elif bar >= COVERAGE_BAR and rides < 1:
                    fire = True
                    trail = COVER_TRAIL_BPS
                if fire and cash_u > 0:
                    orders.append({"side": "buy",
                                   "client_id": "v3-buy-%d" % bar,
                                   "symbol": symbol,
                                   "notional_quote_units": str(cash_u),
                                   "max_slippage_bps": MAX_SLIP_BPS})
                    ride_trail = trail
                    rides += 1
        out.write(json.dumps({"type": "reply", "seq": seq,
                              "orders": orders}) + "\n")
        out.flush()


if __name__ == "__main__":
    main()
