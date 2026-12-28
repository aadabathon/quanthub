"""Futures positioning's math and the CFTC's replies (D198), on made-up
reports: the balance, the week's move, the three-year percentile, how often a
market is extreme anyway, and what's refused."""

import http.client
import io
import json
import urllib.error
import urllib.parse
from collections import Counter
from dataclasses import replace
from datetime import date, timedelta

import numpy as np
import pytest

from positioning_fixtures import GOLD, SP500, made, reply, weekly
from quant_hub.data import positioning as p
from quant_hub.data.positioning import (
    BY_CODE,
    COMMODITY,
    FINANCIAL,
    GROUPS,
    MARKETS,
    ROUNDING,
    SPECULATORS,
    PositioningError,
    find_market,
    largest_moves,
    move,
    panel,
    percentiles,
    usual_extremes,
    week_before,
    week_of,
)
from quant_hub.providers import cftc
from quant_hub.providers.cftc import CFTCClient, CFTCError, parse_rows, reports_url

MONDAY = date(2026, 12, 21)
TUESDAY = date(2026, 12, 8)


# ------------------------------------------------------------- the markets
def test_there_are_fifty_markets_in_nine_groups():
    assert len(MARKETS) == len(BY_CODE) == len({m.name for m in MARKETS}) == 50
    assert Counter(m.report for m in MARKETS) == {FINANCIAL: 27, COMMODITY: 23}
    groups = [m.group for m in MARKETS]
    assert list(dict.fromkeys(groups)) == [
        "Stock indices", "Rates", "Currencies", "Crypto", "Energy", "Metals", "Grains",
        "Softs", "Livestock"]
    assert groups == sorted(groups, key=list(dict.fromkeys(groups)).index)      # each together
    assert [BY_CODE[c].speculators for c in (SP500, GOLD)] == ["Leveraged funds", "Managed money"]


def test_a_market_is_found_by_code_name_or_a_part_of_one_name():
    assert find_market(" s&p   500 ").code == find_market("13874+").code == SP500
    assert find_market("GOLD").code == GOLD and find_market("wti").code == "067651"
    assert find_market("10-year note").code == "043602"        # a whole name beats a part
    with pytest.raises(PositioningError, match="Wheat, soft red.*, Wheat, hard red"):
        find_market("wheat")
    for nothing in ("tulips", "  "):
        with pytest.raises(PositioningError):
            find_market(nothing)


# ------------------------------------------------------------- one report
@pytest.mark.parametrize("side", ["longs", "shorts"])
def test_a_report_must_balance_to_the_cftcs_rounding(side):
    good = made()
    for out in (ROUNDING, -ROUNDING):
        figures = getattr(good, side)
        replace(good, **{side: (figures[0] + out, *figures[1:])})
        with pytest.raises(PositioningError, match=f"S&P 500, 2026-12-21: {side} and spreads"):
            replace(good, **{side: (figures[0] + out + (1 if out > 0 else -1), *figures[1:])})


def test_the_rounding_allowed_is_the_most_ten_rounded_figures_can_make():
    # Nine figures and their total, each rounded to a whole contract.
    rng = np.random.default_rng(3)
    exact = rng.uniform(1000, 2000, (200_000, 9))
    out = np.abs(np.rint(exact).sum(axis=1) - np.rint(exact.sum(axis=1)))
    assert 3 <= out.max() <= ROUNDING == (9 + 1) / 2


def test_other_reports_that_cant_be_right_are_refused():
    good = made()
    for wrong in ({"code": "999999"}, {"open_interest": 0}, {"longs": good.longs[:4]},
                  {"longs": (-10, good.longs[1] + good.longs[0] + 10, *good.longs[2:])},
                  {"top_long": 1.2}):
        with pytest.raises(PositioningError):
            replace(good, **wrong)


def test_nets_sum_to_zero_and_the_other_side_holds_the_most_against():
    short = made(net=-0.13)
    assert sum(short.nets) == 0 and short.shares[SPECULATORS] == pytest.approx(-0.13)
    assert GROUPS[FINANCIAL][short.other_side()] == "Asset managers"
    assert made(net=0).other_side() is None
    # Two groups against a long crowd: the larger one is named, though a third
    # group holds more on the crowd's own side.
    crowd = p.Report(SP500, MONDAY, 100, (0, 10, 30, 60, 0), (30, 40, 10, 20, 0), (0,) * 5,
                     None, None, "2026-12-23T20:30:06.535Z", "2026-12-23T20:30:06.535Z")
    assert crowd.nets == (-30, -30, 20, 40, 0) and crowd.other_side() == 0
    assert replace(crowd, shorts=(20, 50, 10, 20, 0)).other_side() == 1


def test_published_is_the_new_york_day():
    late = replace(made(), posted="2026-12-24T01:10:00.000Z")       # 20:10 the evening before
    assert late.published == date(2026, 12, 23)


# ------------------------------------------------------------- the week
def test_buying_and_expiry_add_up_to_the_shares_change_on_random_reports():
    rng = np.random.default_rng(5)
    for _ in range(300):
        reports = []
        for day in (MONDAY - timedelta(days=7), MONDAY):
            sides = rng.integers(0, 50_000, (2, 5))
            spreads = (0, *map(int, rng.integers(0, 9_000, 3)), 0)
            short_of = int(sides[0].sum() - sides[1].sum())        # small traders even it up
            sides[1 if short_of > 0 else 0, 4] += abs(short_of)
            reports.append(p.Report(GOLD, day, int(sides[0].sum()) + sum(spreads),
                                    tuple(map(int, sides[0])), tuple(map(int, sides[1])),
                                    spreads, None, None, "2026-12-23T20:30:06.535Z",
                                    "2026-12-23T20:30:06.535Z"))
        then, now = reports
        for group in range(5):
            m = move(then, now, group)
            assert m.share_then + m.change == pytest.approx(now.shares[group], abs=1e-12)
            assert m.bought * then.open_interest == pytest.approx(m.longs - m.shorts)


def test_an_expiry_alone_moves_the_share_and_buys_nothing():
    then = made(day=MONDAY - timedelta(days=7), net=-0.10, interest=100_000)
    # Open interest falls a fifth, all of it others' matched positions.
    now = replace(then, day=MONDAY, open_interest=80_000,
                  longs=(*then.longs[:1], then.longs[1] - 20_000, *then.longs[2:]),
                  shorts=(*then.shorts[:1], then.shorts[1] - 20_000, *then.shorts[2:]))
    m = move(then, now)
    assert (m.bought, m.longs, m.shorts) == (0, 0, 0)
    assert m.drift == pytest.approx(-0.025) == now.shares[SPECULATORS] - then.shares[SPECULATORS]
    with pytest.raises(PositioningError):
        move(now, then)


def test_a_week_runs_from_the_last_report_at_least_seven_days_before():
    now = made(day=MONDAY)
    at = {n: made(day=MONDAY - timedelta(days=n)) for n in (5, 6, 7, 12, 14, 15)}
    assert week_before(at.values(), now) is at[7]
    assert week_before([at[5], at[6], at[12], at[14]], now) is at[12]
    assert week_before([at[6], at[14]], now) is at[14]
    assert week_before([at[6], at[15]], now) is None             # not a week ago
    assert week_before([], now) is None


# -------------------------------------------------------- the percentile
def table(reports):
    return panel((r.code, r.day, r.shares[SPECULATORS]) for r in reports)


def test_a_calendar_week_starts_on_monday():
    assert week_of(MONDAY) == week_of(MONDAY + timedelta(days=6)) == week_of(
        MONDAY - timedelta(days=1)) + 1


def test_weekly_then_twice_weekly_reports_still_give_a_three_year_window():
    old = weekly(SP500, [i / 1000 for i in range(200)], TUESDAY)
    twice = [made(day=MONDAY - timedelta(days=7), net=0.29), made(
        day=MONDAY - timedelta(days=5), net=0.0505), made(day=MONDAY, net=0.0605)]
    ranks = table([*old, *twice])
    rank, weeks = ranks.at(SP500, MONDAY)
    # 156 weeks: this one, last week's Wednesday (0.0505), and the 154 weekly
    # ones from 0.046 to 0.199. Monday's 0.29 a week ago isn't its week's last.
    assert weeks == 156
    below = 1 + sum(i / 1000 < 0.0605 for i in range(46, 200))
    assert rank == pytest.approx((below + 0.5) / 156)
    # Wednesday's report then takes Monday's place, and the window holds.
    wednesday = made(day=MONDAY + timedelta(days=2), net=0.25)
    rank, weeks = table([*old, *twice, wednesday]).at(SP500, wednesday.day)
    assert (weeks, rank) == (156, pytest.approx(155.5 / 156))


def test_what_happened_before_the_window_doesnt_count():
    nets = [0.2] * 44 + [0.0] * 155 + [0.1]
    assert table(weekly(SP500, nets, TUESDAY)).at(SP500, TUESDAY)[0] == pytest.approx(155.5 / 156)


def test_ties_count_as_half_below():
    nets = [0.0] * 56 + [0.1] * 99 + [0.1]
    rank, weeks = table(weekly(SP500, nets, TUESDAY)).at(SP500, TUESDAY)
    assert (weeks, rank) == (156, pytest.approx((56 + 100 / 2) / 156))
    flat = table(weekly(SP500, [0.1] * 156, TUESDAY)).at(SP500, TUESDAY)
    assert flat == (0.5, 156)


def test_a_percentile_needs_150_of_the_156_weeks():
    nets = [i / 1000 for i in range(156)]
    full = weekly(SP500, nets, TUESDAY)
    six_missing = [r for i, r in enumerate(full) if not 40 <= i < 46]
    assert table(six_missing).at(SP500, TUESDAY) == (pytest.approx(149.5 / 150), 150)
    seven_missing = [r for i, r in enumerate(full) if not 40 <= i < 47]
    assert table(seven_missing).at(SP500, TUESDAY) == (None, 149)
    assert table(full[-149:]).at(SP500, TUESDAY) == (None, 149)      # too new a market


def test_a_market_with_no_report_this_week_has_no_percentile_this_week():
    gold = weekly(GOLD, [i / 1000 for i in range(156)], TUESDAY)
    both = table([*gold, made(SP500, MONDAY)])
    assert both.at(GOLD, TUESDAY)[0] == pytest.approx(155.5 / 156)
    assert both.at(GOLD, MONDAY)[0] is None
    assert panel([]) is None


# ------------------------------------------------------ how often extreme
def extreme_share(rho: float, series: int = 10_000) -> float:
    """How often the last week of a made-up series is extreme, when each week
    correlates ``rho`` with the one before."""
    rng = np.random.default_rng(7)
    weeks = p.WINDOW + (400 if rho else 0)                   # settled before the window
    x = rng.standard_normal((weeks, series))
    for t in range(1, weeks):
        x[t] += rho * x[t - 1]
    window = x[-p.WINDOW:]
    last = percentiles(window)[0][-1]
    return float(((last <= p.LOW) | (last >= p.HIGH)).mean())


def test_independent_weeks_are_extreme_a_tenth_of_the_time_and_persistent_ones_more():
    assert extreme_share(0.0) == pytest.approx(16 / 156, abs=0.012)
    assert 0.14 < extreme_share(0.96) < extreme_share(0.97) < 0.20


def test_a_usual_week_counts_the_ten_years_before_this_one():
    # Two markets that swing each week never sit at an edge; a third climbs, so
    # it's at its three-year high every week that has a percentile.
    weeks = 156 + 60
    swing = [0.1 if i % 2 else -0.1 for i in range(weeks)]
    climb = [i / 1000 for i in range(weeks)]
    reports = [*weekly(SP500, swing, TUESDAY), *weekly("20974+", swing, TUESDAY),
               *weekly(GOLD, climb, TUESDAY)]
    ranks = table(reports)
    assert usual_extremes(ranks, week_of(TUESDAY)) is None       # 66 weeks with a percentile
    longer = 149 + 151
    reports = weekly(GOLD, [i / 1000 for i in range(longer - 1)] + [0.22], TUESDAY)
    usual = usual_extremes(table(reports), week_of(TUESDAY))
    assert (usual.low, usual.middle, usual.high, usual.weeks) == (1, 1, 1, 150)
    assert not p.is_extreme(table(reports).at(GOLD, TUESDAY)[0])      # this week isn't counted


def test_the_range_holds_nine_weeks_in_ten():
    rng = np.random.default_rng(11)
    counts = rng.integers(0, 21, 522)
    ranks = np.full((523, 50), 0.5)
    for t, n in enumerate(counts):
        ranks[t, :n] = 0.01
    ranks[522] = 0.99                                            # this week, not counted
    usual = usual_extremes(p.Panel(0, tuple(BY_CODE), ranks, ranks, ranks), 522)
    assert usual.weeks == 522 and usual.middle == sorted(counts)[260]
    assert np.mean((counts >= usual.low) & (counts <= usual.high)) >= 0.9


def test_extreme_is_the_bottom_or_top_twentieth():
    assert [p.is_extreme(r) for r in (0.05, 0.051, 0.949, 0.95, None)] == [
        True, False, False, True, False]


def test_the_largest_moves_are_by_size_whichever_way():
    def bought(x):
        return p.Move(TUESDAY, 0.0, x, 0.0, 0, 0)
    moves = {"a": bought(0.01), "b": bought(-0.06), "c": None, "d": bought(0.03), "e": bought(0.0)}
    assert largest_moves(moves, 3) == ["b", "d", "a"] == largest_moves(moves, 9)


# ------------------------------------------------------- the CFTC's reply
# As the CFTC names its columns; every figure is made up and different.
FINANCIAL_ROW = {
    "cftc_contract_market_code": "13874+", "report_date_as_yyyy_mm_dd": "2026-12-21T00:00:00.000",
    "open_interest_all": "1000",
    "dealer_positions_long_all": "101", "dealer_positions_short_all": "202",
    "dealer_positions_spread_all": "11",
    "asset_mgr_positions_long": "303", "asset_mgr_positions_short": "104",
    "asset_mgr_positions_spread": "22",
    "lev_money_positions_long": "155", "lev_money_positions_short": "256",
    "lev_money_positions_spread": "33",
    "other_rept_positions_long": "107", "other_rept_positions_short": "108",
    "other_rept_positions_spread": "44",
    "nonrept_positions_long_all": "224", "nonrept_positions_short_all": "220",
    "conc_net_le_4_tdr_long_all": "6.3", "conc_net_le_4_tdr_short_all": "18.3",
    ":created_at": "2026-12-23T20:30:06.535Z", ":updated_at": "2026-12-24T14:00:00.001Z"}
COMMODITY_ROW = {
    "cftc_contract_market_code": "088691", "report_date_as_yyyy_mm_dd": "2026-12-21T00:00:00.000",
    "open_interest_all": "1000",
    "prod_merc_positions_long": "101", "prod_merc_positions_short": "302",
    "swap_positions_long_all": "203", "swap__positions_short_all": "104",
    "swap__positions_spread_all": "22",
    "m_money_positions_long_all": "255", "m_money_positions_short_all": "156",
    "m_money_positions_spread": "33",
    "other_rept_positions_long": "107", "other_rept_positions_short": "108",
    "other_rept_positions_spread": "44",
    "nonrept_positions_long_all": "235", "nonrept_positions_short_all": "231",
    ":created_at": "2026-12-23T20:30:06.535Z", ":updated_at": "2026-12-23T20:30:06.535Z"}


def test_a_reply_is_read_column_by_column():
    [got], refused = parse_rows(FINANCIAL, [FINANCIAL_ROW])
    assert not refused and (got.code, got.day, got.open_interest) == (SP500, MONDAY, 1000)
    assert got.longs == (101, 303, 155, 107, 224) and got.shorts == (202, 104, 256, 108, 220)
    assert got.spreads == (11, 22, 33, 44, 0)
    assert (got.top_long, got.top_short) == (pytest.approx(0.063), pytest.approx(0.183))
    assert (got.posted, got.changed) == ("2026-12-23T20:30:06.535Z", "2026-12-24T14:00:00.001Z")
    [got], refused = parse_rows(COMMODITY, [COMMODITY_ROW])
    assert not refused and got.longs == (101, 203, 255, 107, 235)
    assert got.shorts == (302, 104, 156, 108, 231) and got.spreads == (0, 22, 33, 44, 0)
    assert got.top_long is None and got.top_short is None         # left out of the row


def test_one_bad_row_is_refused_by_name_and_the_rest_are_kept():
    unbalanced = FINANCIAL_ROW | {"lev_money_positions_long": "200",
                                  "report_date_as_yyyy_mm_dd": "2026-12-14T00:00:00.000"}
    blank = {k: v for k, v in FINANCIAL_ROW.items() if k != "dealer_positions_short_all"}
    others = [FINANCIAL_ROW | change for change in (
        {"open_interest_all": "many"}, {"report_date_as_yyyy_mm_dd": "soon"},
        {":updated_at": "yesterday"}, {"cftc_contract_market_code": "088691"},
        {"conc_net_le_4_tdr_long_all": "x"})]
    kept, refused = parse_rows(FINANCIAL, [unbalanced, FINANCIAL_ROW, blank, *others])
    assert [r.day for r in kept] == [MONDAY] and len(refused) == 7
    assert "S&P 500, 2026-12-14: longs and spreads add up to 1,045" in refused[0]
    assert "dealer_positions_short_all is ''" in refused[1]


def test_when_no_row_can_be_read_its_an_error_and_no_rows_isnt():
    renamed = {k.replace("lev_money", "leveraged"): v for k, v in FINANCIAL_ROW.items()}
    with pytest.raises(CFTCError, match="may have changed its columns.*lev_money_positions_long"):
        parse_rows(FINANCIAL, [renamed, renamed])
    assert parse_rows(FINANCIAL, []) == ([], [])


# ------------------------------------------------------------ the request
def asked(url: str) -> dict[str, str]:
    return dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))


def test_the_request_names_the_markets_and_only_what_changed():
    url = reports_url(FINANCIAL, "2026-12-23T20:30:06.535Z")
    query = asked(url)
    assert "/yw9f-hn96.json?" in url and "/kh3c-gbw2.json?" in reports_url(COMMODITY)
    assert "'13874+'" in query["$where"] and "%2B" in url         # a bare + would be a space
    assert "088691" not in query["$where"]
    assert query["$where"].endswith(":updated_at >= '2026-12-23T20:30:06.535Z'")
    assert ":updated_at >=" not in asked(reports_url(FINANCIAL))["$where"]
    wanted = set(FINANCIAL_ROW)
    assert set(query["$select"].split(",")) == wanted
    assert set(asked(reports_url(COMMODITY))["$select"].split(",")) == set(COMMODITY_ROW) | {
        "conc_net_le_4_tdr_long_all", "conc_net_le_4_tdr_short_all"}
    with pytest.raises(CFTCError):
        reports_url(FINANCIAL, "2026-12-23' or 1=1")


class Opener:
    """Stands in for ``urlopen``: each call takes the next answer, bytes or an
    exception."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.requests = []

    def __call__(self, request, timeout):
        self.requests.append(request)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return io.BytesIO(answer)


def refusal(code: int, body: bytes = b"") -> urllib.error.HTTPError:
    return urllib.error.HTTPError("https://example.invalid", code, "no", {}, io.BytesIO(body))


def test_a_full_page_asks_for_the_next(monkeypatch):
    monkeypatch.setattr(cftc, "PAGE", 2)
    rows = [reply(made(day=MONDAY - timedelta(days=7 * i))) for i in range(5)]
    opener = Opener(*(json.dumps(part).encode() for part in (rows[:2], rows[2:4], rows[4:])))
    assert CFTCClient(opener=opener).rows(FINANCIAL) == rows
    assert [asked(r.full_url)["$offset"] for r in opener.requests] == ["0", "2", "4"]
    # Nothing about you goes with it.
    assert opener.requests[0].headers == {"User-agent": "QuantHub/1.0 (personal research)"}


@pytest.mark.parametrize("answer, said", [
    (refusal(429), r"too many requests \(HTTP 429\): wait"),
    (refusal(503), r"returned HTTP 503$"),
    (refusal(400, b'{"message": "No such column: x"}'), r"HTTP 400: No such column: x"),
    (urllib.error.URLError("no route"), "couldn't reach the CFTC: no route"),
    (TimeoutError("timed out"), "couldn't reach the CFTC: timed out"),
    (http.client.IncompleteRead(b"["), "couldn't reach the CFTC: IncompleteRead"),
    (b"<html>maintenance</html>", "isn't its report data"),
    (b'{"error": true}', "isn't its report data"),
])
def test_every_failure_says_why_and_isnt_retried(answer, said):
    opener = Opener(answer)
    with pytest.raises(CFTCError, match=said):
        CFTCClient(opener=opener).rows(FINANCIAL)
    assert len(opener.requests) == 1
