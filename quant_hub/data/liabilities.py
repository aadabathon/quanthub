"""What you owe, as you type it (D191; ``docs/liabilities-design.md``).

This module holds the one record a debt is kept as, and the readers that
turn typed text into it. The math is ``models/liabilities.py``, the table is
``storage/liabilities_store.py``, and ``services/liabilities.py`` puts them
beside your book.

One dated record
----------------
A ``Liability`` is everything you said about one debt on one day: its
balance and the day that was right, its rate, and what's optional. A new
balance is a new record, with the same ``debt`` number. Nothing is edited,
so what you knew on any day can be read back.

There are two kinds:

- **A debt** (``DEBT``): a loan, a card, a mortgage. It has a balance.
- **Your broker's margin loan** (``MARGIN``): its balance may be left out,
  because the broker's file or your imported history may tell it. Its rate
  never comes from either, so you type that.

Units
-----
- Money is dollars. A rate is a fraction a year as the lender states it:
  7% is 0.07, before any compounding.
- ``tax_saved`` is what your tax falls by per dollar of interest, 0 to 1.
- ``ends`` is the month of the last payment, as its first day. You give
  either it or ``payment``, since each gives the other.

Nothing here tells a name or a figure
-------------------------------------
Debts are the most private thing Quant Hub stores, and an exception can end
up in a log. So:

- **A record prints as its number and its day only** (``__repr__``).
- **No error quotes what you typed.** Each says what's wrong and what to
  type instead. The readers hide the error they came from, as Python's own
  quotes the text.
- **A name with four digits in a row is refused,** as it may hold an account
  number. A year on its own (1900 to 2099) is fine: "2024 car loan".
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, replace
from datetime import date, datetime

DEBT, MARGIN = "debt", "margin"
KINDS = (DEBT, MARGIN)
MONTHLY, DAILY, YEARLY = "monthly", "daily", "yearly"
#: How many times a year each way of compounding adds interest.
COMPOUNDS = {MONTHLY: 12, DAILY: 365, YEARLY: 1}

NAME_LONGEST = 60
RATE_HIGHEST = 10.0                            # 1,000% a year: anything above is a slip
_DIGITS = re.compile(r"\d{4,}")
_NUMBER = re.compile(r"^\d{1,3}(?:,\d{3})+(?:\.\d+)?$|^\d+(?:\.\d+)?$|^\.\d+$")


class LiabilityError(ValueError):
    """Something about a debt is wrong. Never says its name or a figure."""


@dataclass(frozen=True, repr=False)
class Liability:
    """One dated record of one debt (module docstring)."""

    name: str
    as_of: date                        # the day the balance was right
    balance: float | None              # None: a margin loan the file or history tells
    rate: float
    entered_at: datetime
    kind: str = DEBT
    compounds: str = MONTHLY
    variable: bool = False
    payment: float | None = None       # a month
    ends: date | None = None           # the last payment's month, its first day
    interest_from: date | None = None  # no interest until this day
    tax_saved: float = 0.0
    worth: float | None = None         # what the debt bought is worth today
    debt: int | None = None            # which debt; None until it's stored
    id: int | None = None              # this record

    def __post_init__(self) -> None:
        check_name(self.name)
        if self.kind not in KINDS:
            raise LiabilityError("a debt's kind is debt or margin")
        if self.compounds not in COMPOUNDS:
            raise LiabilityError("interest compounds monthly, daily or yearly")
        if self.balance is None:
            if self.kind != MARGIN:
                raise LiabilityError("a debt needs its balance")
        elif not (math.isfinite(self.balance) and self.balance >= 0.0):
            raise LiabilityError("a balance is dollars owed, 0 or more")
        if not 0.0 <= self.rate <= RATE_HIGHEST:
            raise LiabilityError("a rate is a percent a year from 0 to 1,000")
        if not 0.0 <= self.tax_saved < 1.0:
            raise LiabilityError("the tax saved on interest is a percent from 0 to under 100")
        if self.as_of > self.entered_at.date():
            raise LiabilityError("the balance's day can't be in the future")
        if self.payment is not None and not (math.isfinite(self.payment) and self.payment > 0.0):
            raise LiabilityError("a monthly payment is dollars above 0; leave it out if there's none")
        if self.payment is not None and self.ends is not None:
            raise LiabilityError("give the monthly payment or the last one's month, not both: "
                                 "either gives the other")
        if self.ends is not None:
            if self.ends.day != 1:
                raise LiabilityError("the last payment's month is kept as its first day")
            if self.ends <= self.as_of.replace(day=1):
                raise LiabilityError("the last payment's month comes after the balance's")
        if self.worth is not None and not (math.isfinite(self.worth) and self.worth >= 0.0):
            raise LiabilityError("what it bought is worth 0 dollars or more")
        if self.kind == MARGIN and any(x is not None for x in (
                self.payment, self.ends, self.interest_from, self.worth)):
            raise LiabilityError("a margin loan has a rate, and a balance if nothing else tells "
                                 "it: no payment, date or worth")

    def __repr__(self) -> str:
        return f"Liability(debt {self.debt}, as of {self.as_of})"

    @property
    def paid_off(self) -> bool:
        """A typed balance of nothing: the debt is over."""
        return self.balance == 0.0

    def changed(self, **fields) -> Liability:
        """The same debt with ``fields`` replaced, checked again."""
        return replace(self, **fields)


def check_name(name: str) -> None:
    """Refuse an empty or long name, and one that may hold an account number
    (module docstring)."""
    if not name.strip() or name != name.strip():
        raise LiabilityError("a debt needs a name, in your own words")
    if len(name) > NAME_LONGEST or not name.isprintable():
        raise LiabilityError(f"a name is one line of up to {NAME_LONGEST} characters")
    for found in _DIGITS.findall(name):
        if not (len(found) == 4 and 1900 <= int(found) <= 2099):
            raise LiabilityError("a name can't have four digits in a row, a year aside: "
                                 "leave account numbers out")


# ----------------------------------------------------------- typed text
def dollars(text: str) -> float:
    """Dollars from "1234.56", "$1,234.56" and the like."""
    return _number(text.strip().removeprefix("$"), "dollars, like 1234.56")


def percent(text: str) -> float:
    """A fraction from a typed percent: "7" and "7%" are 0.07."""
    return _number(text.strip().removesuffix("%"), "a percent, like 6.5") / 100.0


def _number(text: str, wanted: str) -> float:
    if not _NUMBER.match(text.strip()):
        raise LiabilityError(f"that isn't {wanted}")
    return float(text.replace(",", ""))


def day(text: str) -> date:
    """A day from "2026-12-01"."""
    try:
        return date.fromisoformat(text.strip())
    except ValueError:
        raise LiabilityError("that isn't a day: type it like 2026-12-01") from None


def month(text: str) -> date:
    """A month's first day from "2031-12"."""
    try:
        return datetime.strptime(text.strip(), "%Y-%m").date()
    except ValueError:
        raise LiabilityError("that isn't a month: type it like 2031-12") from None
