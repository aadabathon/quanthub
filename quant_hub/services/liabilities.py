"""Your debts beside your book: what you're worth, and what a dollar does in
each place (D191; ``docs/liabilities-design.md``).

``LiabilityService`` reads the debts you typed, your newest positions and the
desk's newest snapshot, and does the sums in ``models/liabilities.py``. The
command reads it (``quant_hub/liabilities.py``). It never says pay or invest.

**What it reads, and never writes.** The book is Portfolio's own analysis of
your newest snapshot (``services/book.py``), with the page's own settings:
its equity, its replayed volatility and mean, and cash's rate from "Rate %".
The voices' claims are the desk's newest snapshot's, as stored, cited by its
number. Nothing here changes either: no debt enters Portfolio's figures, the
desk's book, a claim or a score. No request carries a debt, and no log line
or error here holds a name or a figure.

**A margin loan is counted once.** The book here is what you hold, before
any margin loan; the loan is then one of your debts. Three cases:

- **The file shows negative cash** (IBKR, the generic layout). Portfolio's
  equity is already less the loan, so the loan is added back to the book and
  subtracted with the debts: net worth doesn't move.
- **The file leaves the loan out** (Fidelity's), and your imported history
  matches every file's cash to the cent. The loan is how far each account's
  settled cash and margin sit below zero (``ledger.margin_lines``).
  Portfolio's equity is too high by it, and it comes off once here.
- **The file leaves it out and no history tells it.** Then the balance you
  typed counts.

Once a file or the history shows a loan, the balance you typed is set aside,
and only its rate is used.

**The example book is never yours,** so net worth needs a positions import.
Without one, or when the book can't be priced, the debts are still listed.

**What a debt bought** stays in net worth after the debt is paid off, until
you remove the debt or change the worth.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime

from quant_hub.data.desk import MARKET
from quant_hub.data.liabilities import MARGIN, Liability, LiabilityError
from quant_hub.data.positions import Holding, PositionSnapshot
from quant_hub.models.ledger import margin_lines
from quant_hub.models.liabilities import (
    Chance,
    NetWorth,
    PayDown,
    Payoff,
    Standing,
    break_even,
    chance_below,
    full_rate,
    growth_hurdle,
    interest_ahead,
    monthly_payment,
    next_year_rate,
    pay_down,
    payoff,
    per_dollar_held,
    standing,
)
from quant_hub.models.portfolio import TRADING_DAYS
from quant_hub.services.activity import ActivityService
from quant_hub.services.book import Book, PortfolioBook, portfolio_settings
from quant_hub.services.market_service import MarketService
from quant_hub.services.portfolio import PortfolioService
from quant_hub.storage.desk_store import DeskStore, DeskStoreError
from quant_hub.storage.liabilities_store import LiabilityStore
from quant_hub.storage.state_store import ViewStateStore

YEAR_AHEAD = 252                               # sessions: the voices' longest claim
#: Whether each of Quant Hub's voices claims a drift (``models/voices.py``).
#: The driftless ones do so on purpose. An extension's voice isn't known.
DRIFT = {"baseline": False, "garch": False, "gjr": False, "bootstrap": False,
         "regimes": True, "tail": True}
BOOK = "book"
#: The layout that leaves a margin loan out of its cash (module docstring).
LEAVES_LOANS_OUT = "Fidelity"

NO_POSITIONS = "no positions imported: import them on Portfolio to see your net worth"
NO_SNAPSHOT = "the desk has no snapshot, so no voice has a claim: open Desk and take one"


@dataclass(frozen=True, repr=False)
class Margin:
    """A margin loan that your positions file or history shows."""

    loan: float = 0.0                  # all of it
    in_equity: float = 0.0             # the part Portfolio's equity is already less
    day: date | None = None
    source: str = ""                   # who says so, for you to read


@dataclass(frozen=True, repr=False)
class Row:
    """One debt as it stands."""

    debt: Liability
    owed: Standing | None              # None: a margin loan nothing tells the size of
    source: str = ""                   # who told a margin loan's size, when you didn't
    set_aside: bool = False            # the balance you typed isn't used
    earns: float = 0.0                 # a dollar paid down, over the next 12 months
    full: float = 0.0                  # and over a year once interest runs
    payment: float | None = None
    end: Payoff | None = None
    interest: float = 0.0              # the next 12 months'

    @property
    def over(self) -> bool:
        return self.owed is not None and self.owed.balance == 0.0


@dataclass(frozen=True, repr=False)
class Board:
    """Every debt, the highest earning first, and what you're worth."""

    day: date
    rows: tuple[Row, ...]
    unrated: Margin | None             # a margin loan you haven't typed a rate for
    owed: float
    interest: float
    worth: NetWorth | None
    worth_note: str = ""               # why there's none
    book: Book | None = None
    margin: Margin = Margin()

    def row(self, debt: int) -> Row:
        for row in self.rows:
            if row.debt.debt == debt:
                return row
        raise LiabilityError(f"no debt #{debt}")


@dataclass(frozen=True, repr=False)
class VoiceSays:
    """One voice's year on the amount, after the tax you named."""

    voice: str
    drift: bool | None                 # whether it claims one; None: an extension's voice
    low: float                         # dollars, at its 5%
    high: float                        # and its 95%
    below: Chance                      # of ending below what paying down earns


@dataclass(frozen=True, repr=False)
class Risk:
    """What keeping the debt does to your net worth's risk, and the mean an
    investment needs for it. A None is something that means nothing here,
    and ``note`` says why."""

    kept: float | None = None          # the book over net worth
    paid: float | None = None          # and after paying down out of the book
    hurdle: float | None = None        # the mean for net worth to grow as fast
    vol: float | None = None           # the asset's a year, that the hurdle used
    mean: float | None = None          # the asset's replayed mean
    mean_error: float | None = None    # and its standard error
    note: str = ""


@dataclass(frozen=True, repr=False)
class Comparison:
    """An amount paid down, kept in cash, or invested, a year on."""

    row: Row
    amount: float
    into: str                          # BOOK, or the market's symbol
    tax: float
    paid: PayDown
    cash_rate: float
    threshold: float                   # the return investing has to beat, before tax
    voices: tuple[VoiceSays, ...]
    snapshot: int | None               # the desk snapshot the claims are from
    snapshot_day: date | None
    scored: int                        # how many one-year claims have been scored
    plain: float                       # ln(1 + threshold): the mean that matches on average
    risk: Risk
    notes: tuple[str, ...] = ()        # what the claims couldn't say, and why

    @property
    def cash_gain(self) -> float:
        return self.amount * self.cash_rate


class LiabilityService:
    """See module docstring. ``board`` and ``compare`` read bars through
    Portfolio's source: call them on the worker thread."""

    def __init__(self, store: LiabilityStore, portfolio: PortfolioService,
                 market: MarketService, state: ViewStateStore, activity: ActivityService,
                 desk: DeskStore, now: Callable[[], datetime] = datetime.now) -> None:
        self._store = store
        self._portfolio = portfolio
        self._market = market
        self._state = state
        self._activity = activity
        self._desk = desk
        self._now = now

    # -------------------------------------------------------------- typing
    def debts(self) -> list[Liability]:
        """Each debt as last typed. Reads the table and nothing else."""
        return self._store.current()

    def debt(self, number: int) -> Liability:
        for debt in self.debts():
            if debt.debt == number:
                return debt
        raise LiabilityError(f"no debt #{number}")

    def add(self, record: Liability) -> Liability:
        """Keep a new debt. A name already used is refused, as is a second
        margin loan: change the first one instead."""
        for known in self.debts():
            if known.name.casefold() == record.name.casefold():
                raise LiabilityError(f"debt #{known.debt} has that name: update it instead")
            if known.kind == record.kind == MARGIN:
                raise LiabilityError(f"debt #{known.debt} is your margin loan: update it instead")
        return self._store.add(record.changed(debt=None, id=None))

    def update(self, number: int, **changes) -> Liability:
        """Keep a new record of a debt with ``changes``. A new balance is
        today's unless you give its day; without one, the record corrects
        the last, and its balance keeps its day."""
        was, now = self.debt(number), self._now()
        if changes.get("balance") is not None:
            changes.setdefault("as_of", now.date())
        name = changes.get("name", was.name).casefold()
        for known in self.debts():
            if known.debt != number and known.name.casefold() == name:
                raise LiabilityError(f"debt #{known.debt} has that name")
        return self._store.add(was.changed(entered_at=now, id=None, **changes))

    def remove(self, number: int):
        """Delete a debt's records, after a backup; returns its path."""
        self.debt(number)
        return self._store.remove(number, self._now())

    # ------------------------------------------------------------- reading
    def board(self) -> Board:
        """Every debt, and your net worth (module docstring)."""
        today, debts = self._now().date(), self.debts()
        book, margin, note = self._positions()
        rows, bought = [], 0.0
        for debt in debts:
            bought += debt.worth or 0.0
            rows.append(self._row(debt, today, margin))
        rows.sort(key=lambda r: (r.over, -r.earns, r.debt.debt))
        rated = any(r.debt.kind == MARGIN for r in rows)
        unrated = margin if margin.loan > 0.0 and not rated else None
        owed = (sum(r.owed.balance for r in rows if r.owed is not None)
                + (unrated.loan if unrated else 0.0))
        worth = (None if book is None else
                 NetWorth(book.view.equity + margin.in_equity, owed, bought))
        return Board(today, tuple(rows), unrated, owed, sum(r.interest for r in rows), worth,
                     note, book, margin)

    def compare(self, number: int, amount: float, into: str = BOOK, tax: float = 0.0
                ) -> Comparison:
        """``amount`` off debt ``number`` beside the same in cash and
        invested ``into`` your book or the market (module docstring)."""
        into = into.strip()
        into = BOOK if into.lower() == BOOK else into.upper()
        if into not in (BOOK, MARKET):
            raise LiabilityError(f"invest in your book or in {MARKET}: only those have claims")
        board = self.board()
        row = board.row(number)
        if row.owed is None:
            raise LiabilityError(f"debt #{number} is a margin loan nothing tells the size of: "
                                 f"update it with its balance")
        rate = portfolio_settings(self._state, self._market.source_names).rate
        paid = pay_down(row.debt, row.owed, amount, rate)
        threshold = break_even(paid.rate, tax)
        voices, snapshot, day, notes = self._voices(into, amount, threshold, tax)
        return Comparison(row, amount, into, tax, paid, rate, threshold, voices, snapshot, day,
                          self._scored(), math.log1p(threshold),
                          self._risk(board, into, amount, threshold), tuple(notes))

    # ----------------------------------------------------------- internals
    def _positions(self) -> tuple[Book | None, Margin, str]:
        """Your analysed book and its margin loan, or why there's none."""
        try:
            if not self._portfolio.snapshots():
                return None, Margin(), NO_POSITIONS
            book = PortfolioBook(self._portfolio, self._market, self._state, self._now).book()
        except Exception as exc:                 # a source may raise anything
            return None, Margin(), f"your book couldn't be priced, so there's no net worth: {exc}"
        return book, self._margin(book.snapshot), ""

    def _margin(self, snapshot: PositionSnapshot) -> Margin:
        cash: dict[str, float] = {}
        for p in snapshot.positions:
            if p.kind is Holding.CASH:
                cash[p.account] = cash.get(p.account, 0.0) + (p.market_value or 0.0)
        shown = sum(max(0.0, -c) for c in cash.values())
        day, hidden = snapshot.as_of.date(), 0.0
        if LEAVES_LOANS_OUT in snapshot.source:
            history = self._activity.transactions()
            if history and self._activity.reconcile().cash_reconciled:
                funds = {p.symbol for p in snapshot.positions if p.kind is Holding.CASH}
                hidden = max(0.0, margin_lines(history, funds, day) - shown)
        source = ("your positions file" if shown else "") + (" and " if shown and hidden else "")
        return Margin(shown + hidden, shown, day,
                      source + ("your imported history" if hidden else ""))

    def _row(self, debt: Liability, today: date, margin: Margin) -> Row:
        source, set_aside = "", False
        if debt.kind == MARGIN and margin.loan > 0.0:
            # The file or the history tells it: it's all owed as of that day.
            owed = Standing(margin.loan, margin.day, False, 0, (today - margin.day).days)
            source, set_aside = margin.source, debt.balance is not None
            debt = debt.changed(balance=margin.loan, as_of=min(margin.day, debt.entered_at.date()))
        elif debt.balance is None:
            return Row(debt, None, earns=full_rate(debt), full=full_rate(debt))
        else:
            owed = standing(debt, today)
        return Row(debt, owed, source, set_aside, next_year_rate(debt, today), full_rate(debt),
                   monthly_payment(debt), payoff(debt, owed), interest_ahead(debt, owed))

    def _voices(self, into: str, amount: float, threshold: float, tax: float
                ) -> tuple[tuple[VoiceSays, ...], int | None, date | None, list[str]]:
        """Each voice's one-year claim on ``into`` from the desk's newest
        snapshot, in dollars on ``amount``."""
        summaries = self._desk.snapshots()
        if not summaries:
            return (), None, None, [NO_SNAPSHOT]
        try:
            snapshot = self._desk.load(summaries[0].id)
        except DeskStoreError as exc:
            return (), None, None, [f"the desk's newest snapshot couldn't be read: {exc}"]
        says, notes = [], []
        for output in snapshot.voices:
            claim = next((c for c in output.claims if c.quantiles and c.horizon == YEAR_AHEAD
                          and c.target == f"{into}.return"), None)
            if claim is None:
                continue
            try:
                returns = claim.quantiles
                if into == BOOK:
                    value, loan = snapshot.book.value, max(0.0, -snapshot.book.cash)
                    returns = per_dollar_held(returns, value, loan)
                below = chance_below(returns, threshold)
            except LiabilityError as exc:
                notes.append(f"{output.voice}'s claim can't be read here: {exc}")
                continue
            low, high = (amount * (r * (1.0 - tax) if r > 0.0 else r)
                         for r in (returns[0], returns[-1]))
            says.append(VoiceSays(output.voice, DRIFT.get(output.voice), low, high, below))
        if not says:
            notes.append(f"no voice in the desk's newest snapshot claims a year of "
                         f"{'your book' if into == BOOK else into}")
        # The driftless first, an extension's last, and otherwise as stored.
        says.sort(key=lambda v: (v.drift is None, bool(v.drift)))
        return tuple(says), summaries[0].id, snapshot.as_of, notes

    def _scored(self) -> int:
        """How many snapshots' one-year returns are known."""
        return len({o.snapshot_id for o in self._desk.outcomes()
                    if o.horizon == YEAR_AHEAD and o.status == "resolved"})

    def _risk(self, board: Board, into: str, amount: float, threshold: float) -> Risk:
        """The replayed volatility and mean of your book or the market, and
        the growth hurdle they give (``models/liabilities.py``)."""
        if board.worth is None:
            return Risk(note=board.worth_note)
        held, worth, report = board.worth.book, board.worth.value, board.book.view.report
        # The replay is P&L in dollars: per dollar held, before any loan.
        moves = report.pnl / held
        asset = moves
        if into != BOOK:
            returns = board.book.view.returns
            if returns is None or into not in returns:
                return Risk(note=f"no hurdle for growth: Portfolio's analysis holds no {into}. "
                                 f"Set its Benchmark to {into}")
            asset = returns[into].reindex(moves.index)
        variance = float(asset.var(ddof=1)) * TRADING_DAYS
        replayed = {"vol": math.sqrt(variance), "mean": float(asset.mean()) * TRADING_DAYS,
                    "mean_error": math.sqrt(variance * TRADING_DAYS / len(asset))}
        if worth <= 0.0:
            return Risk(**replayed, note="you owe as much as you own, or more, so leverage and a "
                                         "hurdle for growth mean nothing")
        if amount > held:
            return Risk(**replayed, kept=held / worth,
                        note="no hurdle for growth: the amount is more than your book")
        after = (held - amount) / worth
        covariance = float(asset.cov(moves)) * TRADING_DAYS
        return Risk(held / worth, after, growth_hurdle(threshold, after, amount / worth, variance,
                                                       covariance), **replayed)

