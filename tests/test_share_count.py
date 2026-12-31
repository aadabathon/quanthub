"""Which cover-page share count can be used on a day (D208)."""

from __future__ import annotations

from datetime import date, timedelta

from quant_hub.data.fundamentals import Fact
from quant_hub.data.share_count import COVER_AGE, NOT_STORED, ORDINARY, cover_count

DAY = date(2026, 12, 30)


def count(end, value, form="10-Q", filed=None):
    return Fact("dei", "EntityCommonStockSharesOutstanding", "shares", None, str(end), value,
                2026, "Q3", form, filed or str(end), f"{form}-{filed or end}")


def test_a_recent_count_is_used_and_the_newest_wins():
    """MSFT's shape: one count a quarter, the newest two months old."""
    counts = [count("2026-10-22", 7.43e9), count("2026-07-23", 7.42e9, "10-K")]
    assert cover_count(counts, DAY) == (counts[0], "")
    ahead = count("2027-01-21", 7.44e9)                 # a count from after the day serves
    assert cover_count([*counts, ahead], DAY) == (ahead, "")


def test_a_count_from_years_ago_isnt():
    """BRK.B's shape: its newest is class A's alone, from before it counted by class."""
    used, why = cover_count([count("2011-04-29", 941_481), count("2011-02-15", 940_000)], DAY)
    assert used is None
    assert "from 2011-04-29, too old to use on 2026-12-30" in why
    assert "counts each class of its shares" in why


def test_the_limit_is_200_days():
    limit = DAY - COVER_AGE
    assert COVER_AGE == timedelta(days=200)
    assert cover_count([count(limit, 1e9)], DAY)[0].value == 1e9
    assert cover_count([count(limit - timedelta(days=1), 1e9)], DAY)[0] is None


def test_a_20_fs_count_is_of_ordinary_shares():
    for form in ("20-F", "20-F/A"):
        assert cover_count([count("2026-12-01", 1e9, form)], DAY) == (None, ORDINARY)
    # A company that has moved to the 10-K counts what trades here.
    moved = [count("2025-12-31", 1e9, "20-F"), count("2026-10-20", 2e9)]
    assert cover_count(moved, DAY)[0].value == 2e9


def test_an_amended_filings_count_for_the_same_date_wins():
    first = count("2026-10-22", 1e9, "10-K", "2026-10-30")
    amended = count("2026-10-22", 1.1e9, "10-K/A", "2026-11-20")
    assert cover_count([amended, first], DAY)[0] is amended


def test_no_count_or_an_empty_one():
    assert cover_count([], DAY) == (None, NOT_STORED)
    assert cover_count([count("2026-10-22", 0.0)], DAY) == (None, NOT_STORED)
    older = count("2026-07-23", 1e9)
    assert cover_count([count("2026-10-22", 0.0), older], DAY) == (older, "")
