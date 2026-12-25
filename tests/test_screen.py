"""The Screener's data (EQSa, D180): twelve months from frames, the check on a
year's net income, the ratios, the filters, the parts of a zip, and the two
fetches, on made-up frames and responses."""
import dataclasses
import io
import json
import urllib.error
import zipfile
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np
import pytest

from quant_hub.data import screen as S
from quant_hub.data.dividends import Figure
from quant_hub.data.fundamentals import Fact
from quant_hub.data.market_summary import (
    DayRow,
    FrameFact,
    MarketCap,
    Mover,
    TickerInfo,
)
from quant_hub.data.screen_export import explain, write_json
from quant_hub.data.statements import quarterly, trailing_twelve_months
from quant_hub.providers.sec_datasets import DataSetError, industries, listing, member
from quant_hub.providers.sec_edgar import (
    SecClient,
    SecError,
    SecNotFound,
    facts_from_concept,
)
from quant_hub.services.market_summary import NEW_YORK, MarketSummaryService
from quant_hub.services.not_stored import NotStoredError
from quant_hub.services.screener import ScreenerService, fatal
from quant_hub.storage.market_store import MarketStore

DAY = date(2026, 11, 27)
REV, NI, PL, OCF = S.REVENUE[0], S.NET_INCOME[0], S.NET_INCOME[1], S.CASH_FLOW[0]
EPS, SHARES = "EarningsPerShareDiluted", "WeightedAverageNumberOfDilutedSharesOutstanding"
MSFT, AAPL = 789019, 320193
YEAR = (date(2025, 1, 1), date(2025, 12, 31))
QUARTERS = [(date(2025, 1, 1), date(2025, 3, 31)), (date(2025, 4, 1), date(2025, 6, 30)),
            (date(2025, 7, 1), date(2025, 9, 30)), (date(2025, 10, 1), date(2025, 12, 31)),
            (date(2026, 1, 1), date(2026, 3, 31)), (date(2026, 4, 1), date(2026, 6, 30)),
            (date(2026, 7, 1), date(2026, 9, 30))]
VALUES = [10.0, 20.0, 30.0, 40.0, 11.0, 22.0, 33.0]           # 2025 adds to 100


def fact(span, value, accession="10-K", cik=1):
    return FrameFact(cik, span[1], value, accession, start=span[0])


def flow(*pairs):
    return S.Flow(fact(span, value) for span, value in pairs)


def figures_of(frames, own, day=DAY):
    return S.figures(frames, own, day)


def usual(k, fourth=False):
    """2025's year, its quarters (the fourth only if asked), and ``k`` since."""
    held = [(YEAR, 100.0)] + [(q, v) for i, (q, v) in enumerate(zip(QUARTERS, VALUES, strict=True))
                              if i < 3 or (i == 3 and fourth) or 4 <= i < 4 + k]
    return flow(*held), (QUARTERS[3 + k] if k else YEAR)[1]


# ------------------------------------------------------------ 1, the sum
@pytest.mark.parametrize("k, total", [(0, 100.0), (1, 101.0), (2, 103.0), (3, 106.0)])
def test_the_year_plus_the_quarters_since_less_the_year_agos(k, total):
    sums, end = usual(k)
    found = S.twelve_months(sums, end)
    assert found.value == total and found.through == end
    assert len(found.pieces) == 2 * k + 1
    # the plan's route: Q4 = FY - Q1 - Q2 - Q3, then four quarters
    fourth = 100.0 - sum(VALUES[:3])
    assert total == sum([*VALUES[:3], fourth, *VALUES[4:4 + k]][-4:])
    # and four reported quarters give it too, without the year
    whole, end = usual(k, fourth=True)
    four = S.twelve_months(S.Flow(f for f in whole.facts if f.days < 100), end)
    assert four.value == total and [sign for sign, _ in four.pieces] == [1] * 4


# --------------------------------------------------------- 2, the periods
def test_periods_match_by_date_not_by_a_frames_name():
    # a 53-week year ending June 28 against quarters of 13 weeks, a day or two off
    year = (date(2025, 6, 22), date(2026, 6, 28))
    ago = (date(2025, 6, 24), date(2025, 9, 21))
    since = (date(2026, 6, 29), date(2026, 9, 27))
    assert S.twelve_months(flow((year, 400.0), (ago, 90.0), (since, 95.0)),
                           since[1]).value == 405.0
    # a year ending June 30 and a quarter five days on don't join
    apart = (date(2026, 7, 6), date(2026, 10, 4))
    found = S.twelve_months(flow((year, 400.0), (ago, 90.0), (apart, 95.0)), apart[1])
    assert found.value is None and found.reason == S.NO_PIECE
    # the frame's name says nothing: two facts of one span are one
    twice = S.Flow([FrameFact(1, YEAR[1], 1.0, period="CY2025", start=YEAR[0]),
                    FrameFact(1, YEAR[1], 1.0, period="CY2024", start=YEAR[0])])
    assert len(twice.years) == 1


# -------------------------------------------------- 3, section 4.3's cases
def test_each_case_that_gives_no_value_says_why():
    stub = (date(2025, 10, 1), date(2025, 11, 30))
    found = S.twelve_months(flow((QUARTERS[2], 5.0), (stub, 1.0)), stub[1])
    assert (found.reason, found.note) == (S.ODD_PERIOD, "no year or quarter ends on 2025-11-30")
    new = S.twelve_months(flow((QUARTERS[5], 5.0), (QUARTERS[6], 6.0)), QUARTERS[6][1])
    assert (new.reason, new.note) == (S.NEW_FILER, "fewer than four quarters under this CIK")
    lacks = S.twelve_months(flow((YEAR, 100.0), (QUARTERS[0], 10.0), (QUARTERS[4], 11.0),
                                 (QUARTERS[5], 22.0)), QUARTERS[5][1])
    assert lacks.reason == S.NO_PIECE and "no quarter from about 2025-04-01" in lacks.note
    # the year under one tag and the quarters under another: never added
    old, new_tag = flow((YEAR, 100.0), (QUARTERS[0], 10.0)), flow((QUARTERS[4], 11.0))
    changed = S.first_tag({S.REVENUE[0]: old, S.REVENUE[1]: new_tag}, S.REVENUE,
                          QUARTERS[4][1], "revenue")
    assert (changed.value, changed.reason, changed.note) == (None, S.TAG_CHANGED,
                                                             "its revenue tag changed")
    none = S.first_tag({}, S.REVENUE, DAY, "revenue")
    assert (none.reason, none.note) == (S.NOT_TAGGED, "no revenue tagged")


def test_the_first_tag_with_every_piece_wins():
    whole, end = usual(1)
    half = flow((QUARTERS[4], 999.0))
    found = S.first_tag({S.REVENUE[0]: half, S.REVENUE[1]: whole}, S.REVENUE, end, "revenue")
    assert (found.value, found.concept) == (101.0, S.REVENUE[1])


# ---------------------------------------------------------- 4, net income
def test_whose_net_income_the_year_is():
    year = fact(YEAR, 100.0, "proxy")
    assert S.income_accepted(year, [fact(YEAR, 5.0, "proxy")], None, None)
    assert not S.income_accepted(year, [fact(YEAR, 5.0, "10-K")], None, None)
    assert S.income_accepted(year, [], 2.0, 50.0)                 # agrees with EPS
    assert not S.income_accepted(year, [], 2.0, 50_000.0)         # a thousand off
    assert S.income_accepted(fact(YEAR, -100.0, "p"), [], -2.0, 50.0)
    assert not S.income_accepted(fact(YEAR, 100.0, "p"), [], -2.0, 50.0)
    # EPS near zero: half a cent a share is its rounding
    assert S.income_accepted(fact(YEAR, 0.4, "p"), [], 0.0, 100.0)
    assert not S.income_accepted(fact(YEAR, 0.6, "p"), [], 0.0, 100.0)
    # the bound itself: 3% and half a cent
    assert S.income_accepted(fact(YEAR, 103.25, "p"), [], 2.0, 50.0)
    assert not S.income_accepted(fact(YEAR, 103.3, "p"), [], 2.0, 50.0)
    assert not S.income_accepted(year, [], None, 50.0)


def own_quarters(concept, scale=1.0):
    """The filer's own facts: 2025's year in the 10-K, each quarter in its 10-Q."""
    def filed(span, value, form, on):
        return Fact("us-gaap", concept, "USD", span[0].isoformat(), span[1].isoformat(),
                    value * scale, None, None, form, on, f"{form}-{on}")
    facts = [filed(YEAR, 100.0, "10-K", "2026-02-20"),
             filed(YEAR, 0.1, "DEF 14A", "2026-04-10")]
    for n, month in ((0, 5), (1, 8), (2, 11)):
        for quarter, first, years in ((n, 0, (2025, 2026)), (n + 4, 4, (2026,))):
            to_date = (QUARTERS[first][0], QUARTERS[quarter][1])
            for year in years:                    # filed, then again a year on
                on = f"{year}-{month:02}-01"
                facts += [filed(QUARTERS[quarter], VALUES[quarter], "10-Q", on),
                          filed(to_date, sum(VALUES[first:quarter + 1]), "10-Q", on)]
    return facts


def frames_of(concept, year=100.0, accession="10-K"):
    return [fact(YEAR, year, accession)] + [fact(QUARTERS[i], VALUES[i], f"q{i}")
                                            for i in (0, 1, 2, 4, 5, 6)]


def test_a_proxys_year_a_thousand_off_waits_for_the_companys_own_facts():
    facts = {NI: frames_of(NI, 0.1, "proxy"), REV: frames_of(REV), OCF: frames_of(OCF),
             EPS: [fact(YEAR, 2.0)], SHARES: [fact(YEAR, 50.0)]}
    found = figures_of(facts, {})
    assert found.net_income.reason == S.NEEDS_FETCH and found.unsettled == (NI,)
    assert found.revenue.value == 106.0
    settled = figures_of(facts, {NI: own_quarters(NI)})
    assert settled.net_income.value == pytest.approx(106.0)       # the proxy's isn't read
    assert settled.net_income.through == QUARTERS[6][1]
    # the proxy's equal figure is used, since it agrees with EPS
    equal = figures_of(facts | {NI: frames_of(NI, 100.0, "proxy")}, {})
    assert equal.net_income.value == 106.0 and equal.unsettled == ()
    # four reported quarters don't need the year at all
    whole = [fact(q, v) for q, v in zip(QUARTERS, VALUES, strict=True)]
    assert figures_of(facts | {NI: [fact(YEAR, 0.1, "proxy"), *whole]}, {}).net_income.value == 106.0


def test_profit_before_minorities_stands_in_and_says_so():
    found = figures_of({PL: frames_of(PL), OCF: frames_of(OCF)}, {}).net_income
    assert (found.value, found.concept, found.note) == (106.0, PL,
                                                        "includes noncontrolling interests")
    assert not found.check


def test_a_proxys_profit_before_minorities_vouches_for_nothing_eps_denies():
    """A proxy can tag both, a thousand off: P/E read 5,000 where 4.5 is right."""
    facts = {NI: frames_of(NI, 0.1, "proxy"), PL: frames_of(PL, 0.1, "proxy"),
             REV: frames_of(REV), OCF: frames_of(OCF)}
    eps = {EPS: [fact(YEAR, 2.0)], SHARES: [fact(YEAR, 50.0)]}
    found = figures_of(facts | eps, {}).net_income
    assert found.reason == S.NEEDS_FETCH
    # with no EPS to ask, it's the only witness there is
    assert figures_of(facts, {}).net_income.concept == NI
    # alone, it's used and marked, unless the annual report's own
    alone = {c: f for c, f in facts.items() if c != NI}
    assert figures_of(alone, {}).net_income.check
    assert not figures_of(alone | {PL: frames_of(PL)}, {}).net_income.check
    row = row_of(net_income=figures_of(alone, {}).net_income)
    assert "check P/E" in row.notes
    assert "filed apart from the annual report's cash flow" in row.values["pe"].note


# ------------------------------------------- 5, the recorded excerpt (D135)
@pytest.mark.parametrize("cik, line, tag, through", [
    (MSFT, "net_income", NI, "2017-03-31"),     # nine months into a restated year
    (MSFT, "net_income", NI, "2017-06-30"),
    (AAPL, "net_income", NI, "2009-09-26")])
def test_sums_from_frames_of_recorded_facts_equal_financials(cik, line, tag, through):
    doc = json.loads((Path(__file__).parent / "data" / "sec_facts_excerpt.json").read_text())
    facts = [Fact(f["taxonomy"], f["concept"], f["unit"], f["start"], f["end"], f["value"],
                  f["fiscal_year"], f["fiscal_period"], f["form"], f["filed"], f["accession"])
             for f in doc["facts"]
             if (f["cik"], f["concept"]) == (cik, tag) and f["end"] <= through]
    full = trailing_twelve_months(quarterly(facts, 4), line)
    newest = {}                              # a frame keeps each period's last-filed fact
    for f in sorted(facts, key=lambda f: f.filed):
        newest[f.start, f.end] = f
    found = S.twelve_months(S.Flow(
        FrameFact(cik, date.fromisoformat(f.end), f.value, f.accession,
                  start=date.fromisoformat(f.start)) for f in newest.values()),
        date.fromisoformat(through))
    assert full.value is not None and found.value == full.value


# ----------------------------------------------------------- 6, cash flow
def ytd_only():
    """A filer whose 10-Qs give cash flow for the year to date only."""
    starts = {YEAR[0].isoformat(), QUARTERS[4][0].isoformat()}
    return [f for f in own_quarters(OCF) if f.start in starts and f.form != "DEF 14A"]


def test_a_year_to_date_filers_cash_flow_needs_the_second_fetch():
    frames = {NI: frames_of(NI), REV: frames_of(REV),
              OCF: [fact(YEAR, 100.0), fact(QUARTERS[0], 10.0), fact(QUARTERS[4], 11.0)]}
    before = figures_of(frames, {})
    assert before.cash_flow.reason == S.NEEDS_FETCH and before.unsettled == (OCF,)
    after = figures_of(frames, {OCF: ytd_only()})
    assert after.cash_flow.value == pytest.approx(106.0)
    assert after.unsettled == (OCF,)                 # still asked for at the next quarter
    nothing = figures_of(frames, {OCF: []}).cash_flow
    assert nothing.reason == S.NEEDS_FETCH and nothing.value is None     # the second tag's (6c)
    # a filer that never tagged it isn't sent to a fetch that would find nothing (D186)
    never = figures_of({REV: frames_of(REV)}, {})
    assert never.cash_flow.reason == S.NEEDS_FETCH and never.unsettled == (S.CONTINUING,)
    assert figures_of({REV: frames_of(REV)}, {S.CONTINUING: []}).cash_flow == S.Trailing(
        None, note="no operating cash flow tagged", reason=S.NOT_TAGGED)


# --------------------------------- 6b, the second way to its cash flow (D182)
NINE, NINE_AGO = (QUARTERS[4][0], QUARTERS[6][1]), (YEAR[0], QUARTERS[2][1])


def filed(span, value, on, form="10-Q"):
    return Fact("us-gaap", OCF, "USD", span[0].isoformat(), span[1].isoformat(), value, None, None,
                form, on, f"{form}-{on}")


def three(year=(1000.0,), ago=(600.0,), now=660.0):
    """2025, its nine months and 2026's, and no other quarter: Q4 2025 is 400,
    so the twelve months to September 2026 are 1,060. A second value of the
    year is a 10-K/A's, of the nine months this year's 10-Q's."""
    return [filed(NINE, now, "2026-11-01"),
            *(filed(YEAR, v, on, "10-K") for v, on in zip(year, ("2026-02-20", "2026-08-20"),
                                                          strict=False)),
            *(filed(NINE_AGO, v, on) for v, on in zip(ago, ("2025-11-01", "2026-11-01"),
                                                      strict=False))]


def whole(**given):
    """``three``, with both years' first quarters and halves: the present way
    works unless 2025's nine months are revised, and its Q4 with them."""
    return [*three(**given), filed(QUARTERS[0], 100.0, "2025-05-01"),
            filed((YEAR[0], QUARTERS[1][1]), 300.0, "2025-08-01"),
            filed(QUARTERS[4], 110.0, "2026-05-01"),
            filed((NINE[0], QUARTERS[5][1]), 330.0, "2026-08-01")]


def adds_up(found):
    return sum(sign * f.value for sign, f in found.pieces) == pytest.approx(found.value)


def test_the_year_plus_this_year_to_date_less_the_year_agos():
    found = S.year_to_date_sum(three())
    assert (found.value, found.through, found.concept) == (400.0 + 660.0, NINE[1], OCF)
    assert [(sign, f.start, f.end) for sign, f in found.pieces] == [
        (1, "2025-01-01", "2025-12-31"), (1, "2026-01-01", "2026-09-30"),
        (-1, "2025-01-01", "2025-09-30")]
    assert adds_up(found) and not found.check
    assert found.note == ("from its own filings, the last fiscal year plus this year to date, less "
                          "the same months a year before")
    # after a first quarter or a half, too: 1,000 + 110 - 100
    first = [filed(YEAR, 1000.0, "2026-02-20", "10-K"), filed(QUARTERS[4], 110.0, "2026-05-01"),
             filed(QUARTERS[0], 100.0, "2025-05-01")]
    assert S.year_to_date_sum(first).value == 1010.0


def test_the_way_that_reaches_the_newest_day_wins_and_financials_on_a_tie():
    revised = whole(ago=(600.0, 601.0))                       # by 1: D135's check refuses Q4
    refused = S.own_twelve_months(revised, "operating_cash_flow")
    assert refused.value is None and "Q4 FY2025 is missing" in refused.note
    found = S.own_cash_flow(revised)
    assert found == S.year_to_date_sum(revised) and found.value == 1059.0 and not found.check
    for facts, total in ((whole(), 1060.0), (ytd_only(), 106.0), (own_quarters(OCF), 106.0)):
        found = S.own_cash_flow(facts)
        assert found == S.own_twelve_months(facts, "operating_cash_flow")
        assert found.value == pytest.approx(total) and adds_up(found)
        assert found.note == "from its own filings, four quarters summed, Q4 FY2025 to Q3 FY2026"
    # a missing half stops the four quarters in March, so the newer sum is used
    gap = [f for f in ytd_only() if f.end != "2026-06-30"]
    older = S.own_twelve_months(gap, "operating_cash_flow")
    assert (older.value, older.through) == (pytest.approx(101.0), QUARTERS[4][1])
    found = S.own_cash_flow(gap)
    assert (found.value, found.through) == (pytest.approx(106.0), QUARTERS[6][1])
    assert found == S.year_to_date_sum(gap)
    # as it is over the last fiscal year, unless a revision refuses it
    assert S.own_cash_flow(three()).value == 1060.0
    refused = S.own_cash_flow(three(ago=(600.0, 697.0)))
    assert (refused.value, refused.through) == (1000.0, YEAR[1])
    assert refused.note == "from its own filings, the year as filed"
    # nor does an older sum replace a newer figure
    quarters = [f for f in own_quarters(OCF) if f.end != "2026-09-30" or f.start != "2026-01-01"]
    assert S.year_to_date_sum(quarters).value is None
    assert S.own_cash_flow(quarters).through == QUARTERS[6][1]
    # and it's for cash flow: net income keeps the present way alone
    income = [dataclasses.replace(f, concept=NI) for f in revised]
    assert S.year_to_date_sum(income).value == 1059.0
    settled = figures_of({NI: [fact(YEAR, 0.1, "proxy"), *(fact(q, 1.0) for q in QUARTERS[4:]),
                              *(fact(q, 1.0) for q in QUARTERS[:3])]}, {NI: income}).net_income
    assert settled.value is None and settled.reason == S.NOT_IN_FILINGS


def shifted(span, start=0, end=0):
    return span[0] + timedelta(days=start), span[1] + timedelta(days=end)


@pytest.mark.parametrize("year, now, ago, total", [
    (YEAR, NINE, NINE_AGO, 1060.0),
    (shifted(YEAR, end=4), NINE, shifted(NINE_AGO, 4), 1060.0),         # mistagged by 4 days
    (YEAR, shifted(NINE, 5), NINE_AGO, None),                           # by 5
    (YEAR, NINE, shifted(NINE_AGO, 5), None),
    (YEAR, NINE, shifted(NINE_AGO, end=-15), 1060.0),                   # 380 days apart
    (YEAR, NINE, shifted(NINE_AGO, end=-16), None),
    # 53 weeks to 3 January 2026, its first 40 weeks, and 2026's first 40
    ((date(2024, 12, 29), date(2026, 1, 3)), (date(2026, 1, 4), date(2026, 10, 10)),
     (date(2024, 12, 29), date(2025, 10, 4)), 1060.0),
    # quarters of 12 weeks, which D135's bounds have no half or nine months for
    ((date(2024, 12, 29), date(2025, 12, 27)), (date(2025, 12, 28), date(2026, 9, 5)),
     (date(2024, 12, 29), date(2025, 9, 6)), 1060.0),
    # a year end moved from May to December: June to September follows a full year
    ((date(2025, 6, 1), date(2026, 5, 31)), (date(2026, 6, 1), date(2026, 9, 30)),
     (date(2025, 6, 1), date(2025, 9, 30)), 1060.0),
    # a stub from January to June: the new year doesn't start where one ended
    (YEAR, (date(2026, 7, 1), date(2026, 9, 30)), (date(2025, 7, 1), date(2025, 9, 30)), None),
    # a "year" of nine months, or of fifteen
    (shifted(YEAR, 90), NINE, shifted(NINE_AGO, 90), None),
    (shifted(YEAR, -90), NINE, shifted(NINE_AGO, -90), None)])
def test_the_three_periods_must_line_up(year, now, ago, total):
    found = S.year_to_date_sum([filed(year, 1000.0, "2026-02-20", "10-K"),
                                filed(now, 660.0, "2026-11-01"), filed(ago, 600.0, "2025-11-01")])
    assert found.value == total and (total is not None or found.reason == S.NOT_IN_FILINGS)


def test_a_newer_figure_that_doesnt_join_refuses_the_older_sum():
    facts = [*three(), filed((date(2026, 10, 1), date(2026, 12, 31)), 5.0, "2027-02-01")]
    assert S.year_to_date_sum(facts).note == ("no year to date to 2026-12-31 starts where a fiscal "
                                              "year ended")
    assert S.year_to_date_sum([f for f in three() if f.end != "2025-09-30"]).note == (
        "no figure from 2025-01-01 to a year before 2026-09-30")
    assert S.year_to_date_sum([]).value is None


@pytest.mark.parametrize("given, total, doubt, marked", [
    ({}, 1060.0, 0, False),
    ({"ago": (600.0, 600.0)}, 1060.0, 0, False),                      # printed again, unchanged
    ({"ago": (600.0, 610.0)}, 1050.0, 10, False),                     # under 1% of the sum
    ({"ago": (600.0, 590.0)}, 1070.0, 10, False),
    ({"ago": (600.0, 611.0)}, 1049.0, 11, True),                      # over 1%
    ({"ago": (600.0, 696.0)}, 964.0, 96, True),                       # under 10%
    ({"ago": (600.0, 697.0)}, None, 97, None),                        # over 10%
    ({"year": (1000.0, 1050.0)}, 1110.0, 50, True),                   # only the year revised
    ({"year": (1000.0, 1300.0)}, None, 300, None),
    ({"year": (1000.0, 1300.0), "ago": (600.0, 895.0)}, 1065.0, 5, False),      # both, in step
    ({"ago": (600.0, 640.0), "now": -1000.0}, -640.0, 40, True),      # a loss, by its size
    ({"ago": (600.0, 640.0), "now": -360.0}, None, 40, None)])        # a sum of zero
def test_a_revision_bounds_the_doubt(given, total, doubt, marked):
    found = S.year_to_date_sum(three(**given))
    assert found.value == total
    if total is None:
        assert f"revised by {doubt:,} since they were first filed" in found.note
        assert found.reason == S.NOT_IN_FILINGS
        return
    assert found.check is marked and adds_up(found)
    said = f"it may be off by about {doubt:,} ({doubt / abs(total):.1%})"
    assert (said in found.note) is bool(doubt)


def test_a_period_filed_again_from_a_day_later_is_the_one_read():
    """The year-ago nine months, 600, filed again as 900 from January 2: the sum
    took the old 600, which starts on the year's own day, and said nothing."""
    facts = [filed(YEAR, 1000.0, "2026-02-20", "10-K"), filed(NINE_AGO, 600.0, "2025-11-01"),
             filed(NINE, 660.0, "2026-11-01"),
             filed(shifted(NINE_AGO, start=1), 900.0, "2026-11-01")]
    found = S.year_to_date_sum(facts)
    assert found.value == 760.0 and found.check and "first filed after the year" in found.note
    # the year too
    again = [*facts[1:3], facts[0], filed(shifted(YEAR, start=1), 1100.0, "2026-06-01", "10-K/A")]
    assert S.year_to_date_sum(again).value == 1160.0


def test_the_doubt_is_measured_from_one_basis():
    # the year and its nine months revised in one filing, then printed again
    together = [filed(YEAR, 1000.0, "2026-02-20", "10-K"), filed(YEAR, 700.0, "2026-08-10"),
                filed(NINE_AGO, 600.0, "2025-11-01"), filed(NINE_AGO, 350.0, "2026-08-10"),
                filed(NINE_AGO, 350.0, "2026-11-01"), filed(NINE, 660.0, "2026-11-01")]
    found = S.year_to_date_sum(together)
    assert found.value == 1010.0 and not found.check and "revised" not in found.note
    # a nine months first filed after the year has nothing to be compared with
    late = [filed(YEAR, 1000.0, "2026-02-20", "10-K"), filed(NINE_AGO, 600.0, "2026-11-01"),
            filed(NINE, 660.0, "2026-11-01")]
    found = S.year_to_date_sum(late)
    assert found.value == 1060.0 and found.check
    assert "the year-ago figure was first filed after the year" in found.note
    # nor has one dated to the 28th last year and the 30th this year: the later is read
    redated = [filed(shifted(NINE_AGO, end=-2), 500.0, "2025-11-01"), *late]
    assert S.year_to_date_sum(redated) == S.year_to_date_sum(redated[::-1]) == found


def test_the_row_marks_the_doubt_and_the_hover_and_export_name_the_way(tmp_path):
    def row(facts):
        return row_of(cash_flow=S.own_cash_flow(facts), cap=10_490.0)
    marked = row(whole(ago=(600.0, 611.0)))
    assert marked.notes == ("check P/CF",) and marked.values["pcf"].value == 10.0
    assert explain(marked, "pcf").split("\n") == [
        "Market cap ÷ operating cash flow, 1,049 to 2026-09-30 (from its own filings, the last "
        "fiscal year plus this year to date, less the same months a year before; last year's "
        "figures were revised since, so it may be off by about 11 (1.0%))",
        "Operating cash flow:", "+ 1,000, 2025-01-01 to 2025-12-31",
        "+ 660, 2026-01-01 to 2026-09-30", "− 611, 2025-01-01 to 2025-09-30", f"Tag: {OCF}"]
    assert row(whole(ago=(600.0, 610.0))).notes == ()
    # neither way: the cell says what each one lacks, and a loss is still an answer
    refused = row(whole(ago=(600.0, 697.0))).values["pcf"]
    assert (refused.value, refused.reason) == (None, S.NOT_IN_FILINGS)
    assert refused.note.startswith("in its own filings, ")
    assert "; and by the year to date, last year's figures were revised by 97 " in refused.note
    loss = row(whole(ago=(600.0, 610.0), now=-1000.0)).values["pcf"]
    assert loss.reason == S.NM and "the last fiscal year plus this year to date" in loss.note
    path = write_json([marked], tmp_path / "s.json", {})
    pcf = json.loads(path.read_text(encoding="utf-8"))["companies"][0]["values"]["pcf"]
    assert pcf["marks"] == ["check"] and "the last fiscal year plus" in pcf["figures"][0]["note"]
    assert [(p["sign"], p["value"], p["start"], p["end"]) for p in pcf["figures"][0]["pieces"]] == [
        (1, 1000.0, "2025-01-01", "2025-12-31"), (1, 660.0, "2026-01-01", "2026-09-30"),
        (-1, 611.0, "2025-01-01", "2025-09-30")]


# --------------------------- 6c, the second tag, for continuing operations (D186)
CONT = S.CONTINUING
NOR_THE_SECOND = "; and its figures for continuing operations don't give twelve months"


def continuing(facts):
    return [dataclasses.replace(f, concept=CONT) for f in facts]


def test_the_second_tag_is_used_only_where_the_first_gives_nothing():
    frames = {OCF: [fact(YEAR, 1000.0)], REV: frames_of(REV)}
    def found(own):
        return figures_of(frames, own)
    # the first alone is asked for until it's here, and then the second, if there's no figure
    assert found({}).unsettled == found({OCF: three()}).unsettled == (OCF,)
    waiting = found({OCF: three()[:1]})                                 # nine months, and no year
    assert waiting.unsettled == (OCF, CONT) and waiting.cash_flow.reason == S.NEEDS_FETCH
    assert waiting.cash_flow.note.endswith("its cash flow from continuing operations may be "
                                           "filed: press Fetch cash flows")
    # by either of the two ways, and the figure says what it leaves out
    for facts, total in ((three(), 1060.0), (ytd_only(), 106.0)):
        used = found({OCF: [], CONT: continuing(facts)})
        assert used.cash_flow.value == pytest.approx(total) and adds_up(used.cash_flow)
        assert used.cash_flow.concept == CONT and used.unsettled == (OCF, CONT)
        assert {f.concept for _, f in used.cash_flow.pieces} == {CONT}
        assert used.cash_flow.note.endswith("; continuing operations only, so any discontinued "
                                            "ones' cash flow is left out")
    # whatever the first gives stands: another value, an older one or a loss
    other = continuing(three(now=5000.0))
    older = [filed(YEAR, 1000.0, "2026-02-20", "10-K")]
    for first in (three(), older, three(now=-9000.0)):
        kept = found({OCF: first, CONT: other})
        assert kept.cash_flow == S.own_cash_flow(first) and kept.unsettled == (OCF,)
    # nothing under the second either: the first one's reason, and the second's if it's filed
    assert found({OCF: [], CONT: []}).cash_flow == S.own_cash_flow([])
    neither = found({OCF: [], CONT: continuing(three()[:1])}).cash_flow
    assert (neither.value, neither.reason) == (None, S.NOT_IN_FILINGS)
    assert neither.note == S.own_cash_flow([]).note + NOR_THE_SECOND


def test_the_second_tag_stands_in_for_figures_too_old_to_show():
    frames = {OCF: [fact(YEAR, 1000.0)], REV: frames_of(REV)}
    old = {OCF: [filed(YEAR, 1000.0, "2026-02-20", "10-K")]}      # it changed tags after 2025
    last = YEAR[1] + timedelta(days=S.STALE_DAYS)
    shown = figures_of(frames, old | {CONT: continuing(three())}, last)
    assert (shown.cash_flow.concept, shown.unsettled) == (OCF, (OCF,))        # 400 days: shown
    after = last + timedelta(days=1)
    waiting = figures_of(frames, old, after)
    assert waiting.unsettled == (OCF, CONT) and waiting.cash_flow.reason == S.NEEDS_FETCH
    assert waiting.cash_flow.note.startswith("last figures to 2025-12-31; its cash flow from ")
    used = figures_of(frames, old | {CONT: continuing(three())}, after).cash_flow
    assert (used.value, used.through, used.concept) == (1060.0, NINE[1], CONT)
    # nothing newer under the second: still the first one's, which the row hides
    for second in ([], continuing(old[OCF]), continuing(three()[:1])):
        kept = figures_of(frames, old | {CONT: second}, after).cash_flow
        assert kept == S.own_cash_flow(old[OCF])
        assert row_of(cash_flow=kept, day=after).values["pcf"].reason == S.STALE


def test_a_company_that_never_files_the_first_tag_is_asked_for_the_second_alone():
    frames = {REV: frames_of(REV)}
    used = figures_of(frames, {CONT: continuing(three())})
    assert (used.cash_flow.value, used.cash_flow.concept) == (1060.0, CONT)
    assert used.unsettled == (CONT,)
    lacks = figures_of(frames, {CONT: continuing(three()[:1])}).cash_flow
    assert lacks.reason == S.NOT_IN_FILINGS
    assert lacks.note == "no operating cash flow tagged" + NOR_THE_SECOND
    # nothing in the frames at all, as for an IFRS filer: nothing is asked for
    assert figures_of({}, {}).unsettled == ()


def test_the_row_the_hover_and_the_export_say_continuing_operations(tmp_path):
    def row(facts, **given):
        cash = figures_of({REV: frames_of(REV)}, {CONT: continuing(facts)}).cash_flow
        return row_of(cash_flow=cash, cap=10_490.0, **given)
    clean, marked = row(three()), row(three(ago=(600.0, 611.0)))
    assert clean.notes == ("P/CF: continuing operations",) and clean.values["pcf"].marks == ()
    assert marked.notes == ("check P/CF", "P/CF: continuing operations")
    said = "; continuing operations only, so any discontinued ones' cash flow is left out"
    lines = explain(clean, "pcf").split("\n")
    assert lines[0].endswith(said + ")") and lines[-1] == f"Tag: {CONT}"
    # an "n/m" says it on hover, and Notes names only what's shown
    loss = row(three(now=-9000.0))
    assert loss.values["pcf"].reason == S.NM and said in loss.values["pcf"].note
    assert loss.notes == row(three(), sic="6022").notes == ()
    path = write_json([clean], tmp_path / "s.json", {})
    company = json.loads(path.read_text(encoding="utf-8"))["companies"][0]
    figure = company["values"]["pcf"]["figures"][0]
    assert figure["tag"] == CONT and figure["note"].endswith(said)
    assert company["notes"] == ["P/CF: continuing operations"]


def test_pieces_of_the_two_tags_are_never_added():
    now, year, ago = three()
    assert S.year_to_date_sum([now, ago, *continuing([year])]).value == 1060.0   # it would add up
    own = {OCF: [now], CONT: continuing([ago, filed(QUARTERS[0], 100.0, "2025-05-01")])}
    found = figures_of({OCF: [fact(YEAR, 1000.0)], REV: frames_of(REV)}, own).cash_flow
    assert (found.value, found.reason) == (None, S.NOT_IN_FILINGS)
    # with the year under the second tag it's that year alone, dated, not the three together
    own = {OCF: [now, ago], CONT: continuing([year])}
    found = figures_of({OCF: [fact(YEAR, 1000.0)], REV: frames_of(REV)}, own).cash_flow
    assert (found.value, found.through) == (1000.0, YEAR[1])


# ---------------------------------------------------------- 8, the ratios
def trailing(value, through=QUARTERS[6][1], concept="X"):
    return S.Trailing(value, through, concept)


def row_of(cap=1000.0, sic="7372", day=DAY, kind="CS", marks=(), **given):
    held = {"revenue": trailing(500.0), "revenue_before": trailing(400.0, date(2025, 9, 30)),
            "net_income": trailing(50.0), "cash_flow": trailing(80.0), "equity": trailing(250.0)}
    held |= given
    found = S.Figures(QUARTERS[6][1], **held)
    price = MarketCap(cap, "" if cap is not None else "an ADR", marks)
    mover = Mover(DayRow("MSFT", 1, 1, 1, 1.0, 1), "Microsoft", kind, None, 1.0, price, 1)
    return S.screen_row(mover, found, S.FilerIndustry(1, sic), day)


def test_the_ratios_and_growth():
    row = row_of()
    assert [row.values[k].value for k in S.MEASURES] == [1000.0, 20.0, 2.0, 4.0, 12.5, 0.25]
    assert (row.division, row.group, row.notes) == ("Services", "Business services and software",
                                                    ())
    assert "50 to 2026-09-30" in row.values["pe"].note


def test_what_is_hidden_and_what_is_marked():
    for bad in (0.0, -5.0):
        assert row_of(net_income=trailing(bad)).values["pe"].reason == S.NM
        assert row_of(revenue_before=trailing(bad)).values["growth"].reason == S.NM
    assert row_of(net_income=trailing(0.001)).values["pe"].value == pytest.approx(1e6)
    # "check" is under the bound, not at it
    assert row_of(net_income=trailing(500.0)).notes == ()
    assert row_of(net_income=trailing(501.0)).notes == ("check P/E",)
    assert row_of(revenue=trailing(20_001.0), equity=trailing(10_001.0)).notes == (
        "check P/S, P/B",)
    for sic, bank in (("5999", False), ("6000", True), ("6199", True), ("6200", False),
                      ("6331", False)):
        row = row_of(sic=sic)
        assert (row.values["ps"].reason == S.BANK) is bank
        assert (row.values["pcf"].reason == S.BANK) is bank
        assert row.values["pe"].value == 20.0 and row.values["pb"].value == 4.0
    assert row_of(sic="6798").notes == ("REIT",)
    assert row_of(sic="6798").values["pe"].value == 20.0
    assert row_of(sic="6770").blank_check and not row_of(sic="6726").blank_check
    adr = row_of(cap=None, kind="ADRC")
    assert adr.notes == ("an ADR",) and adr.values["pe"].reason == S.NO_CAP
    assert row_of(marks=("2 classes", "diluted shares")).notes == ("2 classes", "diluted shares")
    assert row_of(sic="").division == ""


def test_old_figures_are_dated_and_stale_ones_hidden():
    through = QUARTERS[6][1]
    assert row_of(day=through + timedelta(days=140)).notes == ()
    assert row_of(day=through + timedelta(days=141)).notes == (f"to {through}",)
    assert row_of(day=through + timedelta(days=400)).values["pe"].value == 20.0
    late = row_of(day=through + timedelta(days=401))
    assert {late.values[k].reason for k in ("pe", "ps", "pb", "pcf", "growth")} == {S.STALE}
    assert late.values["pe"].note == f"last figures to {through}"
    # a ratio on figures older than the rest says how far they run
    behind = row_of(cash_flow=trailing(80.0, QUARTERS[5][1]))
    assert behind.notes == (f"cash flow to {QUARTERS[5][1]}",)


def test_an_old_balance_with_no_other_figures_is_dated_too():
    facts = {S.EQUITY[0]: [FrameFact(1, date(2025, 12, 31), 250.0)]}
    found = figures_of(facts, {})
    assert found.through is None and found.equity.value == 250.0
    price = MarketCap(1000.0, "")
    mover = Mover(DayRow("MSFT", 1, 1, 1, 1.0, 1), "Microsoft", "CS", None, 1.0, price, 1)
    row = S.screen_row(mover, found, None, DAY)
    assert row.values["pb"].value == 4.0 and row.notes == ("to 2025-12-31",)


def test_equity_is_the_balance_at_the_end_else_the_newest_before():
    def balance(end, value, accession="q"):
        return FrameFact(1, end, value, accession)
    first, second = S.EQUITY
    facts = {REV: frames_of(REV), first: [balance(QUARTERS[5][1], 7.0)],
             second: [balance(QUARTERS[6][1], 9.0)]}
    found = figures_of(facts, {}).equity                       # at the end, though the second tag
    assert (found.value, found.note) == (9.0, "includes noncontrolling interests")
    facts[first].append(balance(QUARTERS[6][1], 8.0))
    assert figures_of(facts, {}).equity.value == 8.0
    facts[first].append(balance(DAY, 99.0))                   # after the figures' end: not read
    assert figures_of(facts, {}).equity.value == 8.0


# --------------------------------------------------------- 9, the filters
def screen_of(**columns):
    """A screen of made-up values: a number, "n/m", or a reason."""
    rows = []
    for i in range(len(next(iter(columns.values())))):
        values = {k: S.Value(1.0) for k in S.MEASURES}
        for key, cells in columns.items():
            cell = cells[i]
            values[key] = S.Value(None, cell) if isinstance(cell, str) else S.Value(float(cell))
        rows.append(S.ScreenRow(f"T{i}", "", i, 1.0, values, None, MarketCap(1.0),
                                division="Services" if i % 2 else "Finance",
                                group="Banks" if i % 4 == 0 else "Other",
                                blank_check=i == 5))
    return S.Screen(rows)


def test_a_missing_value_fails_and_is_counted_by_its_reason():
    screen = screen_of(cap=[100, 200, 300, 400, 5, 600, 700],
                       pe=[10, S.NM, S.NEEDS_FETCH, 15, S.NOT_TAGGED, 10, 15.1])
    found = screen.select(S.Filters({"cap": (100, None), "pe": (10, 15)}))
    assert list(found.rows) == [0, 3]                         # each bound is in
    # "n/m" is an answer; T4 fails on its cap anyway; T5 is a blank check, T6 over
    assert dict(found.missing) == {("pe", S.NEEDS_FETCH): 1}
    assert list(screen.select(S.Filters({"pe": (10, 15)}, blank_checks=True)).rows) == [0, 3, 5]
    # with no filter on it, a missing value passes
    assert list(screen.select(S.Filters()).rows) == [0, 1, 2, 3, 4, 6]
    assert list(screen.select(S.Filters({"pe": (None, None)})).rows) == [0, 1, 2, 3, 4, 6]
    assert list(screen.select(S.Filters(divisions=frozenset({"Services"}),
                                        groups=frozenset({"Banks"}))).rows) == [0, 1, 3, 4]
    with pytest.raises(ValueError, match="a range is on one of"):
        S.Filters({"ev": (1, 2)})
    assert S.Screen([]).select(S.DEFAULT_FILTERS).rows.size == 0


def test_missing_values_sort_last_either_way():
    screen = screen_of(pe=[3, S.NM, 1, S.NOT_TAGGED, 2, 1])
    every = np.arange(6)
    assert list(screen.order(every, "pe")) == [0, 4, 2, 5, 1, 3]
    assert list(screen.order(every, "pe", descending=False)) == [2, 5, 4, 0, 1, 3]
    assert list(screen.order(every, "ticker", descending=False)) == [0, 1, 2, 3, 4, 5]


# ------------------------------------------------------ 10, a zip's parts
class Ranges:
    """A server holding files, answering ranges, or ignoring them."""

    def __init__(self, files, ignore=False):
        self.files, self.ignore, self.asked, self.sent = files, ignore, [], 0

    def __call__(self, request, timeout):
        wanted = request.get_header("Range")
        self.asked.append(wanted)
        if request.full_url not in self.files:
            raise urllib.error.HTTPError(request.full_url, 404, "Not Found", {}, None)
        data, server = self.files[request.full_url], self
        first, last = (int(x) for x in wanted.removeprefix("bytes=").split("-"))
        last = min(last, len(data) - 1)
        body = data if self.ignore else data[first:last + 1]

        class Response(io.BytesIO):
            status = 200 if server.ignore else 206
            headers = {} if server.ignore else {
                "Content-Range": f"bytes {first}-{last}/{len(data)}"}

            def read(self, *args):
                got = super().read(*args)
                server.sent += len(got)
                return got
        return Response(body)


SUB = ("adsh\tcik\tname\tsic\tform\tperiod\tfiled\n"
       "1\t789019\tMICROSOFT CORP\t7372\t10-Q\t20260930\t20261028\n"
       "2\t789019\tMICROSOFT CORP\t7372\t10-K\t20260630\t20260730\n"
       "3\t320193\tAPPLE INC\t\t8-K\t20260930\t20261101\n"
       "4\t320193\tAPPLE INC\t3571\t10-Q\t20260930\t20261030\n"
       "5\tbad\tNO CIK\t1\t10-Q\t1\t1\n")
URL = "https://www.sec.gov/files/dera/data/financial-statement-data-sets/2026q3.zip"


def zipped():
    noise = np.random.default_rng(7).bytes(400_000)             # doesn't compress
    held = io.BytesIO()
    with zipfile.ZipFile(held, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("readme.htm", noise[:100_000])
        archive.writestr("sub.txt", SUB)
        archive.writestr("num.txt", noise)
    return held.getvalue()


def sec(server):
    return SecClient("Test Person test@example.com", opener=server, sleep=lambda s: None)


def test_one_file_is_read_from_three_parts_of_a_zip():
    server = Ranges({URL: zipped()})
    text = member(sec(server).part, URL, "sub.txt")
    assert text.decode() == SUB and len(server.asked) == 3
    assert server.sent < 70_000 < len(server.files[URL])
    msft, apple = sorted(industries(text, "2026q3"), key=lambda i: -i.cik)
    assert (msft.sic, msft.forms, msft.dataset) == ("7372", ("10-K", "10-Q"), "2026q3")
    assert (apple.sic, apple.forms) == ("3571", ("10-Q", "8-K"))   # its newest row has no code
    with pytest.raises(DataSetError, match="has no pre.txt"):
        member(sec(server).part, URL, "pre.txt")
    with pytest.raises(DataSetError, match="lacks a column"):
        industries(b"a\tb\n1\t2\n", "2026q3")


def test_a_server_that_ignores_ranges_is_refused_unread():
    server = Ranges({URL: zipped()}, ignore=True)
    with pytest.raises(SecError, match="didn't give part"):
        member(sec(server).part, URL, "sub.txt")
    assert server.sent == 0
    with pytest.raises(SecNotFound):
        sec(Ranges({})).part(URL, 0, 0)


def test_the_listing_names_each_quarters_zip_newest_first():
    page = ('<a href="/files/dera/data/financial-statement-data-sets/2026q2.zip">'
            '<a href="/files/dera/data/financial-statement-data-sets/2026q3.zip">')
    assert [(d.name, d.url) for d in listing(page)][0] == ("2026q3", URL)
    with pytest.raises(DataSetError, match="may have changed"):
        listing("<html></html>")


# ---------------------------------------------------------- the SEC client
def test_the_client_reads_one_concept_and_says_which_failures_are_fatal():
    url = f"https://data.sec.gov/api/xbrl/companyconcept/CIK0000789019/us-gaap/{OCF}.json"
    doc = {"taxonomy": "us-gaap", "tag": OCF, "units": {
        "USD": [{"start": "2026-07-01", "end": "2026-09-30", "val": 5, "form": "10-Q",
                 "filed": "2026-10-28", "accn": "a", "fy": 2027, "fp": "Q1"}, {"end": "bad"}],
        "EUR": [{"end": "2026-09-30", "val": 9, "form": "10-Q", "filed": "x", "accn": "b"}]}}

    class Response(io.BytesIO):
        headers = {}
    client = SecClient("Test Person test@example.com", sleep=lambda s: None,
                       opener=lambda request, timeout: Response(
                           json.dumps(doc).encode() if request.full_url == url else b""))
    (found,) = facts_from_concept(client.concept(789019, "us-gaap", OCF))
    assert (found.value, found.concept, found.unit) == (5.0, OCF, "USD")

    def failing(code):
        def opener(request, timeout):
            raise urllib.error.HTTPError(request.full_url, code, "", {}, None)
        return SecClient("Test Person test@example.com", opener=opener, sleep=lambda s: None)
    for code, stops in ((403, True), (429, True), (404, False), (500, False)):
        with pytest.raises(SecError) as raised:
            failing(code).concept(1, "us-gaap", OCF)
        assert fatal(raised.value) is stops
    assert not fatal(ValueError("x"))


# ------------------------------------------------------------- the service
class FakeSec:
    """Frames for two filers, two data sets, and one filer's own cash flow."""

    def __init__(self):
        self.asked, self.fail, self.missing = [], None, False
        self.tagged = {(1, OCF)}                          # the figures a company files itself
        self.page = "".join(f'<a href="/x/{q}.zip">' for q in ("2026q3", "2026q2"))

    def frame(self, taxonomy, concept, unit, period):
        self.asked.append((concept, period))
        rows = {(REV, "CY2025"): (YEAR, 100.0), (NI, "CY2025"): (YEAR, 50.0),
                (OCF, "CY2025"): (YEAR, 60.0)}
        for i, q in enumerate(QUARTERS):
            name = f"CY{q[1].year}Q{(q[1].month + 2) // 3}"
            if i != 3:
                rows |= {(REV, name): (q, VALUES[i]), (NI, name): (q, VALUES[i] / 2)}
        if concept == "EntityCommonStockSharesOutstanding" and period == "CY2026Q4I":
            return {"data": [{"cik": c, "end": "2026-10-20", "val": 10.0} for c in (1, 2)]}
        if (concept, period) not in rows:
            raise SecNotFound("no frame (HTTP 404)")
        span, value = rows[concept, period]
        return {"data": [{"cik": c, "start": span[0].isoformat(), "end": span[1].isoformat(),
                          "val": value, "accn": "k"} for c in (1, 2)]}

    def get(self, url):
        return self.page.encode()

    def part(self, url, first, last):
        data = zipped()
        self.asked.append(("part", url[-10:]))
        return data[first:last + 1], len(data)

    def concept(self, cik, taxonomy, concept):
        self.asked.append((concept, cik))
        if self.fail:
            raise self.fail
        if (cik, concept) not in self.tagged or self.missing:
            raise SecNotFound("never tagged (HTTP 404)")
        entries = [{"start": f.start, "end": f.end, "val": f.value, "form": f.form,
                    "filed": f.filed, "accn": f.accession} for f in ytd_only()]
        return {"taxonomy": taxonomy, "tag": concept, "units": {"USD": entries}}


def service(store, fake, now=datetime(2026, 11, 27, 21, 0, tzinfo=NEW_YORK), identity=True):
    market = MarketSummaryService(store, None, "Test Person test@example.com" if identity else "",
                                  sec_factory=lambda _i: fake, now=lambda: now)
    return ScreenerService(market, store)


def stocked():
    store = MarketStore(":memory:")
    at = datetime(2026, 11, 27, 21, 0)
    store.save_session("massive", DAY, [DayRow(t, c, c, c, c, 1e6) for t, c in
                                        (("MSFT", 100.0), ("AAPL", 200.0))], at)
    store.save_tickers("massive", [TickerInfo("MSFT", "Microsoft", "CS", "XNAS", 1),
                                   TickerInfo("AAPL", "Apple", "CS", "XNAS", 2)], at)
    return store


def run_all(steps):
    queue, notes = list(steps), []
    while queue:
        result = queue.pop(0).run()
        notes.append(result.note)
        queue[:0] = result.more
    return notes


def test_the_two_fetches_fill_the_screen_and_resume():
    store, fake = stocked(), FakeSec()
    svc = service(store, fake)
    with pytest.raises(NotStoredError, match="No fundamentals stored: press Fetch fundamentals"):
        svc.view()
    steps = svc.fundamentals_steps()
    assert len(steps) == 118 + 1                          # the frames, then the listing
    notes = run_all(steps)
    assert notes[-3] == "the SEC's data sets: 2 of the newest 2 to read"
    assert notes[-1] == "the industry codes, 2026q2: 2 filers"
    assert len(svc.fundamentals_steps()) == 1             # the frames are a week's
    assert run_all(svc.fundamentals_steps()) == ["the SEC's data sets: 0 of the newest 2 to read"]
    view = svc.view()
    assert svc.view() is view and view.note == ""         # kept until something changes
    msft = {r.ticker: r for r in view.screen.rows}["MSFT"]
    assert msft.values["ps"].value == pytest.approx(1000.0 / 106.0)
    assert msft.values["pcf"].reason == S.NEEDS_FETCH and view.to_fetch == 2
    # the larger company first; the one that never tagged it is recorded as none
    steps = svc.cash_flow_steps()
    assert [s.label for s in steps] == ["AAPL's operating cash flow", "MSFT's operating cash flow"]
    assert steps[0].run().note.endswith(": 0 figures")
    assert [s.label for s in svc.cash_flow_steps()] == [                     # resumes
        "AAPL's cash flow from continuing operations", "MSFT's operating cash flow"]
    run_all(svc.cash_flow_steps())
    view = svc.view()
    rows = {r.ticker: r for r in view.screen.rows}
    assert rows["MSFT"].values["pcf"].value == pytest.approx(1000.0 / 106.0)
    assert rows["AAPL"].values["pcf"].reason == S.NOT_IN_FILINGS
    assert view.to_fetch == 0 and svc.cash_flow_steps() == []


def test_a_newer_quarter_asks_again_and_a_failure_keeps_whats_stored():
    store, fake = stocked(), FakeSec()
    svc = service(store, fake)
    run_all(svc.fundamentals_steps())
    run_all(svc.cash_flow_steps())
    quarter = (date(2026, 10, 1), date(2026, 12, 31))
    store.save_frame("us-gaap", REV, "USD", "CY2026Q4", [fact(quarter, 44.0)],
                     datetime(2026, 11, 28))
    (step,) = svc.cash_flow_steps()                       # only the filer with a newer quarter
    assert step.label == "MSFT's operating cash flow"
    held = len(store.company_facts()[1, OCF])
    fake.missing = True
    with pytest.raises(SecError, match="the ones stored are kept"):
        step.run()
    assert len(store.company_facts()[1, OCF]) == held
    assert len(svc.cash_flow_steps()) == 1                # it failed, so it's still asked for
    fake.missing = False
    step.run()
    assert svc.cash_flow_steps() == []


def test_a_first_tag_whose_figures_are_all_too_old_is_recorded_as_none():
    """The company changed tags years ago: every fetch failed on the first tag,
    so the second was never asked for again."""
    store, fake = stocked(), FakeSec()
    svc = service(store, fake)
    store.save_company_facts(1, OCF, ytd_only(), date(2026, 9, 30), datetime(2026, 11, 27))
    assert store.has_company_facts(1, OCF)
    assert svc._fetch_own(1, OCF, date(2030, 9, 30)) == []           # raised before
    assert not store.has_company_facts(1, OCF)


def test_the_screen_says_when_movers_fetched_the_net_income_alone():
    store, fake = stocked(), FakeSec()
    svc = service(store, fake)
    run_all(svc.fundamentals_steps())
    assert svc.view().note == ""
    later = service(store, fake, datetime(2026, 12, 7, 21, 0, tzinfo=NEW_YORK))
    movers = [s for s in later._market.list_steps() if "SEC" in s.label]
    assert movers and run_all(movers)
    assert ("the net income is newer than the other figures, from 2026-11-27, so ratios may be "
            "missing for companies that have reported since: press Fetch fundamentals"
            ) in later.view().note
    run_all(later.fundamentals_steps())
    assert later.view().note == ""


def test_the_second_tag_is_asked_for_after_the_first_and_only_if_it_must():
    def pressed(tagged):
        store, fake = stocked(), FakeSec()
        svc = service(store, fake)
        run_all(svc.fundamentals_steps())
        fake.tagged, fake.asked = tagged, []
        assert svc.view().to_fetch == 2                   # the plan doesn't count it ahead
        return store, svc, fake
    store, svc, fake = pressed({(1, OCF), (2, CONT)})
    notes = run_all(svc.cash_flow_steps())
    assert fake.asked == [(OCF, 2), (CONT, 2), (OCF, 1)]  # in the same press, MSFT's not at all
    assert notes[1].startswith("AAPL's cash flow from continuing operations: ")
    apple = {r.ticker: r for r in svc.view().screen.rows}["AAPL"]
    assert apple.values["pcf"].value == pytest.approx(2000.0 / 106.0)
    assert apple.figures.cash_flow.concept == CONT and svc.cash_flow_steps() == []
    # a newer quarter asks for the first again, and the second only after it
    quarter = (date(2026, 10, 1), date(2026, 12, 31))
    store.save_frame("us-gaap", REV, "USD", "CY2026Q4",
                     [fact(quarter, 44.0, cik=2)], datetime(2026, 11, 28))
    (step,) = svc.cash_flow_steps()
    assert step.label == "AAPL's operating cash flow"
    (then,) = step.run().more
    assert [s.label for s in svc.cash_flow_steps()] == [then.label] == [     # stopped there
        "AAPL's cash flow from continuing operations"]
    then.run()
    assert svc.cash_flow_steps() == []
    # neither tag: the empty answers are recorded, so nothing is asked twice
    _, svc, fake = pressed({(1, OCF)})
    run_all(svc.cash_flow_steps())
    assert fake.asked == [(OCF, 2), (CONT, 2), (OCF, 1)] and svc.view().to_fetch == 0


def test_a_filers_code_is_its_newest_and_four_quarters_are_kept():
    store = MarketStore(":memory:")
    for name, sic, forms in (("2025q3", "1000", ("10-K",)), ("2025q4", "2000", ("20-F",)),
                             ("2026q1", "7372", ("10-Q",)), ("2026q2", "", ("8-K",))):
        store.save_industries(name, [S.FilerIndustry(1, sic, name, forms)], datetime(2026, 11, 28))
    found = store.industries()[1]
    assert (found.sic, found.dataset) == ("7372", "2026q1")     # the newest has no code
    assert found.forms == ("10-K", "10-Q", "20-F", "8-K")
    store.save_industries("2026q3", [S.FilerIndustry(2, "6022")], datetime(2026, 11, 28))
    assert store.industries()[1].forms == ("10-Q", "20-F", "8-K")       # 2025q3 went
    store.close()


def test_without_a_session_or_an_identity():
    empty = service(MarketStore(":memory:"), FakeSec())
    with pytest.raises(NotStoredError, match="No session stored: press Fetch latest on Movers"):
        empty.view()
    nobody = service(stocked(), FakeSec(), identity=False)
    for plan in (nobody.fundamentals_steps, nobody.cash_flow_steps):
        with pytest.raises(SecError, match=r"\[sec\] identity"):
            plan()


def test_notes_are_dropped_and_a_bank_isnt_asked_for_its_cash_flow():
    figures = figures_of({REV: frames_of(REV), OCF: [fact(YEAR, 1.0)]}, {})
    assert figures.unsettled == (OCF,)
    def mover(ticker, cik, cap=1.0, other=False, kind="CS"):
        return Mover(DayRow(ticker, 1, 1, 1, 1.0, 1), ticker, kind, None, 1.0, MarketCap(cap),
                     cik, other)
    facts = {c: {REV: frames_of(REV), OCF: [fact(YEAR, 1.0)]} for c in (1, 2, 3)}
    screen = S.build([mover("A", 1), mover("A.N", 1, other=True), mover("BANK", 2),
                      mover("NONE", 3, cap=None), mover("FUND", 4, kind="ETF")], facts, {},
                     {2: S.FilerIndustry(2, "6022")}, DAY)
    assert [r.ticker for r in screen.rows] == ["A", "BANK", "NONE"] and screen.with_cap == 2
    assert [c for c, _, _ in S.own_figures_needed(screen, {})] == [1]
    assert S.own_figures_needed(screen, {(1, OCF): QUARTERS[6][1]}) == []
    assert isinstance(screen.rows[0].cap, Figure)
