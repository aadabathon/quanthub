"""Debts (D191): the record and its readers, then the math against cases
worked by hand. Every figure is made up."""

import logging
import math
import traceback
from datetime import date, datetime, timedelta
from itertools import islice
from statistics import NormalDist

import numpy as np
import pytest

from quant_hub.data.desk import LEVELS
from quant_hub.data.liabilities import (
    DAILY,
    MARGIN,
    MONTHLY,
    YEARLY,
    Liability,
    LiabilityError,
    day,
    dollars,
    month,
    percent,
)
from quant_hub.models.liabilities import (
    Chance,
    NetWorth,
    break_even,
    chance_below,
    full_rate,
    growth_hurdle,
    interest_ahead,
    month_rate,
    monthly_payment,
    next_year_rate,
    pay_down,
    payment_day,
    payoff,
    per_dollar_held,
    standing,
    walk,
    year_rate,
)

DAY = date(2026, 1, 15)
NOW = datetime(2026, 1, 20, 9, 0)


def debt(balance=1_000.0, rate=0.12, **fields) -> Liability:
    return Liability("Loan A", fields.pop("as_of", DAY), balance, rate,
                     fields.pop("entered_at", NOW), **fields)


def example(**fields) -> Liability:
    """The design's: $20,000 at 7%, 60 payments left."""
    return debt(20_000.0, 0.07, ends=date(2031, 1, 1), **fields)


# ---------------------------------------------------------------- the record
@pytest.mark.parametrize("fields, says", [
    ({"balance": -1.0}, "0 or more"),
    ({"balance": math.nan}, "0 or more"),
    ({"balance": None}, "needs its balance"),
    ({"rate": -0.01}, "from 0 to 500"),
    ({"rate": 5.01}, "from 0 to 500"),
    ({"rate": math.nan}, "from 0 to 500"),
    ({"compounds": "weekly"}, "monthly, daily or yearly"),
    ({"kind": "loan"}, "debt or margin"),
    ({"payment": 0.0}, "above 0"),
    ({"payment": 50.0, "ends": date(2027, 1, 1)}, "not both"),
    ({"ends": date(2026, 1, 1)}, "comes after"),
    ({"ends": date(2027, 1, 15)}, "first day"),
    ({"tax_saved": 1.0}, "under 100"),
    ({"worth": -5.0}, "0 dollars or more"),
    ({"as_of": NOW.date() + timedelta(days=1)}, "in the future"),
    ({"kind": MARGIN, "payment": 50.0}, "no payment"),
    ({"kind": MARGIN, "worth": 50.0}, "no payment"),
])
def test_a_record_refuses_what_cant_be(fields, says):
    with pytest.raises(LiabilityError, match=says):
        debt(**fields)


def test_a_margin_loan_may_leave_its_balance_to_the_file():
    assert debt(None, 0.08, kind=MARGIN).balance is None


@pytest.mark.parametrize("name, fine", [
    ("Loan A", True), ("2024 car loan", True), ("Card 123", True),
    ("Loan 12345", False), ("Card 4111", False), ("Card 4111 1111", False),
    ("20241 loan", False), ("", False), ("  ", False), (" Loan", False),
    ("x" * 61, False), ("Loan\nB", False)])
def test_a_name_that_may_hold_an_account_number_is_refused(name, fine):
    if fine:
        assert debt().changed(name=name).name == name
    else:
        with pytest.raises(LiabilityError) as refused:
            debt().changed(name=name)
        assert not name.strip() or name not in str(refused.value)


def test_nothing_printed_or_raised_holds_a_name_or_a_figure(caplog):
    """The secret figures below never appear in a repr, an error or a log
    line, traceback included."""
    secret = debt(43_217.89, 0.0637, payment=987.65, worth=54_321.09, debt=3, id=7)
    said = [repr(secret), str(secret), f"{secret}", repr([secret])]
    owed = standing(secret, NOW.date())
    said += [repr(x) for x in (owed, pay_down(secret, owed, 4_321.0, 0.04), payoff(secret, owed),
                               next(walk(secret, owed.balance, 0)), NetWorth(76_543.0, 43_217.89))]
    with caplog.at_level(logging.DEBUG):
        for bad in (lambda: dollars("43,217.8x"), lambda: percent("6.37pc"),
                    lambda: day("43217-89"), lambda: month("43217"),
                    lambda: secret.changed(balance=-43_217.89),
                    lambda: secret.changed(name="Loan A 43217"),
                    lambda: pay_down(secret, owed, 43_217_890.0, 0.04)):
            try:
                bad()
            except LiabilityError as exc:
                logging.getLogger("quant_hub").exception("a debt was refused")
                said += [str(exc), traceback.format_exc()]
            else:
                pytest.fail("it was accepted")
    # A traceback quotes this file's own lines, so look at what was said only.
    lines = [line for text in [*said, caplog.text] for line in text.splitlines()
             if "Error" in line or "Liability(" in line or "object at" in line]
    assert lines
    for line in lines:
        assert "Loan A" not in line
        for figure in ("43217", "43,217", "6.37", "0637", "987", "54321", "4321", "76543"):
            assert figure not in line


def test_the_readers():
    assert dollars("$1,234.56") == 1234.56 and dollars(" 20000 ") == 20000.0
    assert percent("7%") == pytest.approx(0.07) and percent("6.5") == pytest.approx(0.065)
    assert day("2026-12-01") == date(2026, 12, 1) and month(" 2031-12 ") == date(2031, 12, 1)
    for reader, bad in ((dollars, "12,34"), (dollars, "-5"), (dollars, "nan"), (dollars, ""),
                        (dollars, "1e5"), (percent, "seven"), (day, "12/01/2026"),
                        (month, "2031-13"), (month, "2031-12-01")):
        with pytest.raises(LiabilityError):
            reader(bad)


# --------------------------------------------------------------------- rates
def test_a_rate_compounds_as_the_lender_says():
    assert month_rate(0.12, MONTHLY) == pytest.approx(0.01)
    assert year_rate(0.07, MONTHLY) == pytest.approx(0.0722901, abs=1e-7)
    assert year_rate(0.07, DAILY) == pytest.approx(0.0725010, abs=1e-7)
    assert year_rate(0.07, YEARLY) == pytest.approx(0.07)
    for compounds in (MONTHLY, DAILY, YEARLY):
        assert (1 + month_rate(0.07, compounds))**12 == pytest.approx(1 + year_rate(0.07, compounds))
        assert month_rate(0.0, compounds) == year_rate(0.0, compounds) == 0.0


def test_the_tax_interest_saves_comes_off_the_rate():
    assert full_rate(example()) == pytest.approx(0.0722901, abs=1e-7)
    assert full_rate(example(tax_saved=0.22)) == pytest.approx(0.0559873, abs=1e-7)


# -------------------------------------------------------------- month by month
def test_a_loan_worked_by_hand():
    """$1,000 at 1% a month, $400 a month:
    10.00 → 610.00 left; 6.10 → 216.10; 2.161 → a last payment of 218.261."""
    loan = debt(payment=400.0)
    months = list(walk(loan, 1_000.0, 0))
    assert [m.interest for m in months] == pytest.approx([10.0, 6.1, 2.161])
    assert [m.paid for m in months] == pytest.approx([400.0, 400.0, 218.261])
    assert [m.balance for m in months] == pytest.approx([610.0, 216.1, 0.0])
    end = payoff(loan, standing(loan, DAY))
    assert (end.months, end.day) == (3, date(2026, 4, 15))
    assert end.interest == pytest.approx(18.261) and end.last == pytest.approx(218.261)


def test_a_loan_with_no_interest():
    loan = debt(1_200.0, 0.0, ends=date(2027, 1, 1))
    assert monthly_payment(loan) == pytest.approx(100.0)
    end = payoff(loan, standing(loan, DAY))
    assert (end.months, end.interest, end.last) == (12, 0.0, pytest.approx(100.0))
    # and paying it down earns nothing, while the $100s freed earn cash's rate
    paid = pay_down(loan, standing(loan, DAY), 300.0, 0.0)
    assert paid.gain == pytest.approx(0.0) and paid.freed == pytest.approx(300.0)
    assert (paid.as_is.months, paid.after.months) == (12, 9)


@pytest.mark.parametrize("payment", [10.0, 5.0])
def test_a_payment_too_small_never_clears_it(payment):
    """1% of $1,000 is $10: paying that leaves $1,000, and $5 leaves more."""
    loan = debt(payment=payment)
    assert payoff(loan, standing(loan, DAY)) is None
    first, second = islice(walk(loan, 1_000.0, 0), 2)
    assert first.balance == pytest.approx(1_010.0 - payment)
    assert second.balance == pytest.approx(first.balance * 1.01 - payment)
    # what a dollar paid down earns doesn't depend on the payment
    assert pay_down(loan, standing(loan, DAY), 100.0, 0.0).rate == pytest.approx(1.01**12 - 1)


@pytest.mark.parametrize("compounds", [MONTHLY, DAILY, YEARLY])
def test_the_highest_rate_and_a_hopeless_payment_still_have_an_answer(compounds):
    loan = debt(1e6, 5.0, payment=1.0, compounds=compounds)
    assert payoff(loan, standing(loan, DAY)) is None


def test_the_designs_example():
    loan = example()
    assert monthly_payment(loan) == pytest.approx(396.02397, abs=1e-5)
    owed = standing(loan, DAY)
    end = payoff(loan, owed)
    assert (end.months, end.day) == (60, date(2031, 1, 15))
    assert end.interest == pytest.approx(3_761.44, abs=0.01)
    assert interest_ahead(loan, owed) == pytest.approx(1_290.33, abs=0.01)
    after = payoff(loan, owed, less=5_000.0)
    assert after.months == 43
    assert after.interest == pytest.approx(1_999.88, abs=0.01)
    assert after.last == pytest.approx(366.87, abs=0.01)
    assert end.interest - after.interest == pytest.approx(1_761.56, abs=0.01)


def test_the_saved_payments_are_worth_what_was_paid_at_the_loans_rate():
    loan, i = example(), 0.07 / 12
    kept = [m.paid for m in walk(loan, 20_000.0, 0)]
    paid = [m.paid for m in walk(loan, 15_000.0, 0)]
    saved = np.array(kept) - np.array(paid + [0.0] * (len(kept) - len(paid)))
    assert np.flatnonzero(saved > 1e-6)[0] == 42                 # month 43
    assert sum(s / (1 + i)**(k + 1) for k, s in enumerate(saved)) == pytest.approx(5_000.0, abs=0.01)


def test_a_payment_typed_to_the_cent_ends_when_the_loan_does():
    """$396.02 leaves $0.28 after 60 payments, under the $0.36 rounding can
    explain, so there's no 61st."""
    exact, typed = example(), debt(20_000.0, 0.07, payment=396.02)
    one, two = (payoff(x, standing(x, DAY)) for x in (exact, typed))
    assert (one.months, two.months) == (60, 60)
    assert two.last == pytest.approx(396.31, abs=0.01)
    assert two.interest == pytest.approx(one.interest, abs=0.06)


def test_a_balance_is_carried_forward_and_says_so():
    loan = example(entered_at=datetime(2027, 1, 20))
    typed = standing(loan, date(2026, 2, 14))
    assert (typed.balance, typed.estimated, typed.months, typed.days) == (20_000.0, False, 0, 30)
    owed = standing(loan, date(2027, 1, 15))
    assert owed.balance == pytest.approx(16_538.04, abs=0.01)
    assert (owed.estimated, owed.as_of, owed.months) == (True, DAY, 12)
    assert standing(loan, date(2027, 1, 14)).months == 11
    assert not owed.stale
    # what's left ends the same day, whether it's carried forward or not
    assert payoff(loan, owed).day == payoff(loan, standing(loan, DAY)).day
    assert standing(loan, date(2035, 1, 1)).balance == 0.0       # over on its own schedule
    with pytest.raises(LiabilityError, match="before"):
        standing(loan, DAY - timedelta(days=1))


def test_a_balance_without_a_payment_stays_as_typed_and_ages():
    card = debt(3_000.0, 0.24)
    owed = standing(card, DAY + timedelta(days=35))
    assert (owed.balance, owed.estimated, owed.stale) == (3_000.0, False, False)
    assert standing(card, DAY + timedelta(days=36)).stale
    assert payoff(card, owed) is None and monthly_payment(card) is None
    # as if nothing were paid: 2% a month for a year
    assert interest_ahead(card, owed) == pytest.approx(3_000.0 * (1.02**12 - 1))


def test_months_end_on_the_months_last_day_when_its_short():
    loan = debt(as_of=date(2026, 1, 31), entered_at=datetime(2026, 2, 1), payment=100.0)
    assert [payment_day(loan, k) for k in (1, 2, 3)] == [
        date(2026, 2, 28), date(2026, 3, 31), date(2026, 4, 30)]
    assert standing(loan, date(2026, 2, 28)).months == 1


def test_no_interest_until_a_day():
    """$1,000 at 1% a month, free until March 1: a whole free month, then 14
    of 28 days (February 15 to March 1), then full months."""
    loan = debt(interest_from=date(2026, 3, 1), payment=100.0)
    one, two, three = islice(walk(loan, 1_000.0, 0), 3)
    assert (one.interest, one.balance) == (0.0, 900.0)
    assert two.interest == pytest.approx(900.0 * (1.01**0.5 - 1))
    assert three.interest == pytest.approx(two.balance * 0.01)
    assert next_year_rate(loan, DAY) == pytest.approx(1.01**10.5 - 1)
    assert full_rate(loan) == pytest.approx(1.01**12 - 1)
    # The payment its last month implies clears it with the free months in.
    ends = debt(interest_from=date(2026, 3, 1), ends=date(2026, 7, 1))
    months = list(walk(ends, 1_000.0, 0))
    assert len(months) == 6 and months[-1].paid == pytest.approx(months[0].paid)
    assert next_year_rate(debt(), DAY) == pytest.approx(1.01**12 - 1)


# ------------------------------------------------------------ paying it down
def test_a_year_on_the_designs_example():
    paid = pay_down(example(), standing(example(), DAY), 5_000.0, 0.04)
    assert paid.gain == pytest.approx(361.45, abs=0.005) and paid.freed == pytest.approx(0.0)
    assert paid.rate == pytest.approx(year_rate(0.07, MONTHLY))
    assert (paid.as_is.months, paid.after.months) == (60, 43)
    taxed = example(tax_saved=0.22)
    assert pay_down(taxed, standing(taxed, DAY), 5_000.0, 0.04).rate == pytest.approx(
        full_rate(taxed))


def test_payments_freed_inside_the_year_earn_cashs_rate():
    """The hand loan, with $500 paid: 5.00 → 105.00 left; 1.05 → a last
    payment of 106.05. So 293.95 is freed in month 2 and 218.261 in month 3."""
    loan = debt(payment=400.0)
    owed = standing(loan, DAY)
    idle = pay_down(loan, owed, 500.0, 0.0)
    assert idle.freed == pytest.approx(293.95 + 218.261)
    assert idle.gain == pytest.approx(12.211)                    # the interest saved: 18.261 − 6.05
    c = 1.01**12 - 1                                             # cash earning the loan's own rate
    assert pay_down(loan, owed, 500.0, c).gain == pytest.approx(500.0 * c)
    some = pay_down(loan, owed, 500.0, 0.04)
    assert some.gain == pytest.approx(293.95 * 1.04**(10 / 12) + 218.261 * 1.04**(9 / 12) - 500.0)
    # clearing it today frees all three payments
    cleared = pay_down(loan, owed, 1_000.0, 0.0)
    assert cleared.gain == pytest.approx(18.261) and cleared.after is None


def test_paying_down_a_debt_with_no_payment_earns_its_rate():
    card = debt(3_000.0, 0.24)
    paid = pay_down(card, standing(card, DAY), 3_000.0, 0.04)
    assert paid.rate == pytest.approx(1.02**12 - 1) and paid.as_is is paid.after is None


def test_a_payment_that_makes_no_sense_is_refused():
    loan = example()
    owed = standing(loan, DAY)
    for amount in (0.0, -1.0, math.nan, 20_000.01):
        with pytest.raises(LiabilityError):
            pay_down(loan, owed, amount, 0.04)
    with pytest.raises(LiabilityError):
        pay_down(loan, owed, 100.0, -1.0)


# -------------------------------------------------- what investing has to beat
def test_the_hurdles_of_the_designs_example():
    r = year_rate(0.07, MONTHLY)
    assert break_even(r) == r and break_even(r, 0.15) == pytest.approx(0.0850472, abs=1e-6)
    with pytest.raises(LiabilityError):
        break_even(r, 1.0)
    worth = NetWorth(60_000.0, 20_000.0)
    assert (worth.value, worth.leverage) == (40_000.0, 1.5)
    x = 5_000.0 / worth.value
    hurdle = growth_hurdle(r, worth.leverage - x, x, 0.16**2)
    assert math.log1p(r) == pytest.approx(0.0697966, abs=1e-6)
    assert hurdle == pytest.approx(math.log1p(r) + 0.5 * (1.5 + 1.375) * 0.16**2)
    assert hurdle == pytest.approx(0.1066, abs=5e-5)
    # both grow equally fast at it: 9.62% a year
    def grows(w):
        rho = math.log1p(r)
        return rho + w * (hurdle - rho) - 0.5 * w**2 * 0.16**2
    assert grows(1.5) == pytest.approx(grows(1.375)) == pytest.approx(0.0962, abs=5e-5)


def test_the_growth_hurdle_in_simulation():
    """With another asset, both choices' log growth is the same at the
    hurdle: 200,000 years of daily moves in antithetic pairs."""
    r, sigma, asset, corr = 0.0723, 0.16, 0.25, 0.6
    book, x, rho = 1.375, 0.125, math.log1p(r)
    kappa = corr * sigma * asset
    hurdle = growth_hurdle(r, book, x, asset**2, kappa)
    mu, days, rng = 0.10, 252, np.random.default_rng(5)
    z = rng.standard_normal((2, 100, days * 10))
    z = np.concatenate([z, -z], axis=1)
    b = mu / days + sigma / math.sqrt(days) * z[0]
    a = hurdle / days + asset / math.sqrt(days) * (corr * z[0] + math.sqrt(1 - corr**2) * z[1])
    paid = np.log1p(book * b + (1 - book) * rho / days)
    invested = np.log1p(book * b + x * a + (1 - book - x) * rho / days)
    gap = (invested - paid).sum(axis=1) / 10
    pairs = 0.5 * (gap[:100] + gap[100:])
    assert abs(pairs.mean()) < 4 * pairs.std(ddof=1) / 10 + 1e-5
    off = growth_hurdle(r, book, x, asset**2)                    # the wrong covariance shows
    assert abs(off - hurdle) * x > 10 * abs(pairs.mean())


def test_net_worth_and_when_leverage_means_nothing():
    assert NetWorth(60_000.0, 20_000.0, 15_000.0).value == 55_000.0
    assert NetWorth(20_000.0, 20_000.0).leverage is None
    assert NetWorth(10_000.0, 20_000.0).leverage is None
    assert NetWorth(0.0, 0.0).leverage is None


def test_a_borrowing_books_returns_are_put_back_on_what_it_holds():
    """$10,000 held on $8,000 of your own: 5% of your money is $400, 4% of
    what's held."""
    assert per_dollar_held((-0.10, 0.05), 8_000.0, 2_000.0) == pytest.approx((-0.08, 0.04))
    assert per_dollar_held((0.05,), 8_000.0, 0.0) == (0.05,)
    with pytest.raises(LiabilityError):
        per_dollar_held((0.05,), -1.0, 2_000.0)


# ------------------------------------------------------------------ the chance
@pytest.mark.parametrize("mean, vol", [(0.0, 0.16), (0.07, 0.16), (-0.05, 0.4)])
def test_the_chance_is_exact_on_a_normal_voice(mean, vol):
    law = NormalDist(mean, vol)
    claims = [math.expm1(law.inv_cdf(level)) for level in LEVELS]
    for level in (0.06, 0.1, 0.25, 0.4, 0.5, 0.67, 0.75, 0.9, 0.94):
        at = math.expm1(law.inv_cdf(level))
        assert chance_below(claims, at).value == pytest.approx(level, abs=1e-9)
        assert chance_below(claims, at).edge == ""


def test_the_designs_67_percent_and_the_edges():
    law = NormalDist(0.0, 0.16)
    claims = [math.expm1(law.inv_cdf(level)) for level in LEVELS]
    assert chance_below(claims, year_rate(0.07, MONTHLY)).text == "67%"
    assert chance_below(claims, -0.5) == Chance(0.05, "under")
    assert chance_below(claims, -0.5).text == "under 5%"
    assert chance_below(claims, 1.0).text == "over 95%"
    assert chance_below(claims, claims[-1]).value == 0.95
    assert chance_below(claims, claims[0]).value == pytest.approx(0.05)
    flat = (-0.1, 0.0, 0.0, 0.0, 0.1)                            # equal quantiles don't divide by 0
    assert chance_below(flat, 0.0).value == pytest.approx(0.75)
    for bad in ((-1.0, 0.0, 0.1, 0.2, 0.3), (0.0, 0.1)):
        with pytest.raises(LiabilityError):
            chance_below(bad, 0.05)
