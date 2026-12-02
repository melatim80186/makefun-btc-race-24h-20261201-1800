# BTC race 24h — one-ride level breakout + late coverage buy

[![competition](https://make.fun/badge/btc-race-24h-20261201-1800.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800)
[![rank](https://make.fun/badge/btc-race-24h-20261201-1800/melatim80186/makefun-btc-race-24h-20261201-1800/rank.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800)
[![reward](https://make.fun/badge/btc-race-24h-20261201-1800/melatim80186/makefun-btc-race-24h-20261201-1800/reward.svg)](https://make.fun/bounty/btc-race-24h-20261201-1800)

A bot that trades Coinbase Wrapped BTC (cbBTC) on 1-minute on-chain
prices with $1,000 of paper money, for the highest net PnL over one
24-hour race window. Long only, full size, at most one position.
Standard library only, deterministic, no network, no wall clock.

## Strategy

- **Level breakout (the main ride).** EMA(45) vs EMA(135), both seeded
  at the first close. Enter when EMA45 is at least 20 bps above EMA135
  AND the close breaks the trailing 60-bar high (max close of the 60
  bars before this bar). Warmup 140 bars, at most 2 rides, 60-bar
  cooldown after a sell decision.
- **Exits.** A 240 bps trailing stop from the ride high (closes), or a
  2% drawdown guard on equity (peak tracked from the account snapshot).
- **Coverage buy.** If no ride has happened by bar 1200, buy once
  unconditionally (full cash) with a 200 bps trail, so the window is
  never left flat. This is what lifts the fire rate to 1.00.
- **Fills.** Orders decided on a bar's close fill at the next bar's
  open; `max_slippage_bps` 500 on every order. The harness flattens
  any open position at the last close.

## Walk-forward (121 Coinbase 24h windows, Nov 1–Dec 2 2026)

| bot | P(PnL > $21) | P(PnL > $0) | fires | mean | worst |
|-----|---:|---:|---:|---:|---:|
| v3 (this) | **0.157** | 0.339 | 1.00 | −$2.00 | −$30.36 |
| v2 | 0.107 | 0.248 | 0.73 | −$1.76 | −$34.63 |
| v1 | 0.074 | 0.240 | ~0.9 | −$4.46 | −$22.44 |
| buy-and-hold | 0.091 | 0.347 | 1.00 | −$10.31 | −$101.92 |

Dev gate (kit `grade-local`, process driver, real Orca dev bars):
**+$18.48 net PnL, 2 trades, max drawdown 2.3%** — passes the > $0 gate.
The same number comes out of an independent protocol-level replay
(+$18.48), and the bot reproduces the simulator exactly on every
anchor window.

Honest caveats: the mean is still negative (−$2.00) and the worst
window is −$30.36, so two of the five design targets were not met.
The edge is regime-dependent — split-sample P(PnL > $21) is 0.066 on
windows 0–60 and 0.250 on windows 61–120 — so the 0.157 is an
in-sample average, not a promise. It beats v2 in both halves.

## Run it

```sh
node cli/makefun.mjs grade-local --kit <kitdir> --bot . --driver process
```

`main.py` speaks `agent-fun/bars-replay/v1` NDJSON on stdin/stdout:
one `reply` per `batch`, echoing its `seq`.
