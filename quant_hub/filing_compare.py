"""What a company's 10-K or 10-Q changed, from the command line (FC, D196).

    python -m quant_hub.filing_compare MSFT [--form 10-Q] [--section risk] [--json]

The newest 10-K (or 10-Q) against the one before it, as the Filing compare
page has it: what became of each section, the paragraphs added, dropped and
reworded, the most changed first, the short list of moved figures, and how
many sentences were counted but not listed.

It reads the store only, and fetches nothing: get the reports with Filing
compare's "Fetch from SEC" first. A report that isn't stored is named, and
the command exits 1.

``--section`` keeps one section's changes. ``--json`` gives the same for a
program: both reports' accession numbers and addresses, each section's state
(``not_found`` among them, so a gap can't pass for "no change"), and each
change with its kind, section, new and old text.
"""

from __future__ import annotations

import argparse
import json
import sys
import textwrap

from quant_hub.console import safe_console
from quant_hub.core import build_core
from quant_hub.data.filing_compare import (
    ADDED,
    DROPPED,
    FIGURES,
    MINOR,
    MOVED,
    QUIET,
    RECUT,
    REPEATED,
    REWORDED,
    SEEN,
    Change,
    Passage,
    SectionRow,
)
from quant_hub.data.filing_sections import FORMS, NAMES, group_of
from quant_hub.data.filings import Filing
from quant_hub.services.filing_compare import Compared, name_of
from quant_hub.services.not_stored import NotStoredError
from quant_hub.storage.bar_store import StorageError

#: What's counted but not listed, in words.
QUIET_NAMES = {FIGURES: "only a figure or a date changed", MOVED: "moved to another section",
               RECUT: "cut or joined differently", MINOR: "only small words changed",
               REPEATED: "said more or less often", SEEN: "said in another earlier report"}


def _words(n: int) -> str:
    return f"{n:,} word{'' if n == 1 else 's'}"


# ------------------------------------------------------------------- printing
def _block(label: str, text: str) -> str:
    return textwrap.fill(f"{label}: {text}", 100, initial_indent="   ",
                         subsequent_indent="      ", break_long_words=False)


def _sentence_lines(change: Change) -> list[str]:
    if change.kind == REWORDED:
        return [_block("now", change.text), _block("was", change.was)]
    return [_block(change.kind, change.text)]


def _passage_lines(number: int, p: Passage) -> list[str]:
    counts = {ADDED: f"{_words(p.added)}", DROPPED: f"{_words(p.dropped)}"}.get(
        p.kind, f"{_words(p.added)} added, {p.dropped:,} dropped")
    also = f" (also in {', '.join(p.also)})" if p.also else ""
    return [f"{number}. {p.kind.capitalize()}, {p.name}{also}: {counts}",
            *(line for change in p.changes for line in _sentence_lines(change))]


def _section_line(row: SectionRow) -> str:
    counts = ", ".join(f"{n} {kind}" for n, kind in (
        (row.added, ADDED), (row.dropped, DROPPED), (row.reworded, REWORDED)) if n)
    return f"  {row.name}: " + " ".join(x for x in (counts and f"{counts}.", row.says) if x)


def text(found: Compared, section: str = "") -> str:
    """The comparison as a person reads it."""
    result = found.result
    passages, figures, rows = _kept(found, section)
    lines = [f"{found.reports.company}: {name_of(found.new)}, filed {found.new.filed}, against "
             f"{name_of(found.old)}, filed {found.old.filed}",
             f"  {found.url(found.new, section)}", f"  {found.url(found.old, section)}"]
    if found.also:
        lines.append(f"New text also looked for in {', '.join(map(name_of, found.also))}")
    if found.missing:
        lines.append(f"Not looked for in {', '.join(found.missing)}: not stored, so more may "
                     "show as new than is")
    lines += [f"Amended by {name_of(f)}, filed {f.filed}: not compared" for f in found.amendments]
    lines += [f"{result.share:.0%} of the newer report's text is new or reworded.", "",
              "Sections (paragraphs):", *map(_section_line, rows), "",
              "Changed paragraphs, the most words changed first:" if passages else
              "No paragraph was added, dropped or reworded."]
    for i, p in enumerate(passages, 1):
        lines += _passage_lines(i, p)
    if figures:
        lines += ["", "Only a figure moved, outside the accounts and their discussion:"]
        for f in figures:
            lines += [f"  {f.change.name}: by {f.moved:.0%}", *(
                _block(label, t) for label, t in (("now", f.change.text), ("was", f.change.was)))]
    if not section:
        lines += ["", "Counted, not listed: " + "; ".join(
            f"{len(result.quiet[k]):,} {QUIET_NAMES[k]}" for k in QUIET) + " (sentences)"]
    return "\n".join(lines)


def as_json(found: Compared, section: str = "") -> dict:
    """The comparison for a program (module docstring)."""
    passages, figures, rows = _kept(found, section)

    def filing(f: Filing) -> dict:
        return {"form": f.form, "period": f.report_date, "filed": f.filed,
                "accession": f.accession, "url": found.url(f)}

    def sentence(c: Change) -> dict:
        return {"kind": c.kind, "new": "" if c.kind == DROPPED else c.text,
                "old": c.text if c.kind == DROPPED else c.was}

    result = found.result
    return {
        "company": found.reports.company, "ticker": found.reports.ticker,
        "cik": found.reports.cik, "new": filing(found.new), "old": filing(found.old),
        "also_checked": [filing(f) for f in found.also], "not_checked": list(found.missing),
        "amendments": [filing(f) for f in found.amendments],
        "share_new_or_reworded": round(result.share, 4),
        "sections": [{"section": r.key, "name": r.name, "state": r.state.replace(" ", "_"),
                      "added": r.added, "dropped": r.dropped, "reworded": r.reworded,
                      "says": r.says, "url": found.url(found.new, r.key)} for r in rows],
        "changes": [{"kind": p.kind, "section": group_of(p.section), "name": p.name,
                     "also_in": list(p.also), "words_added": p.added, "words_dropped": p.dropped,
                     "sentences": [sentence(c) for c in p.changes]} for p in passages],
        "figures": [{"section": group_of(f.change.section), "name": f.change.name,
                     "new": f.change.text, "old": f.change.was, "moved": round(f.moved, 4)}
                    for f in figures],
        "counted": {k: len(result.quiet[k]) for k in QUIET}}


def _kept(found: Compared, section: str) -> tuple[list, list, list]:
    result = found.result
    return ([p for p in result.passages if section in ("", group_of(p.section))],
            [f for f in result.figures if section in ("", group_of(f.change.section))],
            [r for r in result.sections if section in ("", r.key)])


# ---------------------------------------------------------------- the command
def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m quant_hub.filing_compare",
        description="What a company's newest 10-K or 10-Q changed, from the stored reports.")
    parser.add_argument("company", help="a ticker, or a CIK")
    parser.add_argument("--form", choices=FORMS, default=FORMS[0],
                        help="the report to compare (default: %(default)s)")
    parser.add_argument("--section", choices=sorted(NAMES), default="",
                        help="one section's changes only")
    parser.add_argument("--json", action="store_true", help="for a program to read")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    safe_console()
    core = build_core()
    try:
        found = core.filing_compare.compare(args.company, args.form)
        print(json.dumps(as_json(found, args.section), indent=2, ensure_ascii=False)
              if args.json else text(found, args.section))
    except NotStoredError as exc:
        print(exc.fixed_by("press Fetch from SEC on the Filing compare page"), file=sys.stderr)
        return 1
    except (ValueError, StorageError) as exc:
        print(exc, file=sys.stderr)
        return 1
    finally:
        core.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
