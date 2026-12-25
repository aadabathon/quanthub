"""CALC (D193): the parser, the percent rules, each formula against the
identity or its definition, and the closes. All prices are made up."""

import math
import random
import time
from datetime import date, timedelta

import numpy as np
import pytest

from quant_hub.data import calc
from quant_hub.data.calc import (
    FUNCTIONS,
    CalcError,
    Close,
    Closes,
    calculate,
    help_lines,
)

TODAY = date(2026, 12, 24)                         # a Thursday; Wednesday's close is the last
CLOSES = Closes([Close("MSFT", 440.0, date(2026, 12, 23)), Close("SPY", 700.0, date(2026, 12, 22)),
                 Close("AAPL", 300.0, date(2026, 12, 2)), Close("BF.B", 30.0, date(2026, 12, 23))])


def work(text, today=TODAY):
    return calculate(text, CLOSES, today)


def value(text):
    (answer,) = work(text).answers
    return answer.value


def refused(text):
    with pytest.raises(CalcError) as said:
        work(text)
    return str(said.value)


# -- the grammar -----------------------------------------------------------
@pytest.mark.parametrize("text, expected", [
    ("1+2*3", 7), ("(1+2)*3", 9), ("10-4-3", 3), ("100/10/5", 2), ("-2^2", -4), ("(-2)^2", 4),
    ("2^3^2", 512), ("2^-1", 0.5), ("2*-3", -6), ("--3", 3), ("+3", 3), (".5*4", 2),
    ("1,234,567.5+0.5", 1234568), ("$440 − 4", 436), ("6×7÷2", 21), ("  8 /  2 ", 4),
    ("sqrt(16)+LN(exp(2))", 6),
])
def test_arithmetic_reads_as_on_paper(text, expected):
    assert value(text) == pytest.approx(expected, rel=1e-14)


def test_random_sums_agree_with_python():
    # Python works these out for the test; the app never does.
    rng = random.Random(3)

    def make(depth):
        if depth == 0 or rng.random() < 0.2:
            return str(rng.choice([rng.randint(1, 99), round(rng.uniform(0.1, 9), 3)]))
        a, b = make(depth - 1), make(depth - 1)
        return rng.choice([f"({a}+{b})", f"{a}*{b}", f"({a}-{b})", f"({a})/({b}+100)", f"-{a}",
                           f"({a}+1)^2"])
    for _ in range(400):
        text = make(4)
        if len(text) <= calc.MAX_LENGTH:
            assert value(text) == pytest.approx(eval(text.replace("^", "**")), rel=1e-9, abs=1e-9)


@pytest.mark.parametrize("text, said", [
    ("", "Type a sum"), ("2+", "isn't finished"), ("(2+3", "( without its )"),
    ("2+3)", ") without its ("), ("2 3", "Something is missing before “3”"),
    ("*2", "missing before “*”"), ("2**3", "missing before “*”"), ("1/0", "divides by zero"),
    ("0^-1", "divides by zero"), ("5/(2-2)", "divides by zero"),
    ("(-8)^(1/3)", "no fractional power"), ("sqrt(-1)", "no square root"),
    ("ln(0)", "above zero"), ("MSFT%", "right after a number"), ("10%%", "right after a number"),
    ("1,00", "comma groups thousands"), ("1e6", "missing before “e6”"),
    ("foo(2)", "No function foo"), ("pmt", "pmt(rate, periods, pv, [fv], [type])"),
    ("pmt(", "the payment a period"), ("sqrt()", "sqrt(x): the square root"),
    ("sqrt(1,2)", "sqrt(x)"), ("sqrt(2 3)", "Can't read “3” there"), ("2;3", "Can't read “;”"),
    ("__import__('os')", "Can't read “_”"), ("MSFT.close", "No recent close is stored for MSFT.CLOSE"),
    ("().__class__", "Can't read “.”"), ("()", "missing before “)”"), ("[1]", "Can't read “[”"), ("\u0663", "Can't read"),
    ("lambda:0", "Can't read “:”"), ("exec(1)", "No function exec"), ("eval(1)", "No function eval"),
])
def test_text_with_no_answer_says_why(text, said):
    assert said in refused(text)


def test_any_text_gives_an_answer_or_a_reason_and_never_an_error():
    rng = random.Random(5)
    pieces = ["1", "2.5", "10%", "%", "MSFT", "SPY", "zz", "(", ")", ",", "+", "-", "*", "/", "^",
              "pmt(", "rate(", "nper(", "sqrt(", "shares(", " ", ".", "$", "'", "_", "é", "0",
              "99999", "\n", "1,000"]
    answered = 0
    for _ in range(6000):
        text = "".join(rng.choice(pieces) for _ in range(rng.randint(1, 9)))
        try:
            result = work(text)
        except CalcError as said:
            assert str(said)
        else:
            answered += 1
            assert all(math.isfinite(a.value) and a.shown for a in result.answers), text
    assert answered > 200


# -- the limits ------------------------------------------------------------
def test_the_limits_hold_and_nothing_takes_long():
    start = time.perf_counter()
    assert "at most 200 characters" in refused("1+" * 100 + "1")
    assert "20 deep" in refused("(" * 21 + "1" + ")" * 21)
    assert "20 deep" in refused("-" * 25 + "1") and "20 deep" in refused("2^" * 25 + "1")
    assert "20 deep" in refused("sqrt(" * 21 + "1" + ")" * 21)
    assert value("(" * 19 + "1" + ")" * 19) == 1
    assert "at most 100,000" in refused("9^9^9") and "at most 100,000" in refused("1.1^-100001")
    assert "too large" in refused("9^99999") and "too large" in refused("9" * 150 + "^9")
    assert "too large" in refused("exp(701)") and "too large" in refused("1" + "0" * 190 + "*9^150")
    assert "At most 100,000 periods" in refused("fv(1%, 1000000, -1)")
    assert value("1.0000001^100000") == pytest.approx(math.exp(0.01), rel=1e-6)
    assert value("rate(100000, -1, 1, 1)") == pytest.approx(1)      # 1 now for 1 a period
    assert time.perf_counter() - start < 1.0


def test_no_part_of_it_runs_text_as_python():
    import ast
    import inspect
    names = {node.id for node in ast.walk(ast.parse(inspect.getsource(calc)))
             if isinstance(node, ast.Name)}
    assert not names & {"eval", "exec", "compile", "getattr", "__import__", "globals"}


# -- percents --------------------------------------------------------------
@pytest.mark.parametrize("text, expected, reading", [
    ("MSFT-10%", 396, "440.00 − 10% of 440.00"),
    ("440+5%", 462, "440 + 5% of 440"),
    ("440-10%-10%", 356.4, "440 − 10% of 440 − 10% of 396"),
    ("5%+3%", 0.08, "5% + 3%"),
    ("440-(5%+3%)", 404.8, "440 − (5% + 3%) of 440"),
    ("10%", 0.10, "10%"), ("200*10%", 20, "200 × 10%"), ("50/10%", 500, "50 ÷ 10%"),
    ("440*(1-10%)", 396, "440 × (1 − 10% of 1)"),
    ("1+ear(12%,12)", 1.12682503, "1 + ear(12%, 12)"),
    ("ear(12%,12)-12%", 0.0068250301319698, "ear(12%, 12) − 12%"),
    ("MSFT-5%*MSFT", 418, "440.00 − 5% × 440.00"),
])
def test_a_percent_after_plus_or_minus_is_of_whats_before_it(text, expected, reading):
    (answer,) = work(text).answers
    assert answer.value == pytest.approx(expected, rel=1e-8) and answer.reading == reading


def test_a_percent_that_could_be_either_is_refused_with_both_ways_to_write_it():
    assert refused("rate(24,-500,10000)*12-5%") == (
        "5% of what? Multiply by (1−5%) to take it of what's before it, or write 0.05 to "
        "subtract it")
    assert "of what?" in refused("MSFT-regain(20%)")
    assert value("MSFT*(1-regain(20%))") == pytest.approx(330)


# -- the money functions ---------------------------------------------------
def worth(r, n, pmt, pv, fv, b=0):
    """The identity's left side, and the size of its parts."""
    growth = (1 + r) ** n
    paid = pmt * n if r == 0 else pmt * (1 + r * b) * (growth - 1) / r
    return pv * growth + paid + fv, abs(pv * growth) + abs(paid) + abs(fv)


def test_each_solves_the_identity():
    rng = random.Random(1)
    solved = 0
    for _ in range(1500):
        r, n, b = rng.choice([0, rng.uniform(-0.02, 0.05)]), rng.randint(1, 400), rng.randint(0, 1)
        pmt, pv = rng.uniform(-1e3, 1e3), rng.uniform(-1e5, 1e5)
        fv = rng.choice([0, rng.uniform(-1e5, 1e5)])
        cases = [(r, n, pmt, pv, calc.fv(r, n, pmt, pv, b)), (r, n, pmt, calc.pv(r, n, pmt, fv, b), fv),
                 (r, n, calc.pmt(r, n, pv, fv, b), pv, fv)]
        try:
            cases.append((r, calc.nper(r, pmt, pv, fv, b), pmt, pv, fv))
            solved += 1
        except CalcError:
            pass
        for case in cases:
            left, size = worth(*case, b)
            assert abs(left) <= 1e-9 * size, (case, b)
    assert solved > 300


def test_a_tiny_rate_keeps_its_digits():
    assert calc.pmt(1e-12, 360, 3600) == pytest.approx(-10, rel=1e-9)
    assert calc.pmt(0, 360, 3600) == -10


@pytest.mark.parametrize("text, shown", [
    ("pmt(6%/12, 360, 200000)", "−1,199.10"),
    ("nper(9%/12, -500, 10000)", "21.7503"),
    ("rate(24, -500, 10000)*12", "0.1816, or 18.16%"),
    ("ear(6%, 12)", "0.0617, or 6.17%"), ("annual(5%, 90)", "0.2188, or 21.88%"),
    ("cagr(100, 150, 3)", "0.1447, or 14.47%"), ("regain(20%)", "0.25, or 25%"),
    ("hitrate(60, 40)", "0.4, or 40%"), ("shares(500, 440, 396)", "11"),
    ("1.2%*sqrt(252)", "0.1905, or 19.05%"), ("MSFT-10%", "396.00"),
])
def test_the_designs_examples(text, shown):
    assert [a.shown for a in work(text).answers] == [shown]


def test_rate_gives_both_rates_that_fit():
    result = work("rate(8, -300, 1000, 1200)")
    assert [a.shown for a in result.answers] == ["−0.1412, or −14.12%", "0.1232, or 12.32%"]
    assert result.notes[0].startswith("Two rates fit")
    for answer in result.answers:
        left, size = worth(answer.value, 8, -300, 1000, 1200)
        assert abs(left) < 1e-9 * size
    twice = work("rate(8, -300, 1000, 1200)*12")
    assert twice.answers[1].value == pytest.approx(12 * result.answers[1].value)
    assert "one at a time" in refused("rate(8,-300,1000,1200)+rate(8,-300,1000,1200)")


def test_rate_finds_every_root_the_polynomial_has():
    # numpy's roots of the flows, by another method entirely.
    rng, found = random.Random(2), {0: 0, 1: 0, 2: 0}
    for _ in range(600):
        n, b = rng.randint(1, 14), rng.randint(0, 1)
        pmt, pv = rng.uniform(-10, 10), rng.uniform(-60, 60)
        fv = rng.choice([0, rng.uniform(-90, 90)])
        flows = np.zeros(n + 1)
        flows[0] += pv
        flows[n] += fv
        flows[1 - b:n + 1 - b] += pmt
        wanted = sorted(1 / x.real - 1 for x in np.roots(flows[::-1])
                        if abs(x.imag) < 1e-9 and x.real > 0)
        try:
            got = calc.rate(n, pmt, pv, fv, b)
        except CalcError:
            got = ()
        got = got if isinstance(got, tuple) else (got,)
        assert got == pytest.approx(wanted, rel=1e-6, abs=1e-7), (n, pmt, pv, fv, b)
        found[len(got)] += 1
    assert min(found.values()) > 10


def test_what_never_balances_says_so():
    assert refused("nper(9%/12, -50, 10000)") == (
        "No answer: 50.00 a period never covers the 75.00 of interest")
    assert "never balance" in refused("nper(1%, 100, 1000)")
    assert "nothing changes" in refused("nper(0, 0, 100)")
    assert refused("rate(12, -100, -1000)").startswith("No rate fits: some money has to come in")
    assert "whole number" in refused("rate(2.5, -100, 200)")
    assert "above -100%" in refused("fv(-100%, 2, 1)") and "type is 1" in refused("pmt(1%,2,3,0,2)")


def test_what_an_answer_assumes_is_said():
    assert work("annual(5%, 90)").notes == ("It assumes the rest of the year repeats these days",)
    assert work("annual(5%, 400)").notes == ()
    assert work("shares(500, 440, 396)").notes == (
        "It assumes you get out at your exit, and a stock can open past it",)
    assert "The rate is 600% a period" in work("pmt(6, 3, 100)").notes[0]
    assert refused("pmt(6, 360, 200000)") == "The rate is 600% a period: 6 is 600%, and 6% is 0.06"


def test_the_others_say_what_they_need():
    for text in ("ear(6%, 0)", "annual(-100%, 9)", "cagr(0, 1, 1)", "regain(20)", "regain(100%)",
                 "hitrate(60, -40)", "shares(500, 440, 440)", "shares(-1, 440, 396)"):
        assert "need" in refused(text), text
    assert value("shares(0.3, 1, 0.9)") == 3               # floats: 2.9999999999999996
    assert value("shares(500, 396, 440)") == 11            # a short's exit is above


def test_commas_inside_a_function():
    assert refused("pmt(1%, 360, 200,000)").startswith("Commas separate inside pmt( )")
    assert refused("sqrt(1,000)").startswith("Commas separate inside sqrt( )")
    assert refused("shares(5,000, 440, 396)").startswith("Commas separate inside shares( )")
    assert value("cagr(100,150,3)") == value("cagr(100, 150, 3)")
    assert value("pmt(1%, 360, 200, 100)") != value("pmt(1%, 360, 200)")
    assert "put a space after each comma" in refused("pmt(1%,360,200,100)")
    assert value("(1,000)*sqrt(4)+1,000") == 3000


# -- the closes ------------------------------------------------------------
def test_a_ticker_is_its_close_with_its_day():
    result = work("msft*2")
    assert result.answers[0].shown == "880.00" and result.answers[0].copied == "880"
    assert result.notes == ("MSFT closed at 440.00 on 2026-12-23",)
    assert work("SPY+0").notes == ("SPY closed at 700.00 on 2026-12-22, 1 session ago",)
    assert work("MSFT-MSFT+MSFT").notes == ("MSFT closed at 440.00 on 2026-12-23",)     # once
    assert work("MSFT/SPY").answers[0].shown == "0.6286, or 62.86%"
    assert work("10000/MSFT").answers[0].shown == "22.7273"       # shares, not dollars
    assert value("shares(500, MSFT, MSFT-10%)") == 11


def test_an_unknown_ticker_and_an_old_close_give_no_number():
    assert refused("ZZZZ*2") == ("No recent close is stored for ZZZZ: fetch the latest on Movers, "
                                 "or type its price")
    assert refused("AAPL*2") == ("AAPL's newest stored close is 15 sessions old (300.00 on "
                                 "2026-12-02): fetch the latest on Movers, or type its price")
    # Five finished sessions behind is the last that's used. Neither holiday
    # nor weekend is one, and nor is today, whose close comes tonight.
    assert work("MSFT", date(2026, 12, 31)).notes[0].endswith(", 4 sessions ago")
    assert work("MSFT", date(2027, 1, 4)).notes[0].endswith(", 5 sessions ago")
    with pytest.raises(CalcError, match="6 sessions old"):
        work("MSFT", date(2027, 1, 5))


def test_closes_are_found_by_either_spelling_and_the_newest_wins():
    day = date(2026, 12, 23)
    closes = Closes([Close("BF.B", 30, day), Close("BF-B", 29, day - timedelta(1)),
                     Close("ABCpD", 25, day), Close("ABCPD", 90, day),
                     Close("XYZpA", 26, day), Close("OLD", 5, day), Close("OLD", 6, day)])
    assert [closes(t).price for t in ("BF.B", "bf.b", "bfb", "BF-B")] == [30] * 4
    assert closes("ABCpD").price == 25 and closes("ABCPD").price == closes("abcpd").price == 90
    assert closes("xyzpa").price == 26 and closes("OLD").price == 5 and closes("nope") is None
    # A warrant in either list's spelling is one stock, and a small r isn't a right's.
    either = Closes([Close("ABC.WS", 1, day - timedelta(1)), Close("ABC-WT", 2, day),
                     Close("CAR", 80, day), Close("TpC", 21, day), Close("TPC", 50, day)])
    assert [either(t).price for t in ("ABC.WS", "abc.ws", "ABC-WT", "abcwt")] == [2] * 4
    assert either("car").price == 80 and either("ABC") is None
    assert (either("TpC").price, either("TPC").price, either("tpc").price) == (21, 50, 50)
    # Two that differ by a small letter, typed as neither: not a guess.
    unsure = Closes([Close("ABCpD", 25, day), Close("ABcPD", 90, day)])
    assert unsure("abcpd") is None
    assert len(Closes()) == 0 and Closes()("MSFT") is None
    assert value("BF.B*2") == 60


# -- what's shown ----------------------------------------------------------
@pytest.mark.parametrize("text, shown, copied", [
    ("1/3", "0.3333, or 33.33%", "0.333333333333"), ("1000/3", "333.3333", "333.333333333"),
    ("1234567/2", "617,283.50", "617283.5"), ("1234*1000", "1,234,000", "1234000"),
    ("5", "5", "5"), ("1-1", "0", "0"), ("-5%", "−0.05, or −5%", "-0.05"),
    ("0.1+0.2", "0.3, or 30%", "0.3"), ("1/100000", "1e−05, or 0.001%", "1e-05"),
    ("150%", "1.50, or 150%", "1.5"), ("2^60", "1.15292e+18", "1.15292150461e+18"),
    ("MSFT/1000", "0.4400", "0.44"),
])
def test_an_answer_as_shown_and_as_copied(text, shown, copied):
    (answer,) = work(text).answers
    assert (answer.shown, answer.copied) == (shown, copied)


def test_the_help_lists_every_function_with_what_it_takes():
    first, *lines = help_lines()
    assert first == "Type a sum, such as MSFT-10% or 1.2%*sqrt(252)"
    assert [line.split("(")[0] for line in lines] == list(FUNCTIONS)
    assert lines[0] == "pmt(rate, periods, pv, [fv], [type]): the payment a period"
