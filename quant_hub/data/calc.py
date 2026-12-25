"""CALC: a sum typed in Ctrl+K, with your stocks' last closes (D193;
``docs/godel-last-design.md``, section 4).

``calculate("MSFT-10%", close_of, today)`` gives the answer, the sum as it
was read, which close it used and from which day. Text that can't be worked
out raises ``CalcError``, which says why; it never gives a number instead.

1. What a sum is
----------------
Numbers, tickers, ``+ - * / ^ ( )``, ``%`` after a number, and the
functions in ``FUNCTIONS``. A name before ``(`` is a function, and any other
is a ticker. The text is never run as Python: the parser below knows this
grammar and nothing else::

    sum     = product (("+" | "-") product)*
    product = signed (("*" | "/") signed)*
    signed  = ("+" | "-") signed | power
    power   = item ("^" signed)?              so -2^2 is -(2^2), and 2^3^2 is 2^(3^2)
    item    = number "%"? | ticker | "(" sum ")" | name "(" sum ("," sum)* ")"

**Limits:** ``MAX_LENGTH`` characters, ``MAX_DEPTH`` levels of nesting, and
exponents to ``MAX_EXPONENT``. The numbers are floats, so no sum can take
long or fill the memory.

**A share class** takes a dot, BF.B, since BF-B is a sum here.

**Commas** group thousands outside a function and separate inside one.
``pmt(1%, 360, 200,000)`` could be read both ways, so it's refused.

2. Percents
-----------
``10%`` is 0.10. Three rules say what it does after + or −:

- **After a number, it's of that number:** 440 − 10% is 440 − 44.
- **After another percent, or a rate a function gave, it adds:** 5% + 3%
  is 8%.
- **Where it could be either, it's refused,** and the message says how to
  write each: a percent after one that was multiplied (``rate(…)*12 - 5%``),
  or a function's rate after a price (``MSFT - regain(20%)``).

3. The money functions
----------------------
For a rate r a period over n periods, with money you receive positive and
money you pay negative (Excel's signs, order and defaults):

    PV·(1+r)ⁿ + PMT·k·((1+r)ⁿ − 1)/r + FV = 0,    k = 1 + r·b

b is 1 when payments come at the start of each period, else 0. At r = 0 it
is PV + PMT·n + FV = 0. ``fv``, ``pv`` and ``pmt`` solve it directly, and

    (1+r)ⁿ = (PMT·k − FV·r) / (PMT·k + PV·r)

gives ``nper``, which has no answer when the right side isn't positive: the
payments never cover the interest.

**rate** has no formula. Divided by (1+r)ⁿ, with x = 1/(1+r), the identity
is a polynomial whose coefficients are the cash flows in order. By
Descartes' rule it has at most as many positive roots as the flows change
sign, and level payments change sign at most twice. So:

- **no change:** no rate fits;
- **one:** exactly one rate, found by bisection;
- **two:** none or two. The two outer flows have one sign and the payments
  the other, so the value falls and then rises in x. A point below zero is
  found by closing in on the lowest, then a rate each side of it by
  bisection. **Both are answers,** and both are given.

4. The others
-------------
- ``ear(a, m)``: (1 + a/m)^m − 1, a yearly rate compounded m times;
- ``annual(R, days)``: (1 + R)^(365/days) − 1;
- ``cagr(start, end, years)``: (end/start)^(1/years) − 1;
- ``regain(L)``: L/(1 − L), the gain that undoes a loss L;
- ``hitrate(win, loss)``: loss/(win + loss), the share of trades that must
  win to break even;
- ``shares(risk, entry, exit)``: risk/|entry − exit|, rounded down.

5. The closes
-------------
A ticker is its newest stored close, as traded: never live, never fetched.
More than ``FRESH`` finished sessions old, it's refused, because the price
may have moved or the ticker changed hands. ``Closes`` finds it as Ctrl+K
finds a name (``data/names.as_ticker``): BF.B, BF-B or bfb, a warrant's .WS
or -WT. Two that differ only by a small letter (a preferred's p, TpC and
TPC) are told apart by the letters typed, or not found.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field, replace
from datetime import date, timedelta

from quant_hub.data.alerts import price
from quant_hub.data.names import as_ticker, sec_spelling, squash
from quant_hub.data.trading_calendar import trading_days

MAX_LENGTH, MAX_DEPTH, MAX_EXPONENT = 200, 20, 100_000
FRESH = 5                    # finished sessions a close may be behind

# What a value is, which says what a percent after it means (section 2).
NUMBER, PERCENT, RATE, SCALED = "number", "percent", "rate", "a percent times something"


class CalcError(ValueError):
    """Why the text has no answer."""


@dataclass(frozen=True)
class Close:
    """A ticker's newest stored close, as traded."""

    ticker: str
    price: float
    day: date


class Closes:
    """Every ticker's newest stored close, found by the text typed
    (section 5)."""

    def __init__(self, closes: Iterable[Close] = ()) -> None:
        self._exact: dict[str, Close] = {}
        for close in closes:
            key = sec_spelling(close.ticker)         # one stock, whichever list spelled it
            if key not in self._exact or close.day > self._exact[key].day:
                self._exact[key] = close
        self._any: dict[str, Close | None] = {}
        for key, close in self._exact.items():
            low = squash(key)
            self._any[low] = None if low in self._any else close

    def __len__(self) -> int:
        return len(self._exact)

    def __call__(self, name: str) -> Close | None:
        return (self._exact.get(sec_spelling(name)) or self._exact.get(sec_spelling(name.upper()))
                or self._any.get(as_ticker(name)))


@dataclass(frozen=True)
class Answer:
    value: float
    shown: str                 # "396.00", "0.1905, or 19.05%"
    reading: str               # the sum as it was read: "440.00 − 10% of 440.00"

    @property
    def copied(self) -> str:
        """The number alone, to twelve figures, for a spreadsheet."""
        return f"{self.value:.12g}"


@dataclass(frozen=True)
class Result:
    """The answer, or two when ``rate`` has two, and what to know of it."""

    answers: tuple[Answer, ...]
    notes: tuple[str, ...] = ()


def calculate(text: str, close_of: Callable[[str], Close | None], today: date) -> Result:
    """Work out ``text`` (module docstring). ``close_of`` gives a ticker's
    newest stored close, or None."""
    if len(text) > MAX_LENGTH:
        raise CalcError(f"A sum has at most {MAX_LENGTH} characters")
    answers, notes = [], []
    parser = _Parser(_tokens(text), close_of, today)
    for root in (0, 1):
        value = parser.run(root)
        answers.append(Answer(value.x, _shown(value), value.text))
        notes += [n for n in parser.notes if n not in notes]
        if not parser.two:
            break
    if len(answers) == 2:
        notes.insert(0, "Two rates fit these payments, so there are two answers")
    return Result(tuple(answers), tuple(notes))


# ------------------------------------------------------------------ the text
_NUMBER = r"\d+(?:\.\d+)?|\.\d+"
_TOKEN = re.compile(rf"\s*(?:(?P<number>{_NUMBER})|(?P<name>[A-Za-z][A-Za-z0-9]*(?:\.[A-Za-z]+)*)"
                    r"|(?P<sign>[-+*/^%(),]))", re.ASCII)
_GROUPED = re.compile(r"\s*(?P<number>\d{1,3}(?:,\d{3})+(?:\.\d+)?)(?![\d,])", re.ASCII)
_TIGHT = re.compile(r"(?<![\d.])\d{1,3}(?:,\d{3})+(?!\d)", re.ASCII)      # "200,000"
_ASK = "Type a sum, such as MSFT-10% or 1.2%*sqrt(252)"
_PERCENT = "% goes right after a number, as in 10%"
_TYPED = str.maketrans({"\u2212": "-", "\u2013": "-", "\u00d7": "*", "\u00f7": "/",
                        "\u00a0": " "})                    # as pasted from a page


@dataclass(frozen=True)
class _Token:
    kind: str                  # "number", "name" or the sign itself; "" at the end
    text: str = ""
    tight: bool = False        # a comma that could group thousands


def _tokens(text: str) -> list[_Token]:
    text = re.sub(r"\$(?=\s*[\d.])", " ", text.translate(_TYPED)).rstrip()
    tight = {i for m in _TIGHT.finditer(text) for i in range(*m.span()) if text[i] == ","}
    found: list[_Token] = []
    functions: list[bool] = []                    # for each open "(": is it a function's?
    at = 0
    while at < len(text):
        match = (None if any(functions) else _GROUPED.match(text, at)) or _TOKEN.match(text, at)
        if match is None:
            raise CalcError(f"Can't read \u201c{text[at:].lstrip()[0]}\u201d: a sum has numbers, "
                            "tickers, + - * / ^ % and ( )")
        kind = match.lastgroup
        what = match.group(kind)
        if what == "(":
            functions.append(bool(found) and found[-1].kind == "name")
        elif what == ")" and functions:
            functions.pop()
        found.append(_Token(what if kind == "sign" else kind, what,
                            what == "," and match.end() - 1 in tight))
        at = match.end()
    return found


# ---------------------------------------------------------------- the parser
@dataclass(frozen=True)
class _Value:
    x: float
    text: str
    kind: str = NUMBER
    priced: bool = False       # in dollars a share, so shown in cents
    power: bool = False        # "a^b", which a minus before it brackets


@dataclass
class _Parser:
    tokens: list[_Token]
    close_of: Callable[[str], Close | None]
    today: date
    notes: list[str] = field(default_factory=list)
    root: int = 0              # which of rate's answers to use, when it has two
    two: bool = False
    at: int = 0
    depth: int = 0

    def run(self, root: int) -> _Value:
        self.at, self.depth, self.root, self.two, self.notes = 0, 0, root, False, []
        if not self.tokens:
            raise CalcError(_ASK)
        value = self._sum()
        if self.next.kind:
            raise CalcError(_PERCENT if self.next.kind == "%" else
                            "There's a ) without its (" if self.next.kind == ")" else
                            "A comma groups thousands, as in 1,000, or separates inside a "
                            "function" if self.next.kind == "," else
                            f"Something is missing before \u201c{self.next.text}\u201d: + - * or /")
        return value

    @property
    def next(self) -> _Token:
        return self.tokens[self.at] if self.at < len(self.tokens) else _Token("")

    def _take(self, *kinds: str) -> _Token | None:
        token = self.next
        if token.kind not in kinds:
            return None
        self.at += 1
        return token

    def _deeper(self, parse: Callable[[], _Value]) -> _Value:
        self.depth += 1
        if self.depth > MAX_DEPTH:
            raise CalcError(f"That's nested more than {MAX_DEPTH} deep")
        value = parse()
        self.depth -= 1
        return value

    def _sum(self) -> _Value:
        value = self._product()
        while sign := self._take("+", "-"):
            value = _add(value, self._product(), 1.0 if sign.kind == "+" else -1.0)
        return value

    def _product(self) -> _Value:
        value = self._signed()
        while sign := self._take("*", "/"):
            by = self._signed()
            if sign.kind == "/" and by.x == 0.0:
                raise CalcError("That divides by zero")
            times = sign.kind == "*"
            value = _Value(_finite(value.x * by.x if times else value.x / by.x),
                           f"{value.text} {'×' if times else '÷'} {by.text}",
                           NUMBER if value.kind == by.kind == NUMBER else SCALED,
                           value.priced or by.priced if times else value.priced and not by.priced)
        return value

    def _signed(self) -> _Value:
        sign = self._take("+", "-")
        if sign is None:
            return self._power()
        value = self._deeper(self._signed)
        if sign.kind == "+":
            return value
        text = f"({value.text})" if value.power else value.text
        return replace(value, x=-value.x, text=f"−{text}", power=False)

    def _power(self) -> _Value:
        base = self._item()
        if self._take("^") is None:
            return base
        by = self._deeper(self._signed)
        if abs(by.x) > MAX_EXPONENT:
            raise CalcError(f"An exponent is at most {MAX_EXPONENT:,}")
        return _Value(_power(base.x, by.x), f"{base.text}^{by.text}",
                      NUMBER if base.kind == NUMBER else SCALED, base.priced, power=True)

    def _item(self) -> _Value:
        if token := self._take("number"):
            x = _finite(float(token.text.replace(",", "")))
            if self._take("%"):
                return _Value(x / 100.0, f"{token.text}%", PERCENT)
            return _Value(x, token.text)
        if token := self._take("name"):
            return self._call(token.text) if self._take("(") else self._ticker(token.text)
        if self._take("("):
            value = self._deeper(self._sum)
            if self._take(")") is None:
                raise CalcError("There's a ( without its )" if not self.next.kind else
                                f"Can't read \u201c{self.next.text}\u201d there")
            return replace(value, text=f"({value.text})", power=False)
        if not self.next.kind:
            raise CalcError("The sum isn't finished")
        raise CalcError(_PERCENT if self.next.kind == "%" else
                        f"A number or a ticker is missing before \u201c{self.next.text}\u201d")

    def _ticker(self, name: str) -> _Value:
        close = self.close_of(name)
        if close is None:
            if name.lower() in FUNCTIONS:
                raise CalcError(FUNCTIONS[name.lower()].usage(name.lower()))
            raise CalcError(f"No recent close is stored for {name.upper()}: fetch the latest on Movers, "
                            "or type its price")
        behind = sessions_behind(close.day, self.today)
        if behind > FRESH:
            raise CalcError(f"{close.ticker}'s newest stored close is {behind} sessions old "
                            f"({price(close.price)} on {close.day}): fetch the latest on Movers, "
                            "or type its price")
        self._note(f"{close.ticker} closed at {price(close.price)} on {close.day}" + (
            f", {behind} session{'' if behind == 1 else 's'} ago" if behind else ""))
        return _Value(close.price, price(close.price), priced=True)

    def _call(self, name: str) -> _Value:
        function = FUNCTIONS.get(name.lower())
        if function is None:
            raise CalcError(f"No function {name}: there's {', '.join(FUNCTIONS)}")
        name, usage = name.lower(), function.usage(name.lower())
        args, tight = [], 0
        while not self._take(")"):
            if args:
                comma = self._take(",")
                if comma is None:
                    raise CalcError(usage if not self.next.kind else
                                    f"Can't read \u201c{self.next.text}\u201d there: {usage}")
                tight += comma.tight
            if not self.next.kind:
                raise CalcError(usage)
            args.append(self._deeper(self._sum))
        if any(function.fits(len(args) - n) for n in range(1, tight + 1)):
            raise CalcError(f"Commas separate inside {name}( ), so write 200000, not 200,000, or "
                            "put a space after each comma")
        if not function.fits(len(args)):
            raise CalcError(usage)
        given = [a.x for a in args]
        note = function.note(*given)
        try:
            found = function.work(*given)
        except OverflowError:
            found = math.inf
        if found in (math.inf, -math.inf):
            raise CalcError(note or "That's too large to work out")
        if isinstance(found, tuple):                       # rate's two answers
            if self.two:
                raise CalcError("Two rates here have two answers each: work out one at a time")
            self.two, found = True, found[self.root]
        self._note(note)
        return _Value(_finite(found), f"{name}({', '.join(a.text for a in args)})", function.kind,
                      function.money)

    def _note(self, note: str) -> None:
        if note and note not in self.notes:
            self.notes.append(note)


def _add(a: _Value, b: _Value, sign: float) -> _Value:
    """a ± b, by section 2's rules for a percent."""
    mark = "+" if sign > 0 else "−"
    if (b.kind == PERCENT and a.kind == SCALED
            or b.kind == RATE and (a.priced or a.kind == NUMBER and a.x != 1.0)):
        raise CalcError(f"{b.text} of what? Multiply by (1{mark}{b.text}) to take it of what's "
                        f"before it, or write {plain(b.x)} to {'add' if sign > 0 else 'subtract'} "
                        "it")
    if b.kind == PERCENT and a.kind == NUMBER:
        return _Value(_finite(a.x + sign * b.x * a.x),
                      f"{a.text} {mark} {b.text} of {_number(a.x, a.priced)}", priced=a.priced)
    kinds = {a.kind, b.kind}
    kind = (NUMBER if NUMBER in kinds else SCALED if SCALED in kinds else
            RATE if RATE in kinds else PERCENT)
    return _Value(_finite(a.x + sign * b.x), f"{a.text} {mark} {b.text}", kind,
                  a.priced or b.priced)


def sessions_behind(day: date, today: date) -> int:
    """Finished sessions after ``day``. Today's doesn't count: it may still
    be open, and its closes come that evening."""
    return len(trading_days(day + timedelta(days=1), today - timedelta(days=1)))


# --------------------------------------------------------------- the numbers
def _finite(x: float) -> float:
    if not math.isfinite(x):
        raise CalcError("That's too large to work out")
    return x


def _power(base: float, by: float) -> float:
    if base < 0.0 and by != int(by):
        raise CalcError("A negative number has no fractional power")
    try:
        return _finite(base ** by)
    except ZeroDivisionError:
        raise CalcError("That divides by zero") from None
    except OverflowError:
        raise CalcError("That's too large to work out") from None


def plain(x: float) -> str:
    """Four figures at most past the point, and no trailing zeros."""
    text = f"{x:.4f}" if abs(x) >= 0.001 or x == 0.0 else f"{x:.4g}"
    return text.rstrip("0").rstrip(".") if "." in text and "e" not in text else text


def _number(x: float, priced: bool = False) -> str:
    """A number as shown: a price in cents, else up to four decimals, and
    cents from a thousand up unless it's whole."""
    if abs(x) >= 1e15:
        return f"{x:.6g}".replace("-", "−")
    if priced:
        text = price(x)
    elif abs(x) < 1.0:
        text = plain(x)
    elif abs(x - round(x)) < 1e-9 * abs(x):
        text = f"{x:,.0f}"
    elif abs(x) >= 1000.0:
        text = f"{x:,.2f}"
    else:
        whole, _, decimals = f"{x:,.4f}".partition(".")
        text = f"{whole}.{decimals.rstrip('0'):0<2}"
    return text.replace("-", "−")


def _shown(value: _Value) -> str:
    """The answer: a rate, or a number below one, as a percent too."""
    text = _number(value.x, value.priced)
    if value.priced or value.x == 0.0 or (abs(value.x) >= 1.0 and value.kind not in (PERCENT, RATE)):
        return text
    percent = f"{value.x * 100.0:,.2f}" if abs(value.x) >= 0.0001 else f"{value.x * 100.0:.3g}"
    if "e" not in percent:
        percent = percent.rstrip("0").rstrip(".")
    return f"{text}, or {percent.replace('-', '−')}%"


# ------------------------------------------------------------- the functions
def _need(holds: bool, why: str) -> None:
    if not holds:
        raise CalcError(why)


def _growth(r: float, n: float, b: float) -> tuple[float, float]:
    """(1+r)ⁿ, and what payments of 1 come to: k·((1+r)ⁿ − 1)/r, which is n
    at r = 0. ``expm1`` keeps the digits of a small rate."""
    _need(r > -1.0, "A rate is above -100% a period")
    _need(b in (0.0, 1.0), "type is 1 for payments at the start of each period, else 0")
    _need(abs(n) <= MAX_EXPONENT, f"At most {MAX_EXPONENT:,} periods")
    gain = math.expm1(n * math.log1p(r))
    return 1.0 + gain, (n if r == 0.0 else gain / r) * (1.0 + r * b)


def fv(r: float, n: float, pmt: float, pv: float = 0.0, b: float = 0.0) -> float:
    growth, paid = _growth(r, n, b)
    return -(pv * growth + pmt * paid)


def pv(r: float, n: float, pmt: float, fv: float = 0.0, b: float = 0.0) -> float:
    growth, paid = _growth(r, n, b)
    return -(fv + pmt * paid) / growth


def pmt(r: float, n: float, pv: float, fv: float = 0.0, b: float = 0.0) -> float:
    growth, paid = _growth(r, n, b)
    _need(n > 0.0, "A payment needs at least one period")
    return -(pv * growth + fv) / paid


def nper(r: float, pmt: float, pv: float, fv: float = 0.0, b: float = 0.0) -> float:
    _growth(r, 1.0, b)                                     # its checks
    if r == 0.0:
        _need(pmt != 0.0, "No answer: with no rate and no payment nothing changes")
        n = -(pv + fv) / pmt
    else:
        due = pmt * (1.0 + r * b)
        top, bottom = due - fv * r, due + pv * r
        n = (math.log(top / bottom) / math.log1p(r) if bottom != 0.0 and top / bottom > 0.0
             else -1.0)
    if n < 0.0 and pv * pmt < 0.0 and abs(pmt * (1.0 + r * b)) <= pv * r * math.copysign(1.0, pv):
        raise CalcError(f"No answer: {_number(abs(pmt), True)} a period never covers the "
                        f"{_number(abs(pv * r), True)} of interest")
    _need(n >= 0.0, "No answer: these never balance. Money you receive is positive, and money "
                    "you pay is negative")
    return n


def rate(n: float, pmt: float, pv: float, fv: float = 0.0,
         b: float = 0.0) -> float | tuple[float, float]:
    """The rate a period, or both when two fit, lowest first (section 3)."""
    _need(n == int(n) and 1 <= n <= MAX_EXPONENT, "rate needs a whole number of periods, 1 or more")
    _need(b in (0.0, 1.0), "type is 1 for payments at the start of each period, else 0")
    flows = [f for f in (pv + b * pmt, pmt if n > 1 else 0.0, fv + (1.0 - b) * pmt) if f]
    changes = sum((a > 0) != (c > 0) for a, c in zip(flows, flows[1:]))
    _need(changes > 0, "No rate fits: some money has to come in and some go out. Money you "
                       "receive is positive, and money you pay is negative")

    def worth(y: float) -> float:
        """The flows' value today at r = e^y − 1, so x is e^−y. Where that's
        past a float, only its sign: the value at the end's."""
        late = math.exp(y) if b else 1.0
        if n * y < -700.0:
            end = pv * math.exp(n * y) + pmt * late * math.expm1(n * y) / math.expm1(y) + fv
            return math.copysign(math.inf, end) if end else 0.0
        paid = n if y == 0.0 else -math.expm1(-n * y) / math.expm1(y)
        return pv + pmt * late * paid + fv * math.exp(-n * y)

    low, high = -700.0, 50.0                               # as far as a float goes
    if changes == 1:
        return _bisect(worth, low, high)
    side = 1.0 if flows[0] > 0 else -1.0
    left, right = low, high
    for _ in range(200):                                   # toward the lowest point
        a, c = left + (right - left) / 3.0, right - (right - left) / 3.0
        at_a, at_c = side * worth(a), side * worth(c)
        if min(at_a, at_c) < 0.0:                          # between the two rates: enough
            between = a if at_a < at_c else c
            return _bisect(worth, low, between), _bisect(worth, between, high)
        if at_a <= at_c < math.inf:                        # flat on the right: go left
            right = c
        else:                                              # falling, or both past a float
            left = a
    raise CalcError("No rate fits these payments")


def _bisect(worth: Callable[[float], float], low: float, high: float) -> float:
    """The rate where ``worth`` crosses zero between two y's."""
    rising = worth(high) > 0.0
    _need((worth(low) > 0.0) != rising, "No rate fits these payments")
    for _ in range(200):
        middle = (low + high) / 2.0
        if (worth(middle) > 0.0) == rising:
            high = middle
        else:
            low = middle
    return math.expm1((low + high) / 2.0)


def ear(a: float, m: float) -> float:
    _need(0.0 < m <= MAX_EXPONENT and a > -m, "ear needs how many times a year it compounds")
    return math.expm1(m * math.log1p(a / m))


def annual(gain: float, days: float) -> float:
    _need(days > 0.0 and gain > -1.0, "annual needs a return above -100%, and the days it took")
    return _power(1.0 + gain, 365.0 / days) - 1.0


def cagr(start: float, end: float, years: float) -> float:
    _need(start > 0.0 and end > 0.0 and years > 0.0, "cagr needs a start, an end and years above "
                                                     "zero")
    return _power(end / start, 1.0 / years) - 1.0


def regain(loss: float) -> float:
    _need(0.0 <= loss < 1.0, "regain needs the loss as a percent from 0% to below 100%, as in "
                             "regain(20%)")
    return loss / (1.0 - loss)


def hitrate(win: float, loss: float) -> float:
    _need(win > 0.0 and loss > 0.0, "hitrate needs the usual win and the usual loss, both above "
                                    "zero")
    return loss / (win + loss)


def shares(risk: float, entry: float, leave: float) -> float:
    _need(risk > 0.0 and entry > 0.0 and leave >= 0.0 and entry != leave,
          "shares needs the loss you'd accept, your entry, and an exit at another price")
    return math.floor(risk / abs(entry - leave) * (1.0 + 1e-12))


def _root(x: float) -> float:
    _need(x >= 0.0, "A negative number has no square root")
    return math.sqrt(x)


def _ln(x: float) -> float:
    _need(x > 0.0, "ln needs a number above zero")
    return math.log(x)


def _exp(x: float) -> float:
    _need(x <= 700.0, "That's too large to work out")
    return math.exp(x)


def _steep(r: float, *_rest: float) -> str:
    return f"The rate is {r:,.0%} a period: 6 is 600%, and 6% is 0.06" if r >= 1.0 else ""


def _repeats(_gain: float, days: float) -> str:
    return "It assumes the rest of the year repeats these days" if days < 365.0 else ""


def _gets_out(*_args: float) -> str:
    return "It assumes you get out at your exit, and a stock can open past it"


@dataclass(frozen=True)
class Function:
    """A function: its work, what it takes (those from ``needs`` on may be
    left out), what it gives, and what to know of an answer."""

    work: Callable[..., float | tuple[float, float]]
    takes: tuple[str, ...]
    gives: str
    kind: str = NUMBER
    needs: int = 0                                 # 0: all of them
    note: Callable[..., str] = lambda *_args: ""
    money: bool = False                            # shown in cents

    def fits(self, args: int) -> bool:
        return (self.needs or len(self.takes)) <= args <= len(self.takes)

    def usage(self, name: str) -> str:
        """``pmt(rate, periods, pv, [fv], [type]): the payment a period``;
        what's in brackets may be left out."""
        needs = self.needs or len(self.takes)
        takes = [*self.takes[:needs], *(f"[{more}]" for more in self.takes[needs:])]
        return f"{name}({', '.join(takes)}): {self.gives}"


FUNCTIONS: dict[str, Function] = {
    "pmt": Function(pmt, ("rate", "periods", "pv", "fv", "type"), "the payment a period",
                    needs=3, note=_steep, money=True),
    "nper": Function(nper, ("rate", "payment", "pv", "fv", "type"), "how many periods", needs=3,
                     note=_steep),
    "rate": Function(rate, ("periods", "payment", "pv", "fv", "type"), "the rate a period", RATE,
                     needs=3),
    "pv": Function(pv, ("rate", "periods", "payment", "fv", "type"), "what it's worth today",
                   needs=3, note=_steep, money=True),
    "fv": Function(fv, ("rate", "periods", "payment", "pv", "type"), "what it's worth at the end",
                   needs=3, note=_steep, money=True),
    "ear": Function(ear, ("yearly rate", "times a year"), "the rate with compounding", RATE),
    "annual": Function(annual, ("return", "days"), "the return a year", RATE, note=_repeats),
    "cagr": Function(cagr, ("start", "end", "years"), "the growth a year", RATE),
    "regain": Function(regain, ("loss",), "the gain that undoes it", RATE),
    "hitrate": Function(hitrate, ("win", "loss"), "the share that must win to break even", RATE),
    "shares": Function(shares, ("risk", "entry", "exit"), "how many shares lose that much",
                       note=_gets_out),
    "sqrt": Function(_root, ("x",), "the square root", SCALED),
    "ln": Function(_ln, ("x",), "the natural log", SCALED),
    "exp": Function(_exp, ("x",), "e to the x", SCALED),
}


def help_lines() -> tuple[str, ...]:
    """What to type: an example, then each function."""
    return (_ASK, *(f.usage(name) for name, f in FUNCTIONS.items()))
