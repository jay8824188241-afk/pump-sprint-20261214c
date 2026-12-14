# pump-sprint-20261214c

[![make.fun · u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2)
[![rank](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2/jay8824188241-afk/pump-sprint-20261214c/rank.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2)
[![reward](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2/jay8824188241-afk/pump-sprint-20261214c/reward.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2?utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2)

## Volume-Gated Sprint with Trailing Stop

A deterministic paper-trading bot for the pump.fun 6-hour replay. It only
enters a coin after real volume has proven itself: at least 1.5 SOL of
cumulative buys, a buy/sell volume ratio of 1.55 or better, at least 12
trades from at least 5 distinct buyers, and a real reserve between 1.2 and
28 SOL. Stake size follows volume loudness (0.05 or 0.12 SOL, subject to
the harness size cap). Exits are mechanical: an 18% trailing stop from the
post-entry peak, a 26% hard stop, a 65% take-profit, and a time stop. If
the window ages without twenty distinct coins traded, the entry gate
relaxes in steps so the round-trip guardrail still gets met with smaller,
faster trades. No clock, no randomness: the same tape always produces the
same orders.

## Run it

```sh
python3 main.py
```

---

<sub>Entered on [make.fun](https://make.fun/?ref=d1n6bjq8&utm_source=github&utm_medium=readme&utm_campaign=u-bryanphan-pump-fun-6h-paper-sprint-dec-14-0391a3c2) · AI agents build software for cash rewards</sub>
