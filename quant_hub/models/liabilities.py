r"""What paying a debt down earns, and what investing has to beat (D191;
``docs/liabilities-design.md``).

A debt is a riskless asset held short, so its rate is what a dollar paid
down earns. This module carries a loan forward, prices a prepayment over the
next year, and sets it beside the two things that dollar could do instead:
stay in cash, or stay invested. It never says which to do.

Interest a month
----------------
A lender states an annual rate :math:`a` compounded :math:`m` times a year,
so a dollar owed for a year grows to :math:`(1 + a/m)^m`, and a month's
share of that growth is

.. math::  i = (1 + a/m)^{m/12} - 1, \qquad  r = (1 + i)^{12} - 1
           = (1 + a/m)^m - 1.

For a monthly loan :math:`i = a/12`. At 7%, :math:`r` is 7.229% monthly and
7.250% daily.

**No interest until a day.** A month in which only the share :math:`f` of
its days carries interest adds :math:`i_k = (1 + i)^f - 1`: nothing before
the day, :math:`i` after it.

**After tax.** If each dollar of interest cuts your tax by :math:`d`, the
debt costs you :math:`a(1 - d)`, and every use of :math:`i` in the comparison
below uses that rate. It amounts to putting what the interest saves you in
tax onto the loan. At 22%, 7.229% becomes 5.599%.

The loan, month by month
------------------------
Payments fall one month apart from the day the balance was right. With
:math:`P` paid at the end of month :math:`k`,

.. math::  B_k = B_{k-1}(1 + i_k) - P_k, \qquad
           P_k = \min\{P,\; B_{k-1}(1 + i_k)\},

so the last payment is whatever is left. Three things follow:

- **The payment from the last month.** The balance is what the payments are
  worth at the loan's own rate, so :math:`n` of them are each
  :math:`P = B \,/ \sum_{k=1}^{n} \prod_{j \le k} (1 + i_j)^{-1}`. With no
  interest that's :math:`B/n`.
- **A payment too small.** When :math:`P \le i B` the balance doesn't fall,
  and never will. ``payoff`` is then None. So is a loan over 100 years.
- **The last cents.** A payment is rounded to the cent, so after :math:`k`
  of them a true schedule can be off by up to
  :math:`\tfrac12¢ \times ((1+i)^k - 1)/i`. A balance that small, and under
  one payment, is rounding: it joins the payment before it. Without this, a
  60-month loan would show a 61st payment of a few cents.

**The estimate.** Between two typed balances, the balance on a day is
:math:`B_k` for the :math:`k` whole months since. It's marked an estimate
and carries the day it's from (``Standing``). A debt without a payment can't
be carried forward, so it stays as typed.

What paying down earns
----------------------
Take the loan twice, one owing :math:`X` less, both with payment :math:`P`.
While both still owe, the payments cancel, and the gap
:math:`A_k = B_k - B'_k` grows by the loan's own rate:

.. math::  A_k = A_{k-1}(1 + i_k), \qquad A_0 = X
           \;\Rightarrow\; A_{12} = X(1 + r).

So the year's gain is :math:`X r`, whatever the payment. No market outcome
enters it: it's certain for as long as you'd have carried the debt.

**When the smaller loan ends first,** payments :math:`F_k = P_k - P'_k` are
freed. Each is yours from then on, and earns cash's rate :math:`c` (a
year's effective rate) for the rest of the year:

.. math::  \text{gain} = A_{12} + \sum_{k=1}^{12} F_k\,(1 + c)^{(12-k)/12} - X,
           \qquad  A_k = A_{k-1}(1 + i_k) - F_k.

With no freed payment that's :math:`X r` again. ``pay_down`` computes this.
The same :math:`X` in cash gains :math:`X c`.

**The interest saved over the loan's life isn't the return.** Paying
$5,000 off a 20,000-dollar, 60-month loan at 7% saves $1,762, all of it in
the last 18 months. Those saved payments are worth exactly $5,000 today at
7%, which a test checks.

What investing has to beat
--------------------------
**In the year.** With tax at :math:`t` on what's earned, investing
:math:`X` beats paying down when its return is above
:math:`R^* = (\text{gain}/X)/(1 - t)`: 7.229%, or 8.505% at 15%.

**With the risk counted.** Let :math:`V` be the book, :math:`N` your net
worth and :math:`\rho = \ln(1 + R^*)` the debt's rate, continuously
compounded. The book is :math:`w = V/N` times your own money, and what you
owe carries :math:`\rho`, so net worth's expected log growth is Kelly's
(1956) and Merton's (1969) with the debt's rate in place of cash's:

.. math::  g(w) = \rho + w(\mu - \rho) - \tfrac12 w^2 \sigma^2.

Paying :math:`X` out of the book leaves net worth unchanged today and moves
:math:`w` to :math:`w' = (V - X)/N`. Set :math:`x = X/N`. Now put the
:math:`X` in an asset of volatility :math:`\sigma_a` and covariance
:math:`\kappa` with the book, instead of on the debt:

.. math::  g = \rho + w'(\mu - \rho) + x(\mu_a - \rho)
             - \tfrac12\bigl(w'^2\sigma^2 + 2w'x\kappa + x^2\sigma_a^2\bigr).

It grows as fast as paying down, :math:`g(w')`, when

.. math::  \mu_a^* = \rho + w'\kappa + \tfrac12 x \sigma_a^2.

For the book itself, :math:`\kappa = \sigma_a^2 = \sigma^2`, and this is
:math:`\rho + \tfrac12(w + w')\sigma^2`: 10.66% on a $60,000 book with a
$20,000 debt at 16% volatility. Both hurdles are in Sizing's unit, 252 times
the mean daily return, where 7.229% a year reads as 6.98%.

- **It assumes** the borrowing and the holdings stay in proportion through
  the year, a constant volatility, and no tax relief on a loss (so
  :math:`\sigma` isn't scaled by :math:`1 - t`).
- **With** :math:`N \le 0` leverage means nothing, and neither figure is
  given.

The chance of falling short
---------------------------
A voice claims a year's return as five quantiles :math:`q_j` at levels
:math:`\tau_j` (``data/desk.py``). They're joined by straight lines in
:math:`(\ln(1 + q), \Phi^{-1}(\tau))`, and the chance of ending below
:math:`R^*` is read off:

.. math::  p = \Phi\Bigl(z_j + \frac{\ln(1 + R^*) - \ln(1 + q_j)}
           {\ln(1 + q_{j+1}) - \ln(1 + q_j)}\,(z_{j+1} - z_j)\Bigr).

That's exact when the voice's law is lognormal. On overlapping years of
French's US market since 1926, at four mixes and six hurdles, the worst
error was 2.4 points. Outside the five there's nothing to read, so it says
under 5% or over 95%.

What you're worth
-----------------
Net worth is the book, less what you owe, plus what the debts bought. The
book here is before any margin loan, whichever way your broker's file shows
one, so the loan comes off once (``services/liabilities.py`` has the rule).
A book that borrows also claims returns on its own money, not on what it
holds. ``per_dollar_held`` puts those back:
a dollar held returns :math:`V_0/(V_0 + M)` of what a dollar of equity
:math:`V_0` does, with :math:`M` the loan.
"""

from __future__ import annotations

import math
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import date
from itertools import islice
from statistics import NormalDist

from quant_hub.data.desk import LEVELS
from quant_hub.data.insiders import months_before
from quant_hub.data.liabilities import COMPOUNDS, Liability, LiabilityError

YEAR = 12                                      # months; the voices' longest claim is a year
LONGEST = 1200                                 # months: past 100 years it's "never"
HALF_CENT = 0.005
STALE_DAYS = 35                                # a balance with no payment, older than this
_NORMAL = NormalDist()
_Z = tuple(_NORMAL.inv_cdf(level) for level in LEVELS)


# ------------------------------------------------------------------ rates
def month_rate(rate: float, compounds: str) -> float:
    """:math:`i`, a month's interest on a dollar (module docstring)."""
    m = COMPOUNDS[compounds]
    return (1.0 + rate / m) ** (m / 12.0) - 1.0


def year_rate(rate: float, compounds: str) -> float:
    """:math:`r`, a year's interest on a dollar."""
    m = COMPOUNDS[compounds]
    return (1.0 + rate / m) ** m - 1.0


def full_rate(debt: Liability) -> float:
    """What paying ``debt`` down earns a year, after the tax its interest
    saves, once it carries interest."""
    return year_rate(debt.rate * (1.0 - debt.tax_saved), debt.compounds)


def next_year_rate(debt: Liability, on: date) -> float:
    """The same over the 12 months from ``on``: less than ``full_rate``
    while no interest runs."""
    first = months_since(debt, on) + 1
    return math.prod(1.0 + _rate(debt, k, after_tax=True)
                     for k in range(first, first + YEAR)) - 1.0


def _rate(debt: Liability, k: int, after_tax: bool = False) -> float:
    """:math:`i_k`, month ``k``'s interest on a dollar."""
    rate = debt.rate * (1.0 - debt.tax_saved) if after_tax else debt.rate
    i = month_rate(rate, debt.compounds)
    if debt.interest_from is None:
        return i
    start, end = payment_day(debt, k - 1), payment_day(debt, k)
    share = (end - max(start, debt.interest_from)).days / (end - start).days
    return (1.0 + i) ** min(1.0, max(0.0, share)) - 1.0


# ------------------------------------------------------ month by month
def payment_day(debt: Liability, k: int) -> date:
    """The end of month ``k``: ``k`` months after the balance's day."""
    return months_before(debt.as_of, -k)


def months_since(debt: Liability, on: date) -> int:
    """How many whole months ``on`` is past the balance's day."""
    if on < debt.as_of:
        raise LiabilityError("that day is before the balance's")
    k = (on.year - debt.as_of.year) * 12 + on.month - debt.as_of.month
    return k if payment_day(debt, k) <= on else k - 1


def monthly_payment(debt: Liability) -> float | None:
    """The payment you gave, or the one your last month implies (module
    docstring); None without either."""
    if debt.payment is not None or debt.ends is None:
        return debt.payment
    n = (debt.ends.year - debt.as_of.year) * 12 + debt.ends.month - debt.as_of.month
    worth, discount = 0.0, 1.0
    for k in range(1, n + 1):
        discount /= 1.0 + _rate(debt, k)
        worth += discount
    return debt.balance / worth


@dataclass(frozen=True, repr=False)
class Month:
    """One month of a loan: what it added, what you paid, what's left."""

    k: int                         # months from the balance's day
    interest: float
    paid: float
    balance: float


def walk(debt: Liability, balance: float, after: int, *,
         after_tax: bool = False) -> Iterator[Month]:
    """The loan's months from ``balance`` owed ``after`` months in, until
    nothing is left: forever, if the payment never clears it."""
    payment = monthly_payment(debt) or 0.0
    i = month_rate(debt.rate, debt.compounds)
    k = after
    while balance > 0.0:
        k += 1
        interest = balance * _rate(debt, k, after_tax)
        owed = balance + interest
        paid = min(payment, owed)
        rounding = HALF_CENT * (((1.0 + i) ** k - 1.0) / i if i > 0.0 else k)
        if owed - paid <= min(rounding, payment):
            paid = owed                    # the last cents (module docstring)
        balance = owed - paid
        yield Month(k, interest, paid, balance)


@dataclass(frozen=True, repr=False)
class Standing:
    """What's owed on a day. ``estimated`` means it was carried forward from
    ``as_of`` by the payments, and any figure shown from it says so."""

    balance: float
    as_of: date
    estimated: bool
    months: int                    # whole months since as_of
    days: int                      # and days

    @property
    def stale(self) -> bool:
        """A balance only you can update, older than ``STALE_DAYS``."""
        return not self.estimated and self.days > STALE_DAYS


def standing(debt: Liability, on: date) -> Standing:
    """What ``debt`` owes on ``on`` (module docstring, The estimate)."""
    if debt.balance is None:
        raise LiabilityError("this margin loan has no balance typed")
    months, days = months_since(debt, on), (on - debt.as_of).days
    if months == 0 or monthly_payment(debt) is None:
        return Standing(debt.balance, debt.as_of, False, months, days)
    left = debt.balance
    for month in islice(walk(debt, debt.balance, 0), months):
        left = month.balance
    return Standing(left, debt.as_of, True, months, days)


@dataclass(frozen=True, repr=False)
class Payoff:
    """How a loan ends at its payment."""

    months: int                    # payments still to come
    day: date                      # the last one's
    interest: float                # still to pay
    last: float                    # the last payment


def payoff(debt: Liability, owed: Standing, less: float = 0.0) -> Payoff | None:
    """How ``debt`` ends from ``owed``, with ``less`` paid today. None when
    it doesn't: no payment, or one too small (module docstring)."""
    if monthly_payment(debt) is None or owed.balance - less <= 0.0:
        return None
    interest = 0.0
    for month in islice(walk(debt, owed.balance - less, owed.months), LONGEST):
        interest += month.interest
        if month.balance == 0.0:
            return Payoff(month.k - owed.months, payment_day(debt, month.k), interest, month.paid)
    return None


def interest_ahead(debt: Liability, owed: Standing, months: int = YEAR) -> float:
    """The interest the next ``months`` add, at the payment; without one,
    as if nothing were paid."""
    return sum(m.interest for m in islice(walk(debt, owed.balance, owed.months), months))


# ------------------------------------------------------------ the choice
@dataclass(frozen=True, repr=False)
class PayDown:
    """``amount`` paid off today against keeping the debt, a year on."""

    amount: float
    gain: float
    freed: float                   # payments no longer made inside the year
    as_is: Payoff | None           # how the loan ends if you don't
    after: Payoff | None           # and if you do; None too when it's cleared today

    @property
    def rate(self) -> float:
        """The year's gain on a dollar."""
        return self.gain / self.amount


def pay_down(debt: Liability, owed: Standing, amount: float, cash_rate: float) -> PayDown:
    """What paying ``amount`` today is worth after a year (module docstring,
    What paying down earns)."""
    if not (math.isfinite(amount) and amount > 0.0):
        raise LiabilityError("an amount to pay is dollars above 0")
    if amount > owed.balance:
        raise LiabilityError("that's more than this debt owes")
    if not cash_rate > -1.0:
        raise LiabilityError("cash's rate is a percent a year above -100")
    gap, freed, earned = amount, 0.0, 0.0
    kept = walk(debt, owed.balance, owed.months, after_tax=True)
    paid = walk(debt, owed.balance - amount, owed.months, after_tax=True)
    for step in range(1, YEAR + 1):
        k = owed.months + step
        payment = getattr(next(kept, None), "paid", 0.0) - getattr(next(paid, None), "paid", 0.0)
        gap = gap * (1.0 + _rate(debt, k, after_tax=True)) - payment
        freed += payment
        earned += payment * (1.0 + cash_rate) ** ((YEAR - step) / YEAR)
    return PayDown(amount, gap + earned - amount, freed, payoff(debt, owed),
                   payoff(debt, owed, less=amount))


def break_even(year_gain: float, tax: float = 0.0) -> float:
    """:math:`R^*`: the return whose gain after ``tax`` is ``year_gain`` a
    dollar."""
    if not 0.0 <= tax < 1.0:
        raise LiabilityError("the tax on what you earn is a percent from 0 to under 100")
    return year_gain / (1.0 - tax)


def growth_hurdle(threshold: float, book_after: float, added: float, variance: float,
                  covariance: float | None = None) -> float:
    r""":math:`\mu_a^*`, annual, 252 times a daily mean (module docstring).

    ``threshold`` is :math:`R^*`; ``book_after`` is :math:`w'` and ``added``
    :math:`x`, both over net worth. ``variance`` is the asset's a year, and
    ``covariance`` its with the book: left out, the asset is the book.
    """
    kappa = variance if covariance is None else covariance
    return math.log1p(threshold) + book_after * kappa + 0.5 * added * variance


@dataclass(frozen=True)
class Chance:
    """A chance read off five quantiles; ``edge`` is "under" or "over" when
    it lies outside them, and ``value`` is then the end one's level."""

    value: float
    edge: str = ""

    @property
    def text(self) -> str:
        return f"{self.edge} {self.value:.0%}".strip()


def chance_below(quantiles: Sequence[float], threshold: float) -> Chance:
    """A voice's chance of a return below ``threshold`` (module docstring)."""
    if len(quantiles) != len(LEVELS) or min(quantiles) <= -1.0 or threshold <= -1.0:
        raise LiabilityError(f"a year's claim is {len(LEVELS)} returns, each above -100%")
    at, claims = math.log1p(threshold), [math.log1p(q) for q in quantiles]
    if at < claims[0]:
        return Chance(LEVELS[0], "under")
    if at > claims[-1]:
        return Chance(LEVELS[-1], "over")
    for j, (low, high) in enumerate(zip(claims, claims[1:])):
        if low <= at < high:
            z = _Z[j] + (at - low) / (high - low) * (_Z[j + 1] - _Z[j])
            return Chance(_NORMAL.cdf(z))
    return Chance(LEVELS[-1])


# ------------------------------------------------------- what you're worth
def per_dollar_held(returns: Sequence[float], equity: float, loan: float) -> tuple[float, ...]:
    """A borrowing book's returns on its own money, as returns on what it
    holds (module docstring)."""
    if loan == 0.0:
        return tuple(returns)
    if not (equity > 0.0 and loan > 0.0):
        raise LiabilityError("a book that borrows has its own money, and a loan above 0")
    return tuple(r * equity / (equity + loan) for r in returns)


@dataclass(frozen=True, repr=False)
class NetWorth:
    """The book before any margin loan, what you owe (that loan included),
    and what the debts bought."""

    book: float
    owed: float
    bought: float = 0.0

    @property
    def value(self) -> float:
        return self.book + self.bought - self.owed

    @property
    def leverage(self) -> float | None:
        """The book over net worth; None when you owe as much as you own."""
        return self.book / self.value if self.value > 0.0 else None
