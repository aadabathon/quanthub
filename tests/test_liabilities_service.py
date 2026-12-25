"""Debts beside the book (D191): net worth, a margin loan counted once, the
comparison, the command, and that nothing else reads a debt. Made-up figures."""

import logging
import math
import re
from datetime import date, datetime, timedelta
from pathlib import Path
from statistics import NormalDist
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

import quant_hub
import quant_hub.liabilities as cli
from quant_hub.data.desk import LEVELS, Book, Claim, Outcome, Snapshot, VoiceOutput
from quant_hub.data.desk import Holding as DeskHolding
from quant_hub.data.liabilities import MARGIN, Liability, LiabilityError
from quant_hub.data.positions import Holding, Position, PositionSnapshot
from quant_hub.data.sources import DataSource
from quant_hub.data.types import PriceHistory
from quant_hub.services.activity import ActivityService
from quant_hub.services.book import PORTFOLIO_STATE_KEY, PortfolioBook
from quant_hub.services.desk import DeskService
from quant_hub.services.liabilities import NO_POSITIONS, NO_SNAPSHOT, LiabilityService
from quant_hub.services.market_service import MarketService
from quant_hub.services.portfolio import PortfolioService
from quant_hub.storage.activity_store import ActivityStore
from quant_hub.storage.desk_store import DeskStore
from quant_hub.storage.liabilities_store import LiabilityStore
from quant_hub.storage.position_store import PositionStore
from quant_hub.storage.state_store import ViewStateStore

NOW = datetime(2026, 11, 24, 17, 0)
TODAY = NOW.date()
R = (1 + 0.07 / 12)**12 - 1                                # 7.229% a year


class Closes(DataSource):
    """Two years of made-up closes for AAPL and SPY; records what it's asked."""

    name = "file"

    def __init__(self) -> None:
        self.asked: list[str] = []

    def get_history(self, symbol, start, end, basis):
        self.asked.append(repr((symbol, start, end, basis)))
        index = pd.bdate_range(end="2026-11-24", periods=520)
        rng = np.random.default_rng(sum(map(ord, symbol)))
        closes = 40 * np.exp(np.cumsum(rng.normal(0.0004, 0.01, len(index))))
        return PriceHistory(symbol, self.name, pd.DataFrame(
            {"open": closes, "high": closes, "low": closes, "close": closes,
             "volume": np.full(len(index), 1e6)}, index=index), basis)

    def get_quote(self, symbol):
        raise NotImplementedError


class World:
    """The services over made-up stores in one file."""

    def __init__(self, folder: Path) -> None:
        db = folder / "market_data.db"
        self.folder, self.now, self.closes = folder, NOW, Closes()
        self.positions, self.history = PositionStore(db), ActivityStore(db)
        self.state, self.desk, self.store = ViewStateStore(db), DeskStore(db), LiabilityStore(db)
        self.market = MarketService([self.closes])
        self.portfolio = PortfolioService(self.market, self.positions)
        self.activity = ActivityService(self.history, self.positions)
        self.debts = LiabilityService(self.store, self.portfolio, self.market, self.state,
                                      self.activity, self.desk, lambda: self.now)

    def close(self) -> None:
        for store in (self.positions, self.history, self.state, self.desk, self.store):
            store.close()

    def hold(self, stock: float, cash: float | None = None, source: str = "Generic",
             day: int = 20, account: str = "Brokerage") -> None:
        rows = [Position("AAPL", Holding.EQUITY, stock / 100.0, account, price=100.0, value=stock)]
        if cash is not None:
            rows.append(Position("USD", Holding.CASH, cash, account, value=cash))
        self.positions.save(PositionSnapshot(tuple(rows), datetime(2026, 11, day), source,
                                             f"nov{day}.csv"), NOW, f"sha{day}{source}{stock}")

    def did(self, *lines: str) -> None:
        path = self.folder / "history.csv"
        path.write_text("date,account,kind,symbol,quantity,price,commission,fees,amount\n"
                        + "\n".join(lines) + "\n", encoding="utf-8")
        self.activity.import_activity(path)

    def owe(self, balance: float | None = 20_000.0, rate: float = 0.07, name: str = "Loan A",
            **fields) -> Liability:
        return self.debts.add(Liability(name, fields.pop("as_of", TODAY), balance, rate, NOW,
                                        **fields))

    def claim(self, target: str = "book", cash: float = 0.0, **voices) -> int:
        """A desk snapshot whose ``voices`` claim a lognormal year, each
        (mean, vol) of the log."""
        said = tuple(VoiceOutput(name, "1", (Claim(f"{target}.return", 252, tuple(
            math.expm1(NormalDist(*law).inv_cdf(level)) for level in LEVELS)),))
            for name, law in voices.items())
        book = Book(TODAY, (DeskHolding("AAPL", 600.0, 100.0),), cash)
        return self.desk.save_snapshot(Snapshot(NOW, TODAY, "file", "1", book, said))


@pytest.fixture
def world(tmp_path):
    world = World(tmp_path)
    yield world
    world.close()


# -------------------------------------------------------------- net worth
def test_the_designs_example_on_the_board(world):
    world.hold(60_000.0)
    world.owe(ends=date(2031, 11, 1))
    board = world.debts.board()
    (row,) = board.rows
    assert (board.worth.book, board.worth.value, board.worth.leverage) == (60_000.0, 40_000.0, 1.5)
    assert board.owed == 20_000.0 and board.interest == pytest.approx(1_290.33, abs=0.01)
    assert row.earns == pytest.approx(R) == row.full and row.end.months == 60
    assert not row.owed.estimated and board.unrated is None


def test_what_a_debt_bought_counts_and_stays_once_its_paid_off(world):
    world.hold(60_000.0)
    loan = world.owe(worth=15_000.0)
    assert world.debts.board().worth.value == 55_000.0
    world.debts.update(loan.debt, balance=0.0)
    board = world.debts.board()
    assert board.rows[0].over and board.owed == 0.0 and board.worth.value == 75_000.0


def test_the_highest_earning_debt_comes_first_and_a_paid_one_last(world):
    world.owe(name="Low", rate=0.03)
    world.owe(name="Free until May", rate=0.25, interest_from=date(2027, 11, 24))
    world.owe(name="Card", rate=0.24)
    world.owe(0.0, name="Gone", rate=0.30)
    board = world.debts.board()
    assert [r.debt.name for r in board.rows] == ["Card", "Low", "Free until May", "Gone"]
    assert board.rows[2].earns == 0.0 and board.rows[2].full > 0.27


def test_an_estimate_says_so_and_a_new_balance_restarts_it(world):
    loan = world.owe(as_of=date(2026, 9, 24), payment=396.02)
    owed = world.debts.board().rows[0].owed
    assert (owed.estimated, owed.as_of, owed.months) == (True, date(2026, 9, 24), 2)
    assert owed.balance == pytest.approx(19_440.0, abs=1.0)
    world.debts.update(loan.debt, balance=19_400.0)
    owed = world.debts.board().rows[0].owed
    assert (owed.balance, owed.estimated, owed.as_of) == (19_400.0, False, TODAY)
    # Without a balance, it corrects the record, whose balance keeps its day.
    world.debts.update(loan.debt, rate=0.08)
    fixed = world.debts.debt(loan.debt)
    assert (fixed.balance, fixed.as_of, fixed.rate) == (19_400.0, TODAY, 0.08)
    assert len(world.store.records(loan.debt)) == 3


def test_without_your_positions_the_debts_still_show(world):
    assert world.debts.board().rows == ()
    world.owe()
    board = world.debts.board()
    assert board.worth is None and board.worth_note == NO_POSITIONS          # never the example's
    assert len(board.rows) == 1 and world.closes.asked == []
    world.hold(60_000.0)
    world.closes.get_history = lambda *a: (_ for _ in ()).throw(ValueError("no bars"))
    board = world.debts.board()
    assert board.worth is None and "couldn't be priced" in board.worth_note and board.rows


def test_owing_as_much_as_you_own_has_no_leverage(world):
    world.hold(20_000.0)
    world.owe()
    world.claim(baseline=(0.0, 0.16))
    assert world.debts.board().worth.leverage is None
    c = world.debts.compare(1, 5_000.0)
    assert (c.risk.hurdle, c.risk.kept, c.risk.paid) == (None, None, None)
    assert "as much as you own" in c.risk.note and c.voices


# ------------------------------------------------------- a margin loan, once
HISTORY = ("2026-11-02,Brokerage,deposit,,,,0,0,8500.00",
           "2026-11-03,Brokerage,buy,AAPL,100,100.00,0,0,-10000.00")


def shown_by_the_file(world):
    world.hold(10_000.0, -1_500.0)


def shown_by_the_history(world):
    world.hold(10_000.0, None, "Fidelity")
    world.did(*HISTORY)


def shown_by_nothing(world):
    world.hold(10_000.0, None, "Fidelity")
    world.owe(1_500.0, 0.09, "Margin loan", kind=MARGIN)


@pytest.mark.parametrize("told, equity", [
    (shown_by_the_file, 8_500.0), (shown_by_the_history, 10_000.0), (shown_by_nothing, 10_000.0)])
def test_a_margin_loan_comes_off_exactly_once(world, told, equity):
    """$10,000 of stock on $1,500 of margin, and $2,000 owed elsewhere:
    $6,500 of your own, however the loan is told."""
    told(world)
    world.owe(2_000.0)
    board = world.debts.board()
    assert board.book.view.equity == equity                      # Portfolio's own, left alone
    assert board.worth.book == 10_000.0 and board.owed == 3_500.0
    assert board.worth.value == pytest.approx(6_500.0)
    assert board.worth.leverage == pytest.approx(10_000.0 / 6_500.0)


@pytest.mark.parametrize("told, source", [(shown_by_the_file, "your positions file"),
                                          (shown_by_the_history, "your imported history")])
def test_a_typed_margin_balance_is_set_aside_once_its_shown(world, told, source):
    told(world)
    board = world.debts.board()
    assert board.unrated.loan == 1_500.0 and board.unrated.source == source
    assert board.worth.value == 8_500.0                          # counted before it has a rate
    world.owe(9_999.0, 0.09, "Margin loan", kind=MARGIN)
    board = world.debts.board()
    (row,) = board.rows
    assert (row.owed.balance, row.source, row.set_aside) == (1_500.0, source, True)
    assert row.owed.as_of == date(2026, 11, 20) and board.unrated is None
    assert board.worth.value == 8_500.0 and row.earns == pytest.approx((1 + 0.09 / 12)**12 - 1)


def test_a_margin_loan_nothing_tells_is_listed_without_a_size(world):
    world.hold(10_000.0, 500.0)
    world.owe(None, 0.09, "Margin loan", kind=MARGIN)
    board = world.debts.board()
    assert board.rows[0].owed is None and board.owed == 0.0
    assert board.worth.value == 10_500.0
    with pytest.raises(LiabilityError, match="nothing tells the size"):
        world.debts.compare(1, 100.0)


def test_a_history_that_doesnt_match_the_file_tells_nothing(world):
    world.hold(10_000.0, 200.0, "Fidelity")                      # the history implies no cash line
    world.did(*HISTORY)
    assert world.debts.board().unrated is None


def test_two_accounts_loans_dont_net_against_the_others_cash(world):
    rows = tuple(Position("USD", Holding.CASH, cash, account, value=cash)
                 for account, cash in (("A", -1_500.0), ("B", 1_000.0)))
    stock = Position("AAPL", Holding.EQUITY, 100.0, "A", price=100.0, value=10_000.0)
    world.positions.save(PositionSnapshot((stock, *rows), datetime(2026, 11, 20), "IBKR", "x"),
                         NOW, "two")
    world.owe(2_000.0)
    board = world.debts.board()
    assert board.unrated.loan == 1_500.0 and board.worth.value == pytest.approx(7_500.0)


# ---------------------------------------------------------- the comparison
def test_the_designs_comparison(world):
    world.hold(60_000.0)
    world.owe(ends=date(2031, 11, 1))
    number = world.claim(mine=(0.1, 0.1), regimes=(0.05, 0.16), baseline=(0.0, 0.16),
                         garch=(0.0, 0.16), tail=(0.08, 0.2))
    c = world.debts.compare(1, 5_000.0)
    assert c.paid.gain == pytest.approx(361.45, abs=0.01) and c.cash_gain == pytest.approx(200.0)
    assert c.threshold == pytest.approx(R) and c.plain == pytest.approx(math.log1p(R))
    assert [(v.voice, v.drift) for v in c.voices] == [
        ("baseline", False), ("garch", False), ("regimes", True), ("tail", True), ("mine", None)]
    base = c.voices[0]
    assert base.below.text == "67%"
    assert (base.low, base.high) == pytest.approx((-1_157.0, 1_505.0), abs=1.0)
    assert c.voices[2].below.value == pytest.approx(NormalDist(0.05, 0.16).cdf(math.log1p(R)))
    assert (c.snapshot, c.snapshot_day, c.scored) == (number, TODAY, 0)
    # The hurdle, from the book's own replay.
    view = world.debts.board().book.view
    vol, x = view.report.vol_annual, 0.125
    assert c.risk.vol == pytest.approx(vol)
    assert c.risk.hurdle == pytest.approx(math.log1p(R) + (1.375 + x / 2) * vol**2)
    assert (c.risk.kept, c.risk.paid) == (1.5, 1.375)
    assert c.risk.mean == pytest.approx(view.report.pnl.mean() * 252 / 60_000.0)
    assert c.risk.mean_error == pytest.approx(vol / math.sqrt(view.report.years))
    taxed = world.debts.compare(1, 5_000.0, tax=0.15)
    assert taxed.threshold == pytest.approx(R / 0.85)
    assert taxed.voices[0].high == pytest.approx(0.85 * base.high)
    assert taxed.voices[0].low == base.low and taxed.voices[0].below.value > base.below.value


def test_the_market_instead_of_your_book(world):
    world.hold(60_000.0)
    world.owe()
    world.claim("SPY", baseline=(0.0, 0.16))
    c = world.debts.compare(1, 5_000.0, "spy")
    assert c.into == "SPY" and c.voices[0].below.text == "67%"
    view = world.debts.board().book.view
    spy, book = view.returns["SPY"], view.report.pnl / 60_000.0
    assert c.risk.hurdle == pytest.approx(math.log1p(R) + 1.375 * book.cov(spy) * 252
                                          + 0.5 * 0.125 * spy.var() * 252)
    assert "no voice" in world.debts.compare(1, 5_000.0).notes[0]            # none on the book
    with pytest.raises(LiabilityError, match="your book or in SPY"):
        world.debts.compare(1, 5_000.0, "MSFT")
    world.state.save(PORTFOLIO_STATE_KEY, {"benchmark": "AAPL"})
    c = world.debts.compare(1, 5_000.0, "SPY")
    assert c.risk.hurdle is None and "Set its Benchmark to SPY" in c.risk.note


def test_portfolios_own_cash_rate_is_used(world):
    world.owe()
    world.state.save(PORTFOLIO_STATE_KEY, {"rate": "5"})
    c = world.debts.compare(1, 5_000.0)
    assert c.cash_gain == pytest.approx(250.0)
    assert c.notes == (NO_SNAPSHOT,) and c.risk.note == NO_POSITIONS and c.voices == ()


def test_a_borrowing_book_is_read_on_what_it_holds(world):
    """The same holdings with a margin loan in the file, or without one: a
    dollar kept in the book earns the same."""
    world.hold(60_000.0, -10_000.0)
    world.owe(10_000.0)
    world.owe(None, 0.09, "Margin loan", kind=MARGIN)
    world.claim(cash=-10_000.0, baseline=(0.0, 0.16))
    c = world.debts.compare(1, 5_000.0)
    claims = [math.expm1(NormalDist(0.0, 0.16).inv_cdf(level)) for level in LEVELS]
    assert c.voices[0].low == pytest.approx(5_000.0 * claims[0] * 50 / 60)
    report = world.debts.board().book.view.report
    assert report.equity == 50_000.0
    assert c.risk.vol == pytest.approx(report.vol_annual * 50 / 60)
    assert c.risk.kept == 1.5
    # and the margin loan can be paid down as any debt
    assert world.debts.compare(2, 5_000.0).paid.rate == pytest.approx((1 + 0.09 / 12)**12 - 1)


def test_a_scored_year_is_counted_once_a_snapshot(world):
    world.owe()
    number = world.claim(baseline=(0.0, 0.16))
    for subject, horizon, status in (("book", 252, "resolved"), ("SPY", 252, "resolved"),
                                     ("book", 63, "resolved")):
        world.desk.save_outcome(Outcome(number, subject, horizon, status, 0.1, 0.16, -0.1, "",
                                        "file", NOW))
    assert world.debts.compare(1, 5_000.0).scored == 1


def test_a_name_or_a_margin_loan_is_kept_once(world):
    world.owe()
    world.owe(None, 0.09, "Margin loan", kind=MARGIN)
    for fields in ({"name": "loan a"}, {"name": "Other", "kind": MARGIN}):
        with pytest.raises(LiabilityError, match="update it instead") as refused:
            world.owe(**fields)
        assert "oan a" not in str(refused.value).replace("margin loan", "")
    with pytest.raises(LiabilityError, match="debt #2 has that name"):
        world.debts.update(1, name="MARGIN LOAN")
    with pytest.raises(LiabilityError, match="no debt #7"):
        world.debts.update(7, rate=0.1)


# ------------------------------------------------- nothing else reads a debt
def test_portfolio_and_the_desk_are_the_same_with_debts_as_without(world):
    world.hold(60_000.0, 1_000.0)
    world.did("2026-11-02,Brokerage,deposit,,,,0,0,61000.00",
              "2026-11-03,Brokerage,buy,AAPL,600,100.00,0,0,-60000.00")

    def everything():
        book = PortfolioBook(world.portfolio, world.market, world.state, lambda: NOW).book()
        r = book.view.report
        desk = DeskStore(":memory:")                             # a second take that day is refused
        service = DeskService(desk, world.market, world.activity, world.folder / "desk")
        taken = service.take("file", NOW).snapshot
        assert taken.voices and taken.book.holdings
        desk.close()
        return (r.equity, r.vol, r.beta, r.mean, r.kelly, r.net_exposure, r.weights.tolist(),
                r.pnl.tolist(), r.var_historical, r.es_historical, book.view.growth.growth,
                taken.sha256, taken.to_json())
    before = everything()
    world.owe()
    world.owe(1_500.0, 0.09, "Margin loan", kind=MARGIN)
    world.debts.compare(1, 5_000.0)
    assert everything() == before


# An import, the core's service or store, or the table: not a company's balance sheet.
NAMES_A_DEBT = re.compile(r"\b(?:quant_hub|data|models|services|storage)\.liabilit|"
                          r"import liabilit|(?:core|debts?)\.liabilit(?:ies|y_store)\b|"
                          r"\bliability_store\b|(?:FROM|INTO|EXISTS) liabilities\b")


def test_only_the_debts_own_modules_name_them():
    """No page, routine, report, claim or provider can read a debt, since
    none names their module, table or service. Part two adds the card."""
    root = Path(quant_hub.__file__).parent
    named = {p.relative_to(root).as_posix() for p in root.rglob("*.py")
             if NAMES_A_DEBT.search(p.read_text(encoding="utf-8"))}
    assert named == {"core.py", "liabilities.py", "models/liabilities.py",
                     "services/liabilities.py", "storage/schema.py", "storage/liabilities_store.py"}
    for skill in (root.parent / ".claude").rglob("*"):
        if skill.is_file():
            assert "quant_hub.liabilities" not in skill.read_text(encoding="utf-8"), skill


SECRETS = ("Zebra", "43217", "43,217", "6.37", "0.0637", "987.65", "54321", "54,321")


def test_no_log_line_or_request_holds_a_name_or_a_figure(world, caplog):
    with caplog.at_level(logging.DEBUG):
        world.hold(60_000.0)
        world.claim(baseline=(0.0, 0.16))
        loan = world.owe(43_217.89, 0.0637, "Zebra", payment=987.65, worth=54_321.0)
        world.debts.update(loan.debt, balance=43_217.0)
        world.debts.board()
        world.debts.compare(loan.debt, 4_321.0)
        for wrong in (lambda: world.owe(43_217.89, 0.0637, "Zebra"),
                      lambda: world.debts.update(loan.debt, balance=-43_217.0),
                      lambda: world.debts.compare(loan.debt, 543_210.0)):
            with pytest.raises(LiabilityError) as refused:
                wrong()
            assert not any(s in str(refused.value) for s in SECRETS)
        world.debts.remove(loan.debt)
    assert "removed debt #1" in caplog.text and world.closes.asked
    said = caplog.text + "\n".join(world.closes.asked)
    assert not any(s in said for s in SECRETS)


# ------------------------------------------------------------- the command
@pytest.fixture
def command(world, monkeypatch, capsys):
    monkeypatch.setattr(cli, "build_core", lambda: SimpleNamespace(
        liabilities=world.debts, shutdown=lambda: None))
    monkeypatch.setattr(cli, "datetime", SimpleNamespace(now=lambda: NOW))

    def run(*args, answers=()):
        waiting = iter(answers)

        def answer(question):
            print(question, end="")
            try:
                return next(waiting)
            except StopIteration:
                raise EOFError from None
        monkeypatch.setattr("builtins.input", answer)
        code = cli.main(list(args))
        assert next(waiting, None) is None, "an answer wasn't asked for"
        out = capsys.readouterr()
        return code, out.out, out.err
    return run


def test_adding_listing_comparing_updating_and_removing(world, command):
    code, out, _ = command("list")
    assert code == 0 and out == ("No debts entered. Add one to see what paying it down earns: "
                                 "py -3.12 -m quant_hub.liabilities add\n")
    world.hold(60_000.0)
    world.claim(baseline=(0.0, 0.16), regimes=(0.05, 0.16))
    code, out, _ = command("add", answers=[
        "Loan A 123456", "Loan A", "twenty", "$20,000", "", "7%", "", "", "", "2031-11", "", "",
        "", "y"])
    assert code == 0 and "kept as debt #1" in out
    assert "a name can't have four digits in a row" in out and "that isn't dollars" in out
    assert "123456" not in out and "twenty" not in out
    kept = world.debts.debt(1)
    assert (kept.balance, kept.rate, kept.as_of, kept.ends, kept.payment, kept.worth) == (
        20_000.0, pytest.approx(0.07), TODAY, date(2031, 11, 1), None, None)

    code, out, _ = command("list")
    assert code == 0
    for line in ("#1 Loan A: $20,000 on 2026-11-24",
                 "7.00%, fixed; paying it down earns 7.23% a year",
                 "$396.02 a month, paid off November 2031; $3,761 interest still to pay",
                 "Debts $20,000; interest over the next 12 months $1,290",
                 "Net worth $40,000: your book $60,000, less the debts",
                 "Book ÷ net worth 1.50×"):
        assert line in out

    code, out, _ = command("compare", "1", answers=["5000"])
    assert code == 0
    for line in ("pay it down      +$361   certain, for as long as you'd have carried the debt",
                 "keep it          +$200   in cash at 4.00%",
                 "baseline       −$1,157 to +$1,505    67%", "claim a drift:",
                 "No one-year claim has been scored yet.",
                 "ends the loan in June 2030, not November 2031, and saves $1,762",
                 "at a mean of 7.0% a year on average, and at",
                 "1.50× if you don't, 1.38× if you pay the $5,000 out of your book",
                 "Not counted: an employer match"):
        assert line in out, line

    # A month on, the balance is an estimate, and says from when.
    world.now = NOW + timedelta(days=31)
    out = command("list")[1]
    assert "≈ $19,721, estimated from 2026-11-24" in out and "Net worth ≈ $40,279" in out
    world.now = NOW
    # Enter keeps everything; a payment replaces the last month.
    code, out, _ = command("update", "1", answers=["", "19000", "", "", "daily", "v", "400", "",
                                                   "22", "15000", "y"])
    assert code == 0 and "debt #1 updated" in out
    kept = world.debts.debt(1)
    assert (kept.name, kept.balance, kept.compounds, kept.variable, kept.payment, kept.ends,
            kept.worth) == ("Loan A", 19_000.0, "daily", True, 400.0, None, 15_000.0)
    out = command("list")[1]
    assert "7.00%, variable, compounded daily; paying it down earns 5.61% a year, at today's rate" \
        ", after 22% tax saved" in out
    assert "plus $15,000 for what they bought" in out
    assert "certain only until the rate next changes" in command("compare", "1", "--pay", "50")[1]
    # Paid off: nothing but its balance is asked, and its worth stays.
    assert command("update", "1", answers=["", "0", "", "yes"])[0] == 0
    assert "paid off" in command("list")[1]

    assert command("remove", "1", answers=["n"])[:2][0] == 1 and world.debts.debts()
    code, out, _ = command("remove", "1", answers=["y"])
    assert code == 0 and "debt #1 removed" in out and "before-removing-debt-1" in out
    assert world.debts.debts() == []


def test_stopping_saves_nothing(world, command):
    for answers in ([], ["Loan A"], ["Loan A", "20000", "", "7", "", "", "396.02", "", "", "",
                                     "n"]):
        code, out, _ = command("add", answers=answers)
        assert code == 1 and "stopped: nothing was saved" in out
    assert world.debts.debts() == []


def test_a_margin_loan_asks_only_for_its_rate(world, command):
    shown_by_the_file(world)
    world.owe(2_000.0)
    out = command("list")[1]
    assert "Margin loan: $1,500 on 2026-11-20, from your positions file" in out
    assert "its rate isn't in either" in out
    code, out, _ = command("add", "--margin", answers=["", "", "9", "", "v", "", "y"])
    assert code == 0 and "from your positions file or history" in out
    out = command("list")[1]
    assert "#2 Margin loan: $1,500 on 2026-11-20, from your positions file" in out
    assert "your book $10,000 before its margin loan" in out and "Net worth $6,500" in out


def test_a_card_with_no_payment_ages_and_a_payment_too_small_says_so(world, command):
    world.owe(3_000.0, 0.24, "Card", as_of=TODAY - timedelta(days=40))
    world.owe(1_000.0, 0.12, "Loan B", payment=5.0)
    out = command("list")[1]
    assert "$3,000 on 2026-10-15, 40 days ago: over 35 days old" in out and "update 1" in out
    assert "$5.00 a month, which doesn't pay it off, even in 100 years" in out
    assert "as if you pay nothing on a debt with no payment" in out
    assert f"Net worth isn't shown: {NO_POSITIONS}" in out


def test_a_mistyped_command_repeats_nothing(command, capsys):
    for args in (["add", "Zebra", "43217"], ["compare", "Zebra"], ["compare", "1", "--pay", "43217x"],
                 ["43217"], ["update"], ["compare", "1", "--tax", "43217"], ["list", "--Zebra=43217"]):
        try:
            code, out, err = command(*args)
        except SystemExit as stopped:
            code, (out, err) = stopped.code, capsys.readouterr()
        assert code != 0 and err and not any(s in out + err for s in SECRETS), args
    code, out, err = command("compare", "9", "--pay", "10")
    assert code == 1 and err == "no debt #9\n"
