"""Your debts from the command line (D191).

    python -m quant_hub.liabilities list
    python -m quant_hub.liabilities add     [--margin]
    python -m quant_hub.liabilities update  ID
    python -m quant_hub.liabilities compare ID [--pay DOLLARS] [--into book|SPY]
                                            [--tax PERCENT]
    python -m quant_hub.liabilities remove  ID

* ``list``: what you owe, the debt that paying down earns most on first, and
  your net worth. A balance carried forward by its payments says so, and
  from which day.
* ``add``: asks for a debt's figures one by one, shows what it read, and
  keeps it once you say so. ``--margin`` is for your broker's margin loan.
* ``update``: asks the same, with what's kept as the default. A new balance
  is a new dated record; anything else corrects the last one.
* ``compare``: an amount paid down, kept in cash, or invested in your book or
  SPY, a year on (``models/liabilities.py``). It asks for the amount when
  ``--pay`` doesn't give it.
* ``remove``: deletes a debt's records, after a backup of the store.

**No figure of a debt is an argument,** so none stays in your shell's
history, and a mistyped command repeats nothing you typed. Nothing here says
pay or invest, and nothing is paid or traded.
"""

from __future__ import annotations

import argparse
import re
import sys
from collections.abc import Callable
from datetime import date, datetime

from quant_hub.console import safe_console
from quant_hub.core import build_core
from quant_hub.data.desk import MARKET
from quant_hub.data.liabilities import (
    COMPOUNDS,
    MARGIN,
    MONTHLY,
    Liability,
    LiabilityError,
    check_name,
    day,
    dollars,
    month,
    percent,
)
from quant_hub.models.liabilities import STALE_DAYS
from quant_hub.services.liabilities import BOOK, Board, Comparison, Row, VoiceSays
from quant_hub.storage.bar_store import StorageError
from quant_hub.storage.desk_store import DeskStoreError

COMMAND = "py -3.12 -m quant_hub.liabilities"
NONE = "No debts entered. Add one to see what paying it down earns:"
NOT_COUNTED = ("an employer match, tax on selling to pay, and your future pay, which would make "
               "the growth figure lower")
FIXED, VARIABLE = "fixed", "variable"


class Stopped(Exception):
    """You stopped before anything was saved."""


# ---------------------------------------------------------------- printing
def money(x: float) -> str:
    return f"${x:,.0f}" if x >= 0 else f"−${-x:,.0f}"


def gain(x: float) -> str:
    return ("+" if x >= 0 else "") + money(x)


def _month(d: date) -> str:
    return f"{d:%B %Y}"


def owed_text(row: Row) -> str:
    """What a debt owes, and how that's known."""
    owed = row.owed
    if owed is None:
        return "balance not known: neither you, your file nor your history tells it"
    if owed.estimated:
        return f"≈ {money(owed.balance)}, estimated from {owed.as_of}"
    text = f"{money(owed.balance)} on {owed.as_of}"
    if row.source:
        text += f", from {row.source}" + ("; the balance you typed is set aside"
                                          if row.set_aside else "")
    elif owed.stale:
        text += (f", {owed.days} days ago: over {STALE_DAYS} days old, so type today's with "
                 f"update {row.debt.debt}")
    return text


def rate_text(debt: Liability) -> str:
    return (f"{debt.rate:.2%}, " + (VARIABLE if debt.variable else FIXED)
            + ("" if debt.compounds == MONTHLY else f", compounded {debt.compounds}"))


def row_lines(row: Row) -> list[str]:
    debt = row.debt
    lines = [f"  #{debt.debt} {debt.name}: {owed_text(row)}"]
    if row.over:
        lines.append(f"     paid off{', by its own payments' if row.owed.estimated else ''}")
        return lines
    earns = f"{row.full:.2%} a year"
    if abs(row.earns - row.full) > 1e-9:
        earns = f"{row.earns:.2%} over the next year, no interest until {debt.interest_from}"
    lines.append(f"     {rate_text(debt)}; paying it down earns {earns}"
                 + (", at today's rate" if debt.variable else "")
                 + (f", after {debt.tax_saved:.0%} tax saved" if debt.tax_saved else ""))
    if row.payment is not None:
        lines.append(f"     ${row.payment:,.2f} a month, " + (
            f"paid off {_month(row.end.day)}; {money(row.end.interest)} interest still to pay"
            if row.end else "which doesn't pay it off, even in 100 years"))
    if debt.worth is not None:
        lines.append(f"     what it bought is worth {money(debt.worth)}")
    return lines


def text_board(board: Board) -> str:
    if not board.rows and board.unrated is None:
        return f"{NONE} {COMMAND} add"
    lines = [f"What you owe on {board.day}, the debt that paying down earns most on first:"]
    lines += [line for row in board.rows for line in row_lines(row)]
    if board.unrated is not None:
        lines += [f"  Margin loan: {money(board.unrated.loan)} on {board.unrated.day}, from "
                  f"{board.unrated.source}",
                  f"     its rate isn't in either: type it with {COMMAND} add --margin"]
    about = "≈ " if any(r.owed is not None and r.owed.estimated for r in board.rows) else ""
    unpaid = any(r.payment is None and not r.over and r.owed is not None for r in board.rows)
    lines.append(f"Debts {about}{money(board.owed)}; interest over the next 12 months "
                 f"{about}{money(board.interest)}"
                 + (", as if you pay nothing on a debt with no payment" if unpaid else ""))
    worth = board.worth
    if worth is None:
        return "\n".join([*lines, f"Net worth isn't shown: {board.worth_note}"])
    lines.append(f"Net worth {about}{money(worth.value)}: your book {money(worth.book)}"
                 + (" before its margin loan" if board.margin.in_equity else "")
                 + ", less the debts"
                 + (f", plus {money(worth.bought)} for what they bought" if worth.bought else ""))
    lines.append(f"Book ÷ net worth {worth.leverage:.2f}×" if worth.leverage is not None else
                 "Book ÷ net worth isn't shown: you owe as much as you own, or more")
    if board.book.made_up:
        lines.append(f"! {board.book.made_up}")
    return "\n".join(lines)


def _voice_line(says: VoiceSays) -> str:
    return (f"      {says.voice:<11} {gain(says.low):>10} to {gain(says.high):<10} "
            f"{says.below.text}")


def text_comparison(c: Comparison) -> str:
    debt, paid = c.row.debt, c.paid
    place = "your book" if c.into == BOOK else c.into
    sure = ("certain only until the rate next changes" if debt.variable else
            "certain, for as long as you'd have carried the debt")
    lines = [f"{money(c.amount)}, a year on. Debt #{debt.debt} {debt.name}: {owed_text(c.row)}",
             f"  pay it down   {gain(paid.gain):>8}   {sure}",
             f"  keep it       {gain(c.cash_gain):>8}   in cash at {c.cash_rate:.2%}: certain, and "
             "still yours to use",
             f"  invest it in {place}" + (f", after {c.tax:.0%} tax on a gain" if c.tax else "")
             + (":" if c.voices else ": no voice says")]
    if paid.freed > 0.005:
        lines.insert(2, f"                           the loan ends inside the year, so "
                        f"{money(paid.freed)} of payments it frees earn cash's rate")
    if c.voices:
        lines.append(f"      {'voice':<11} {'5% to 95% of outcomes':<24} ends below "
                     f"{gain(paid.gain)}")
        for drift, title in ((False, "claim no drift, on purpose, so to them no risk is ever "
                                     "paid:"), (True, "claim a drift:"),
                             (None, "your extension's:")):
            group = [v for v in c.voices if v.drift is drift]
            lines += [f"    {title}", *map(_voice_line, group)] if group else []
        lines.append(f"    from desk snapshot #{c.snapshot}, {c.snapshot_day}. " + (
            f"One-year claims scored: {c.scored}." if c.scored else
            "No one-year claim has been scored yet.")
            + (" They count your book's cash as earning nothing." if c.into == BOOK else ""))
    lines += [f"  {note}" for note in c.notes]
    if paid.as_is and paid.after:
        lines.append(f"Paying it ends the loan in {_month(paid.after.day)}, not "
                     f"{_month(paid.as_is.day)}, and saves "
                     f"{money(paid.as_is.interest - paid.after.interest)} of interest in all.")
    risk = c.risk
    lines.append(f"Investing matches paying down at a mean of {c.plain:.1%} a year on average"
                 + (f", and at {risk.hurdle:.1%} for your net worth to grow as fast."
                    if risk.hurdle is not None else "."))
    if risk.mean is not None:
        name = "Your book" if c.into == BOOK else c.into
        lines.append(f"  {name}'s replayed mean is {risk.mean:.0%} ± {risk.mean_error:.0%}, at "
                     f"{risk.vol:.0%} volatility.")
    if risk.paid is not None:
        lines.append(f"  Book ÷ net worth: {risk.kept:.2f}× if you don't, {risk.paid:.2f}× if you "
                     f"pay the {money(c.amount)} out of your book.")
    lines += [f"  {risk.note}"] if risk.note else []
    lines.append(f"Not counted: {NOT_COUNTED}.")
    return "\n".join(lines)


# ------------------------------------------------------------------ asking
def _ask(question: str, read: Callable[[str], object], kept: str = "", *,
         empty: object = None, clear: bool = False) -> object:
    """Ask until the answer reads. Enter answers ``empty``; ``kept`` is what
    that stands for, shown in brackets. With ``clear``, "none" is None."""
    while True:
        answer = _input(f"{question}{f' [{kept}]' if kept else ''}: ")
        if not answer and kept:
            return empty
        if clear and answer.lower() == "none":
            return None
        try:
            return read(answer)
        except LiabilityError as exc:
            print(f"  {exc}")


def _input(question: str) -> str:
    try:
        return input(question).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        raise Stopped from None


def _name(text: str) -> str:
    check_name(text)
    return text


def _one_of(*choices: str) -> Callable[[str], str]:
    def read(text: str) -> str:
        found = [c for c in choices if text and c.startswith(text.lower())]
        if len(found) != 1:
            raise LiabilityError(f"type {' or '.join(choices)}")
        return found[0]
    return read


def _yes(question: str) -> bool:
    return _input(f"{question} [y/N]: ").lower() in ("y", "yes")


def _shown(value: float | None) -> str:
    return "" if value is None else f"{value:,.2f}"


def _optional(question: str, read: Callable, was: object, shown: str) -> object:
    """An optional field: Enter keeps it, and "none" clears one that's set."""
    if was is None:
        return _ask(question, read, "none", empty=None, clear=True)
    return _ask(question, read, f"{shown}, or none", empty=was, clear=True)


def ask_terms(was: Liability | None, margin: bool) -> dict:
    """What a debt's figures are, asked one by one. ``was`` gives the
    defaults; the balance and its day are asked by the caller."""
    terms: dict[str, object] = {}
    rate = _ask("Annual rate, percent, as the lender states it", percent,
                f"{was.rate * 100:g}" if was else "", empty=was.rate if was else None)
    terms["rate"] = rate
    compounds = was.compounds if was else MONTHLY
    terms["compounds"] = _ask("Interest compounds monthly, daily or yearly",
                              _one_of(*COMPOUNDS), compounds, empty=compounds)
    kind = VARIABLE if was and was.variable else FIXED
    terms["variable"] = _ask("The rate is fixed or variable", _one_of(FIXED, VARIABLE), kind,
                             empty=kind) == VARIABLE
    if not margin:
        payment = _optional("Monthly payment, dollars", dollars, was and was.payment,
                            _shown(was.payment) if was else "")
        terms["payment"], terms["ends"] = payment, None
        if payment is None:
            terms["ends"] = _optional("Or the last payment's month, like 2031-12", month,
                                      was and was.ends, f"{was.ends:%Y-%m}" if was and was.ends
                                      else "")
        terms["interest_from"] = _optional("No interest until, like 2027-06-01", day,
                                           was and was.interest_from,
                                           str(was.interest_from) if was else "")
    saved = was.tax_saved if was else 0.0
    terms["tax_saved"] = _ask("Tax saved on each dollar of interest, percent", percent,
                              f"{saved * 100:g}", empty=saved)
    if not margin:
        terms["worth"] = _optional("What it bought is worth today, dollars", dollars,
                                   was and was.worth, _shown(was.worth) if was else "")
    return terms


def add(debts, margin: bool, now: datetime) -> Liability:
    """``add``: ask, show, and keep it once you say so."""
    print("Ctrl+C stops, and saves nothing.")
    name = _ask("Name, in your own words, with no account number", _name,
                "Margin loan" if margin else "", empty="Margin loan")
    if margin:
        balance = _ask("Balance, dollars, if your positions file and history don't show it",
                       dollars, "they do", empty=None)
    else:
        balance = _ask("Balance, dollars", dollars)
    as_of = (now.date() if balance is None else
             _ask("The day that balance was right", day, "today", empty=now.date()))
    record = Liability(name, as_of, balance, entered_at=now,
                       **({"kind": MARGIN} if margin else {}), **ask_terms(None, margin))
    return _keep(lambda: debts.add(record), record)


def update(debts, number: int, now: datetime) -> Liability:
    """``update``: ask with what's kept as the default."""
    was = debts.debt(number)
    margin = was.kind == MARGIN
    print("Enter keeps what's in brackets. Ctrl+C stops, and saves nothing.")
    changes: dict[str, object] = {"name": _ask("Name", _name, was.name, empty=was.name)}
    balance = _ask("Balance now, dollars; 0 if it's paid off", dollars,
                   f"{_shown(was.balance)} on {was.as_of}" if was.balance is not None else
                   "your positions file or history shows it")
    if balance is not None:
        changes["balance"] = balance
        changes["as_of"] = _ask("The day that balance was right", day, "today", empty=now.date())
    if balance != 0.0:
        changes |= ask_terms(was, margin)
    elif was.ends is not None:
        changes["ends"] = None                 # nothing is left to pay
    return _keep(lambda: debts.update(number, **changes),
                 was.changed(entered_at=now, **changes))


def _keep(save: Callable[[], Liability], record: Liability) -> Liability:
    print("This will be kept:")
    fields = [("name", record.name),
              ("balance", "from your positions file or history" if record.balance is None else
               f"${record.balance:,.2f} on {record.as_of}"),
              ("rate", rate_text(record)),
              ("payment", record.payment and f"${record.payment:,.2f} a month"),
              ("last payment", record.ends and _month(record.ends)),
              ("no interest until", record.interest_from),
              ("tax saved", record.tax_saved and f"{record.tax_saved:.0%} of the interest"),
              ("what it bought", None if record.worth is None else f"${record.worth:,.2f}")]
    for label, value in fields:
        if value:
            print(f"  {label}: {value}")
    if not _yes("Keep it?"):
        raise Stopped
    return save()


# ------------------------------------------------------------- the command
class _Parser(argparse.ArgumentParser):
    """argparse, without its habit of repeating what was mistyped."""

    def error(self, message: str):
        message = re.sub(r"(unrecognized arguments|invalid [\w ]+?|ambiguous option)\b.*", r"\1",
                         message, flags=re.DOTALL)
        super().error(f"{message}. A debt's name and figures are asked for, never typed here")


def _reads(read: Callable[[str], float]) -> Callable[[str], float]:
    def typed(text: str) -> float:
        try:
            return read(text)
        except LiabilityError as exc:
            raise argparse.ArgumentTypeError(str(exc)) from None
    return typed


def _number(text: str) -> int:
    if not text.isdigit():
        raise argparse.ArgumentTypeError("a debt's number, as list shows it")
    return int(text)


def _parser() -> argparse.ArgumentParser:
    parser = _Parser(prog="python -m quant_hub.liabilities",
                     description="What you owe, and what paying it down earns.")
    commands = parser.add_subparsers(dest="command", required=True, parser_class=_Parser)
    commands.add_parser("list", help="what you owe, and your net worth")
    sub = commands.add_parser("add", help="enter a debt: it asks for the figures")
    sub.add_argument("--margin", action="store_true", help="it's your broker's margin loan")
    sub = commands.add_parser("update", help="a new balance, or a correction: it asks")
    sub.add_argument("id", type=_number)
    sub = commands.add_parser("compare", help="pay it down, keep cash, or invest: a year on")
    sub.add_argument("id", type=_number)
    sub.add_argument("--pay", type=_reads(dollars), metavar="DOLLARS",
                     help="the amount; it asks when this is left out")
    sub.add_argument("--into", default=BOOK, metavar=f"{BOOK}|{MARKET}",
                     help=f"where it would be invested: your book (the default) or {MARKET}")
    sub.add_argument("--tax", type=_reads(percent), default=0.0, metavar="PERCENT",
                     help="the tax on what investing earns; 0 by default")
    sub = commands.add_parser("remove", help="delete a debt's records, after a backup")
    sub.add_argument("id", type=_number)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    safe_console()
    core = build_core()
    try:
        debts, now = core.liabilities, datetime.now()
        if args.command == "list":
            print(text_board(debts.board()))
        elif args.command == "add":
            kept = add(debts, args.margin, now)
            print(f"kept as debt #{kept.debt}. See it with {COMMAND} list")
        elif args.command == "update":
            kept = update(debts, args.id, now)
            print(f"debt #{kept.debt} updated; what you typed before is kept too")
        elif args.command == "compare":
            debts.debt(args.id)
            amount = args.pay if args.pay is not None else _ask("Amount to pay, dollars", dollars)
            print(text_comparison(debts.compare(args.id, amount, args.into, args.tax)))
        else:
            debts.debt(args.id)
            if not _yes(f"Delete debt #{args.id} and every record of it, after a backup?"):
                raise Stopped
            print(f"debt #{args.id} removed. The backup still holds it: {debts.remove(args.id)}")
    except Stopped:
        print("stopped: nothing changed")
        return 1
    except (ValueError, StorageError, DeskStoreError) as exc:
        print(exc, file=sys.stderr)
        return 1
    finally:
        core.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
