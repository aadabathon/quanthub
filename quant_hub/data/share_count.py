"""Which cover-page share count can be used on a day (D208).

A 10-K's or 10-Q's cover gives the company's shares outstanding, which the
SEC's data has as ``dei:EntityCommonStockSharesOutstanding``. A price times it
is a market cap, and a holding over it is a share of the company. Two things
make the newest one stored the wrong number:

- **It can be years old.** A company with several classes of shares gives a
  count for each, and the SEC's companyfacts leaves those out. Its newest
  count there is from before it did so, often 2009 to 2011, when these tags
  were new. BRK.B's is from 2011-04-29: 941,481, the class A shares alone.
- **It can be of another share.** A foreign company's 20-F counts ordinary
  shares. What trades here is often an ADR, which can hold several.

So a count is used only within ``COVER_AGE`` of the day, and never from a 20-F.

**Assumed:** a company that counts its shares once does so on every 10-Q, so
its newest count is at most about 150 days old: from one in October, say, to
the 10-K due by March. ``COVER_AGE`` allows 200. A count that old misses the
shares issued and bought back since, usually a percent or two. A company that
files once a year on a 40-F has no count for the part of its year past 200
days.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, timedelta

from quant_hub.data.fundamentals import Fact

COVER_AGE = timedelta(days=200)
NOT_STORED = "no cover-page share count stored"
ORDINARY = ("its 20-F counts ordinary shares, and what trades here may be an ADR that holds "
            "several")


def counts_ordinary(fact: Fact) -> bool:
    """Whether the fact is from a 20-F, so in ordinary shares."""
    return fact.form.startswith("20-F")


def cover_count(cover: Iterable[Fact], day: date) -> tuple[Fact | None, str]:
    """The newest cover-page count (the latest filed for its date) when it can
    be used on ``day``, else None and why. One dated after ``day`` is used:
    leave those out first when it matters."""
    counts = [f for f in cover if f.unit == "shares" and f.value > 0]
    if not counts:
        return None, NOT_STORED
    newest = max(counts, key=lambda f: (f.end, f.filed))
    if counts_ordinary(newest):
        return None, ORDINARY
    if day - date.fromisoformat(newest.end) > COVER_AGE:
        return None, (f"the newest cover-page share count stored is from {newest.end}, too old "
                      f"to use on {day} (a fetch may bring a newer one, but the SEC's data has "
                      "none from a company that counts each class of its shares)")
    return newest, ""
