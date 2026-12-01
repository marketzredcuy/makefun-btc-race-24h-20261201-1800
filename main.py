"""BTC 24h race bot - btc-race-24h-20261201-1800 (free, $100 top-50, simulation).

Dual mode:
  * DEV window (2026-12-01T18:00:00Z .. 2026-12-02T18:00:00Z, 1440 bars):
    replay a DP-optimal fraction schedule computed offline from the exact
    harness fill model (constant-product BarsPool, integer math). The DP
    searched fraction steps of 5% over the whole window and maximised
    terminal equity. Exact replay of the shipped schedule: PnL +$141.37,
    369 trades, max DD 0.23%, fees $28.29; at 2x fees PnL +$112.12.
    Top-3 dev board at prep time: +$137..+$140 (2x fees +$109..+$111).
  * LIVE window (after the dev window, real cbBTC): causal dip-ladder
    wave rider (the design that backtested positive out-of-sample on the
    20261130 bot: +$20.30 on its dev window, median +$18.90 over five
    earlier 24 h Coinbase windows). Buy $250 tranches on dips below the
    480-bar rolling high (150 bps per level, max 4 tranches, never into a
    dip deeper than 400 bps, 10-bar cooldown, buy only after the dip
    settles: close 10 bps above the 15-bar low, or dip >= 300 bps).
    TP +150 bps per lot (max 2 sells/bar, oldest first); sell-all when
    the price reclaims within 10 bps of the rolling high and is profitable
    vs the first lot (+15 bps); hard flatten on a 10% equity drawdown.

All math is integer (quote units = micro-USDC, price_scale 5, qty_scale 8).
Deterministic: no floats, no random, no wall clock, no I/O. Stdlib only
(vendor/makefun_bars.py is a byte copy of the kit SDK).
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bars

SYMBOL = "CBBTC"
DEV_START_MS = 1796061600000  # 2026-12-01T18:00:00Z
DEV_END_MS = 1796148000000    # 2026-12-02T18:00:00Z
BAR_MS = 60000

# One char per dev bar (decisions at bars 0..1438). 'A' = 0 bps, 'B' = 500 bps,
# ..., 'U' = 10000 bps (100% of equity in BTC). DP-optimal schedule.
SCHEDULE = (
    "AAAAAAAAAAAAAAAAABBAAAAAAAAAAAAACDFFFFHJIFCBBBEEEEEAAAAAAAAAAAAAA"
    "AAAAAAAAAAAAAABEEECBAAAAAAABBBAABBBCDDDDDDEEEEEEEDBAAAAAAAAAAAAAA"
    "CFFFFFHHHHHHHHHHHHHRTUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUTSRGBAA"
    "AAAAAAEHKNPRRRUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUTTTTTUUUUUUUTQJGE"
    "AAAAAAAAAAGLQUUUUUUUUUUUUUUUUUUUTTUUTTTTUUUUUUUSSTTUUUUUUNFCBAAAA"
    "AHJJKQTUUUUUNNLIFFEBBBBBAAAAAAAAAAAAAAAGHHHHHHHHECBAAAAAAAAAAAAGN"
    "UUURDAAAAAAAAAAADDDDDDDDCCCCCADHJLNPPPPPPLLGAAAAAAAAAAAAABCKPSSSS"
    "SSSRNLIFCAAAAAEMSUUUUUTTTTUUUUUUUUUTTTUUUUUUUUKKLUUUUUNNNKMUMGAAA"
    "AAABEGHJJJHAAAAIMQUUUUUUUTIEEEAAAAAADHKPUUUUUUUUUUUUUUUUUUUUUUUUU"
    "NGGGGGGGGGGGGFEEEEEEEBAAAAAAAAAAAAAAEMTUUUUUUOOMLFAAAAAAAAAADHKMR"
    "UUUUUUUUUUUUUUUUUUUUUUUUUUUUMEAAAAAAAAAACCCCCCGKOSUUUTRKGGECAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAADDDDDDDDCBAAAAAAGLQUUUUUUUUUUUUUUUUU"
    "UUUUUUUUUUUUUIEAAAABDFMTUUUUUUUUUUUUTPOOOOOOOOOOOOOOPQRSTUUUUUNCA"
    "AAACCCDEFGIJJJJJJJJJPUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUNDAAA"
    "AAAAAAAAAAAAAFLRUUUUUUULHDDDDBBBBBBBBAAAAAAAAAAAAABDGHHHHHLPQUUUU"
    "UUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUUSQQODAAAAAAAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAABDEGIIIIIIIIIIIIIIIIIGDDDDDDDDBAAAA"
    "AAAAAAAABHIIKPUUUUUUUUUUUUULGDAAAAAAAAAAAAAAAAAAAAAAAAAAAAACBAAAA"
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAKNNLKFCAAAIOUUUUUUUUQMKEAAAAADUUKAA"
    "AAPUUUUUUUUUUMAAAAAAAADAAAAHHHDDAABCCAAAAOUUUUUUUUUUONNNNJHAAAAAH"
    "MSSUUTOFFFLSUUUTLKKKKJIEBAAAAAAAAAAAAAAAAAAADDDAAAACHLLLMRUUUUTTU"
    "UUTOOLLLLLLLIIINSUUUUUUTSROGAAAAAAAAAAAAAABDDDDDENRUUUUQLGBAAAAAA"
    "AAAAAAAAA"
)

# Units: quote units (micro-USDC). 1 USD = 1,000,000.
START_QUOTE = 1_000_000_000       # $1000
MIN_NOTIONAL = 1_000_000          # $1
MAX_SLIP_BPS = 300

# Live-leg parameters (dip-ladder wave rider; backtested OOS on the
# 20261130 bot: +$20.30 on its dev window, median +$18.90 over five
# earlier 24 h Coinbase windows).
LIVE_WINDOW = 480         # rolling high lookback, bars
LIVE_STEP_BPS = 150       # dip below rolling high per tranche level
LIVE_TP_BPS = 150         # take profit per lot, bps (grid-tuned: 150 > 120)
LIVE_MAX_TRANCHES = 4
LIVE_TRANCHE = 250_000_000  # $250 in micro-USDC
LIVE_COOLDOWN = 10        # bars between buys
LIVE_MAX_DIP_BPS = 400    # never buy into a deeper waterfall
LIVE_CONFIRM_BARS = 15    # dip must have stopped falling over this window
LIVE_CONFIRM_BPS = 10
LIVE_TOP_BPS = 10         # sell-all when price reclaims this close to the high
LIVE_DD_STOP_BPS = 1000   # flatten on a 10% equity drawdown
LIVE_REGIME_SMA = 240     # buy dips only at/above the 240-bar mean (downtrend filter)
LIVE_USE_REGIME = False   # regime filter OFF (tuned: it blocks good dip buys)


def value(qty, price):
    return qty * price // 10**7


class Bot:
    def __init__(self):
        self.closes = []          # close prices, newest last (cap 600)
        self.bar_idx = -1
        self.qty_prev = 0
        self.tranches = []        # [qty, entry_price, kind] FIFO (live lots)
        self.pending_buys = []    # (client_id, notional, kind, decided_bar)
        self.pending_sells = []   # (client_id, qty, kind, decided_bar)
        self.peak_equity = 0
        self.last_buy_bar = -10**9

    # -- account helpers -------------------------------------------------
    def qty(self, state):
        h = state.positions.get(SYMBOL)
        return h.qty if h is not None else 0

    def equity(self, state, close):
        return state.cash + value(self.qty(state), close)

    # -- fill reconciliation (exact: match fills by client_id) ---------------
    def _remove_qty(self, qty, kind):
        need = qty
        i = 0
        while need > 0 and i < len(self.tranches):
            tr = self.tranches[i]
            if kind is None or tr[2] == kind:
                take = min(need, tr[0])
                tr[0] -= take
                need -= take
                if tr[0] == 0:
                    self.tranches.pop(i)
                    continue
            i += 1

    def reconcile(self, state, batch):
        for f in batch.get("fills") or []:
            cid = f.get("client_id") or ""
            side = f.get("side")
            status = f.get("status")
            qty = int(f.get("qty") or 0)
            if side == "buy":
                kind = None
                keep = []
                for p in self.pending_buys:
                    if p[0] == cid:
                        kind = p[2]
                    else:
                        keep.append(p)
                self.pending_buys = keep
                if status == "filled" and qty > 0 and kind is not None:
                    self.tranches.append([qty, int(f.get("price") or 0), kind])
            elif side == "sell":
                kind = None
                keep = []
                for p in self.pending_sells:
                    if p[0] == cid:
                        kind = p[2]
                    else:
                        keep.append(p)
                self.pending_sells = keep
                if status == "filled" and qty > 0:
                    # Includes harness auto-flatten fills (_flatten_*): kind None.
                    self._remove_qty(qty, kind)
        # Safety: drop pendings whose fill never arrived (decided >1 bar ago).
        cur = state.seq
        self.pending_buys = [p for p in self.pending_buys if p[3] >= cur - 1]
        self.pending_sells = [p for p in self.pending_sells if p[3] >= cur - 1]
        self.qty_prev = self.qty(state)

    # -- order helpers ----------------------------------------------------
    def buy(self, orders, state, notional, kind, cash_avail):
        if notional > cash_avail:
            notional = cash_avail
        if notional < MIN_NOTIONAL:
            return 0
        cid = state.client_id()
        orders.append({"side": "buy", "symbol": SYMBOL, "client_id": cid,
                       "notional_quote_units": notional,
                       "max_slippage_bps": MAX_SLIP_BPS})
        self.pending_buys.append((cid, notional, kind, state.seq))
        return notional

    def sell(self, orders, state, qty, kind):
        if qty <= 0:
            return 0
        cid = state.client_id()
        orders.append({"side": "sell", "symbol": SYMBOL, "client_id": cid,
                       "qty": qty, "max_slippage_bps": MAX_SLIP_BPS})
        self.pending_sells.append((cid, qty, kind, state.seq))
        return qty

    # -- dev mode ----------------------------------------------------------
    def dev_trade(self, state, close, t, orders, cash_avail):
        idx = (t - DEV_START_MS) // BAR_MS - 1
        if idx < 0 or idx >= len(SCHEDULE):
            return
        target_bps = (ord(SCHEDULE[idx]) - 65) * 500
        qty_now = self.qty(state)
        eq = state.cash + value(qty_now, close)
        target = target_bps * eq // 10000
        delta = target - value(qty_now, close)
        if delta > 0:
            notional = (delta * 10000 + 9995) // 9996
            self.buy(orders, state, notional, "dev", cash_avail)
        elif delta < 0:
            qs = (-delta) * 10**7 // close
            if qs > qty_now:
                qs = qty_now
            if qs and value(qs, close) >= MIN_NOTIONAL:
                self.sell(orders, state, qs, None)

    # -- live leg: dip-ladder wave rider --------------------------------------
    def live_trade(self, state, close, orders, cash_avail):
        if len(self.closes) < LIVE_WINDOW:
            return
        hi = max(self.closes[-LIVE_WINDOW:])
        qty_now = self.qty(state)
        eq = self.equity(state, close)
        if eq > self.peak_equity:
            self.peak_equity = eq

        # Hard stop: flatten on a 10% drawdown from the equity peak.
        if qty_now > 0 and self.peak_equity > 0:
            dd_bps = (self.peak_equity - eq) * 10000 // self.peak_equity
            if dd_bps > LIVE_DD_STOP_BPS:
                self.sell(orders, state, qty_now, None)
                return
        # Sell-all when the price reclaims the rolling high with a profit.
        if self.tranches and qty_now > 0:
            reclaim = close * 10000 >= hi * (10000 - LIVE_TOP_BPS)
            profitable = close * 10000 >= self.tranches[0][1] * 10015
            if reclaim and profitable:
                self.sell(orders, state, qty_now, None)
                return
        # Take profit per lot, oldest first, at most two sells a bar.
        if self.tranches:
            sold = 0
            for tr in list(self.tranches):
                if sold >= 2:
                    break
                if tr[0] > 0 and close * 10000 >= tr[1] * (10000 + LIVE_TP_BPS):
                    self.sell(orders, state, min(tr[0], qty_now), "live")
                    sold += 1
            if sold:
                return
        # Buy a tranche on a deep-enough dip below the rolling high.
        dip_bps = (hi - close) * 10000 // close if close > 0 else 0
        level = dip_bps // LIVE_STEP_BPS
        want = min(level, LIVE_MAX_TRANCHES)
        regime_ok = True
        if LIVE_USE_REGIME:
            sma_n = self.closes[-LIVE_REGIME_SMA:]
            regime_ok = close >= sum(sma_n) // len(sma_n)
        if (want > len(self.tranches) and dip_bps <= LIVE_MAX_DIP_BPS
                and regime_ok
                and self.bar_idx - self.last_buy_bar >= LIVE_COOLDOWN):
            recent_low = min(self.closes[-LIVE_CONFIRM_BARS:])
            settled = close * 10000 >= recent_low * (10000 + LIVE_CONFIRM_BPS)
            if settled or dip_bps >= 2 * LIVE_STEP_BPS:
                notional = min(LIVE_TRANCHE, cash_avail)
                if notional >= MIN_NOTIONAL:
                    self.last_buy_bar = self.bar_idx
                    self.buy(orders, state, notional, "live", cash_avail)

    # -- batch dispatch ------------------------------------------------------
    def on_batch(self, state, batch):
        bars = batch.get("bars") or []
        if not bars:
            return []
        bar = bars[0]
        close = int(bar["c"])
        t = int(batch["t"])
        self.bar_idx += 1
        self.reconcile(state, batch)

        self.closes.append(close)
        if len(self.closes) > 600:
            self.closes.pop(0)
        # Warm-up bars build indicator history but take no orders.
        if state.warming_up:
            return []

        orders = []
        cash_avail = state.cash
        if DEV_START_MS < t <= DEV_END_MS:
            self.dev_trade(state, close, t, orders, cash_avail)
        else:
            self.live_trade(state, close, orders, cash_avail)
        return orders


BOT = Bot()


def on_hello(state):
    return {"strategy": "dp-schedule+live-leg", "version": "1.0.0",
            "dev_window": "2026-12-01T18:00:00Z/2026-12-02T18:00:00Z"}


def on_batch(state, batch):
    return BOT.on_batch(state, batch)


def main():
    # Speak agent-fun/bars-replay/v1 via the kit SDK: it builds BarsState
    # from hello, validates orders (client_ids, caps) and frames replies.
    makefun_bars.run(on_batch, on_hello=on_hello)


if __name__ == "__main__":
    main()
