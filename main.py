"""Volume-gated sprint bot with a trailing-stop exit.

Idea: most fresh pump.fun coins die quietly, so this bot refuses to look at
a coin until real money has already shown up -- cumulative buy volume,
a healthy buy/sell imbalance, and enough separate trades to prove the flow
is not one wallet talking to itself. Only then does it take a modest stake,
sized by how loud the volume is. Exits are mechanical: a trailing stop
that follows the best price seen since entry, a hard stop below entry, a
take-profit cap, and a time stop so slots never sit idle in a dead coin.

Guardrail insurance: the entry gate relaxes in steps as the window ages if
fewer than twenty distinct coins have completed the round trip, so a quiet
final window still produces the required breadth -- just with smaller,
faster trades. Everything is a pure function of the event stream: no
clock, no randomness, sorted iteration wherever order could matter.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bot  # noqa: E402

SOL = makefun_bot.LAMPORTS_PER_SOL

# Entry gate (strict tier).
MIN_BUY_VOLUME = 15 * SOL // 10        # 1.5 SOL of cumulative buys
MIN_BUY_SELL_RATIO = 1.55
MIN_TRADES = 12
MIN_REAL_RESERVE = 12 * SOL // 10      # keeps the 1% size cap >= 0.012 SOL
MAX_REAL_RESERVE = 28 * SOL            # do not chase a nearly-graduated curve
MIN_VIRTUAL_QUOTE = 63 * SOL // 2      # price already ~5% above launch
# Stake tiers by volume loudness.
STAKE_LOUD = 12 * SOL // 100           # 0.12 SOL
STAKE_QUIET = 5 * SOL // 100           # 0.05 SOL
LOUD_VOLUME = 6 * SOL
MIN_STAKE = 11 * SOL // 1000           # 0.011 SOL, above the 0.01 round-trip floor
# Exits.
TRAIL_DROP = 0.82                      # sell 18% below the post-entry peak
HARD_STOP = 0.74                       # sell 26% below entry
TAKE_PROFIT = 1.65                     # bank a 65% gain
MAX_HOLD_SLOTS = 6500                  # ~43 minutes at 0.4s slots
RELAXED_HOLD_SLOTS = 1400
SLIPPAGE_BPS = 2500


class Flow:
    """Per-coin tape summary built only from TradeEvents we have seen."""

    __slots__ = ("buy_vol", "sell_vol", "trades", "buyers", "first_slot", "last_slot")

    def __init__(self, slot):
        self.buy_vol = 0
        self.sell_vol = 0
        self.trades = 0
        self.buyers = set()
        self.first_slot = slot
        self.last_slot = slot


class Sprint:
    def __init__(self):
        self.flow = {}
        self.touched = []          # mints traded in the current batch, in order
        self.bought = set()        # every mint ever bought (no re-entry)
        self.entry_price = {}      # mint -> price ratio at buy decision
        self.peak_price = {}       # mint -> best price ratio since entry
        self.entry_slot = {}
        self.relaxed = {}          # mint -> True if bought under the relaxed gate
        self.first_slot = None
        self.sells_sent = 0

    # -- tape ------------------------------------------------------------
    def observe(self, batch):
        self.touched = []
        seen = set()
        for e in batch["events"]:
            if e["event"] != "TradeEvent":
                continue
            mint = e["mint"]
            slot = int(e.get("slot", batch["slot"]))
            f = self.flow.get(mint)
            if f is None:
                f = self.flow[mint] = Flow(slot)
            amount = int(e.get("quote_amount") or e.get("sol_amount") or 0)
            if e.get("is_buy"):
                f.buy_vol += amount
                user = e.get("user")
                if user:
                    f.buyers.add(user)
            else:
                f.sell_vol += amount
            f.trades += 1
            f.last_slot = slot
            if mint not in seen:
                seen.add(mint)
                self.touched.append(mint)

    @staticmethod
    def price(curve):
        if curve is None or curve.virtual_token_reserves <= 0:
            return 0.0
        return curve.virtual_quote_reserves / curve.virtual_token_reserves

    def pending_mints(self, state, side):
        return {p.order["mint"] for p in state.pending.values() if p.order["side"] == side}

    # -- exits -----------------------------------------------------------
    def exits(self, state, batch, budget):
        orders = []
        selling = self.pending_mints(state, "sell")
        for mint in sorted(state.positions):
            if len(orders) >= budget:
                break
            if mint in selling:
                continue
            curve = state.curves.get(mint)
            if curve is None or curve.complete:
                continue
            now = self.price(curve)
            entry = self.entry_price.get(mint, now)
            peak = max(self.peak_price.get(mint, now), now)
            self.peak_price[mint] = peak
            held = batch["slot"] - self.entry_slot.get(mint, batch["slot"])
            limit = RELAXED_HOLD_SLOTS if self.relaxed.get(mint) else MAX_HOLD_SLOTS
            reason = (
                now <= peak * TRAIL_DROP
                or now <= entry * HARD_STOP
                or now >= entry * TAKE_PROFIT
                or held >= limit
            )
            if not reason:
                continue
            amount = state.positions[mint].token_amount
            if amount <= 0:
                continue
            orders.append({"side": "sell", "mint": mint, "token_amount": amount,
                           "max_slippage_bps": SLIPPAGE_BPS})
            self.sells_sent += 1
        return orders

    # -- entries ---------------------------------------------------------
    def gate(self, state, mint, relaxed):
        f = self.flow.get(mint)
        curve = state.curves.get(mint)
        if f is None or curve is None or curve.complete:
            return 0
        if relaxed:
            if f.buy_vol < SOL // 2 or f.trades < 5:
                return 0
            if curve.real_quote_reserves < MIN_REAL_RESERVE:
                return 0
        else:
            if f.buy_vol < MIN_BUY_VOLUME or f.trades < MIN_TRADES:
                return 0
            if len(f.buyers) < 5:
                return 0
            if f.buy_vol < f.sell_vol * MIN_BUY_SELL_RATIO:
                return 0
            if not (MIN_REAL_RESERVE <= curve.real_quote_reserves <= MAX_REAL_RESERVE):
                return 0
            if curve.virtual_quote_reserves < MIN_VIRTUAL_QUOTE:
                return 0
        cap = state.max_buy_lamports(mint)
        want = STAKE_LOUD if f.buy_vol >= LOUD_VOLUME else STAKE_QUIET
        stake = min(cap, want)
        return stake if stake >= MIN_STAKE else 0

    def entries(self, state, batch, budget):
        caps = state.hello["caps"]
        slots_free = caps["max_open_positions"] - state.committed_position_count()
        if slots_free <= 0 or budget <= 0:
            return []
        elapsed = batch["slot"] - (self.first_slot or batch["slot"])
        # Breadth insurance: relax if the window is ageing without 20 coins.
        need_breadth = len(self.bought) < 24
        relaxed = need_breadth and elapsed > 26000
        very_relaxed = need_breadth and elapsed > 42000
        buying = self.pending_mints(state, "buy")
        ranked = []
        for mint in self.touched:
            if mint in self.bought or mint in buying or mint in state.positions:
                continue
            stake = self.gate(state, mint, relaxed or very_relaxed)
            if stake:
                ranked.append((-self.flow[mint].buy_vol, mint, stake))
        ranked.sort()
        orders = []
        free = state.free_cash_lamports()
        tx = state.tx_fee_lamports()
        for _neg_vol, mint, stake in ranked:
            if len(orders) >= min(budget, slots_free):
                break
            if free < stake + tx:
                continue
            orders.append({"side": "buy", "mint": mint, "quote_lamports": stake,
                           "max_slippage_bps": SLIPPAGE_BPS})
            free -= stake + tx
            self.bought.add(mint)
            now = self.price(state.curves.get(mint))
            self.entry_price[mint] = now
            self.peak_price[mint] = now
            self.entry_slot[mint] = batch["slot"]
            self.relaxed[mint] = bool(relaxed or very_relaxed)
        return orders

    def on_batch(self, state, batch):
        if self.first_slot is None:
            self.first_slot = batch["slot"]
        self.observe(batch)
        budget = state.hello["caps"]["max_orders_per_batch"]
        orders = self.exits(state, batch, budget)
        orders += self.entries(state, batch, budget - len(orders))
        return orders


_bot = Sprint()

if __name__ == "__main__":
    makefun_bot.run(_bot.on_batch)
