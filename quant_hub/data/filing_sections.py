"""Which section of a 10-K or 10-Q each block of text sits in (FC, D196).

The second of Filing compare's three steps, after ``filing_text.py``. The
result is a ``FilingText``: every block with its section's label, and what
became of each section the form asks for. It's what the store keeps.

**A label never decides whether text is compared.** All of a report's text
is, so a heading this module misses costs a label and can't hide a change.

**The rules, in order.** Companies lay the same form out in many ways, so
each rule covers what the one before it can't:

1. **Item headings.** "Item 1A. Risk Factors" starts Risk factors, up to the
   next heading. A 10-K's item number decides, once its title agrees. A
   10-Q's title decides alone, since its two parts reuse the numbers and the
   "Part II" line is often lost.
2. **The contents table** is found first, as a run of items with next to
   nothing between them, so its rows aren't taken for headings. When a
   section has no heading, or one with next to nothing under it, the table's
   page numbers say where its text is, then its links do.
3. **Known titles** ("Management's Discussion and Analysis", alone on a
   line) serve when the first two find nothing.
4. **The notes to the accounts** come from their XBRL tags, whatever else a
   rule said: each note is a section of its own, ``note:<id>``.

**Running heads and feet** (text that recurs from page to page, figures
aside) and the contents table get labels of their own, and are left out of
the comparison.

**What became of a section** is one of five states (``Section.state``):

- ``FOUND``: its text is labelled;
- ``POINTS``: only a sentence or two is there, often "see Note 12" or "no
  material changes", given in ``quote``;
- ``IN_NOTES``: the contents table gives pages that are the notes;
- ``ABSENT``: the report's own contents don't list it, or say it doesn't
  apply;
- ``NOT_FOUND``: none of the rules found it. Its text is compared all the
  same, under ``under``: the section found before it, in the form's order.

The design measured 208 sections of 13 companies the rules hadn't seen: 196
right, and most of the rest financial statements that ended too late.

**What isn't compared** is marked here too (``Part.kind``): ``ROW``, a table
row, and ``HEADING``, a title that says nothing by itself. A row that reads
like a sentence ("State income tax, net of federal benefit") is a row when
two or more figures stand beside it. A title is a whole block in bold,
italics or capitals, without a sentence's end or a verb, so a risk factor's
headline ("We may lose customers") is still compared. The exhibit list's
rows are compared, since a new contract shows there.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace

from quant_hub.data.filing_text import (
    READER_VERSION,
    Block,
    is_sentence_end,
    read_blocks,
)

ANNUAL, QUARTERLY = "10-K", "10-Q"
FORMS = (ANNUAL, QUARTERLY)

FOUND, POINTS, IN_NOTES, ABSENT, NOT_FOUND = (
    "found", "points elsewhere", "in the notes", "absent", "not found")

#: Labels that aren't one of the form's sections.
FRONT, OTHER, NOTES, CONTENTS, RUNNING = "front", "other", "notes", "contents", "running"
NOTE = "note:"                                  # one note's label: "note:" and its XBRL id
TEXT, ROW, HEADING = "text", "row", "heading"

NAMES = {
    "business": "Business", "risk": "Risk factors", "cyber": "Cybersecurity",
    "legal": "Legal proceedings", "mda": "Management's discussion", "market": "Market risk",
    "fs": "Financial statements", "controls": "Controls and procedures",
    "exhibits": "Exhibits", NOTES: "Notes to the accounts", FRONT: "Front matter",
    OTHER: "Other items"}

#: The sections looked for in each form, in the form's own order.
WANTED = {
    ANNUAL: ("business", "risk", "cyber", "legal", "mda", "market", "fs", "controls",
             "exhibits"),
    QUARTERLY: ("fs", "mda", "market", "controls", "legal", "risk", "exhibits")}
# The order they're looked for in: each find changes how long the next looks.
_SEARCH = {ANNUAL: WANTED[ANNUAL],
           QUARTERLY: ("risk", "legal", "mda", "market", "fs", "controls", "exhibits")}

_ITEMS_10K = {"1": "business", "1A": "risk", "1C": "cyber", "3": "legal", "7": "mda",
              "7A": "market", "8": "fs", "9A": "controls", "15": "exhibits"}
# Words a 10-Q item's title holds, the first that fits deciding.
_ITEMS_10Q = (("legal", "legal proceedings"), ("risk", "risk factors"),
              ("mda", "discussion and analysis"), ("market", "market risk"),
              ("controls", "controls and procedures"), ("exhibits", "exhibit"),
              ("fs", "financial statements"))
_PARTS = {"i": "1", "ii": "2", "iii": "3", "iv": "4"}


def _any_case(pattern: str) -> re.Pattern:
    return re.compile(pattern, re.IGNORECASE | re.DOTALL)


# "PART II, Item 1A. Risk factors": (part, number, letter, title)
_ITEM = _any_case(r"^\s*(?:part\s+(i{1,3}|iv)\b[\s,.:\-|]*)?items?\s*(\d{1,2})"
                  r"(?:\s?\(?([abcd])\)?(?![a-z]))?(?!\d)[\s.:\-|]*(.*)$")
# An index row with its pages first: "12-31 Item 1. Business"
_PAGES_FIRST = _any_case(r"^(\d[\d\s,\-]{0,60})(item\s+\d.*)$")
_PART_LINE = _any_case(r"^part\s+(i{1,3}|iv)\b")
_REFERENCE = re.compile(r"(of|in|above|below|herein|under|to|and|or|as)\b")

# Words an item's title must hold to be that section.
_IN_TITLE = {key: _any_case(p) for key, p in {
    "business": r"business", "risk": r"risk factors", "cyber": r"cybersecurity",
    "legal": r"legal proceedings", "mda": r"management'?s discussion|discussion and analysis",
    "market": r"market risk", "fs": r"financial statements",
    "controls": r"controls and procedures", "exhibits": r"exhibits?"}.items()}
# Titles that start a section by standing alone on a line.
_ALONE = {key: _any_case(p) for key, p in {
    "business": r"(our |description of )?business( overview)?|about [a-z .&]{3,40}",
    "risk": r"(summary of )?risk factors( summary)?",
    "cyber": r"cybersecurity( risk management.*)?",
    "legal": r"legal proceedings( and regulatory matters)?",
    "mda": r"management'?s discussion and analysis( of financial condition and results of "
           r"operations)?( \(md&a\))?|(management'?s )?financial review|"
           r"operating and financial review",
    "market": r"quantitative and qualitative disclosures? about market risks?|"
              r"market risk( management)?",
    "fs": r"(audited |condensed |unaudited )*(consolidated )?financial statements"
          r"( and supplementary data| and notes| \(unaudited\))?|"
          r"(condensed )?consolidated statements? of "
          r"(income|operations|earnings|cash flows|comprehensive income)( \(.*\))?|"
          r"report of independent registered public accounting firm|report of management|"
          r"notes to (the )?(condensed |unaudited )*(consolidated )?financial statements"
          r"( \(unaudited\))?",
    "controls": r"(disclosure )?controls and procedures|"
                r"management'?s (annual )?report on internal control over financial reporting",
    "exhibits": r"exhibits?( index)?|index to exhibits"}.items()}
_STATEMENT = re.compile(r"(condensed )?consolidated statement")
_EXHIBIT_TITLE = _any_case(r"(index to )?exhibits?( index)?$")

# Items the comparison has no section for, and titles that end one.
_OTHER_ITEM = _any_case(
    r"unresolved staff|properties|mine safety|market for|equity securities|selected financial|"
    r"reserved|changes in and disagreements|other information|foreign jurisdictions|directors|"
    r"executive compensation|security ownership|certain relationships|principal account|"
    r"form 10-k summary|executive officers|defaults|submission of matters|unregistered")
_OTHER_TITLE = _any_case(
    r"^(glossary( of (terms|acronyms).*)?|signatures?|forward-looking statements|"
    r"form 10-[kq] cross[- ]reference index|properties|supplemental information.*|"
    r"other information|directors.*|selected (financial|quarterly) data.*|"
    r"stock performance graph)$")
_STOP = _any_case(
    r"^(signatures?|cautionary (factors|language|statement).*|"
    r"(information about our )?executive officers.*|(glossary|acronyms|key metrics).*|"
    r"(cautionary note regarding )?forward-looking statements)$")
_STOPS_ANYTHING = _any_case(r"signature")
_STOPS_ACCOUNTS = _any_case(r"signature|glossary|acronyms|key metrics")
_STOPPABLE = frozenset(("controls", "legal", "exhibits", "market", "cyber"))

_TITLE_TAIL = re.compile(r"^(financial )?table of contents\s+|\s*\((continued|unaudited)\)$")
_ENDS_IN_PAGE = re.compile(r"[A-Za-z).] \d{1,3}(\s*-\s*\d{1,3})?$")
_ONLY_PAGE = re.compile(r"\d{1,3}(-\d{1,3})?|page")
_LOOKS_LISTED = _any_case(r"(\d+|applicable|none|\([a-e]\))\W*$")
_NOT_GIVEN = _any_case(r"not applicable|none|omitted")
_PAGES = re.compile(r"(\d{1,3})\s*(?:-|to|through)\s*(\d{1,3})|(\d{1,3})")
_PAGES_NAMED = re.compile(r"pages? [\d\-, and]+")

# A section with fewer words than this under its heading is a pointer, not the
# section: 150 for the long ones, 30 for those that can be a paragraph.
_LONG_SECTIONS = frozenset(("mda", "fs", "business", "risk", "exhibits"))
_LONG, _SHORT = 150, 30
_CAN_POINT = frozenset(("risk", "legal", "controls", "cyber", "market"))

# A title says nothing that these words would: "We may lose customers" does.
_SAYS = frozenset("is are was were has have had may might can could will would must do does did "
                  "not cannot".split())
_LIST_ITEM = re.compile("[•●○▪■◦·\\-–—*☐☒§\uf0b7]")
# "10.06* Form of Stock Option Agreement": an exhibit, wherever it's listed.
_EXHIBIT_ROW = re.compile(r"\W*(?:exhibit\s+|\d{1,3}\(\w+\)\s+)?\d{1,3}\.\d{1,3}(?![\d%])\W*\s",
                          re.IGNORECASE)


# ------------------------------------------------------------------ the result
@dataclass(frozen=True)
class Part:
    """One block of a report, labelled. ``kind`` is ``TEXT`` when it's
    compared, else ``ROW`` or ``HEADING``."""

    text: str
    section: str
    kind: str = TEXT


@dataclass(frozen=True)
class Section:
    """What became of one of the form's sections (module docstring)."""

    key: str
    state: str
    words: int = 0
    quote: str = ""              # POINTS: what it says instead
    anchor: str = ""             # where the contents table links to, on SEC.gov
    under: str = ""              # NOT_FOUND: the section its text is probably under

    @property
    def name(self) -> str:
        return NAMES[self.key]


@dataclass(frozen=True)
class FilingText:
    """A 10-K or 10-Q as text: what the store keeps, and the comparison
    reads. ``notes`` names each note to the accounts by its label."""

    form: str
    parts: tuple[Part, ...] = field(repr=False)
    sections: tuple[Section, ...]
    notes: Mapping[str, str] = field(default_factory=dict, repr=False)
    version: int = READER_VERSION

    def __post_init__(self) -> None:
        if self.form not in FORMS:
            raise ValueError(f"only {' and '.join(FORMS)} reports are read, not {self.form!r}")
        if not self.parts:
            raise ValueError("a report needs some text")

    def section(self, key: str) -> Section | None:
        return next((s for s in self.sections if s.key == key), None)

    def name_of(self, label: str) -> str:
        """A label in words: "Risk factors", or "Note: Debt"."""
        return f"Note: {self.notes[label]}" if label in self.notes else NAMES.get(label, label)

    def to_json(self) -> str:
        return json.dumps({
            "version": self.version, "form": self.form, "notes": dict(self.notes),
            "sections": [[s.key, s.state, s.words, s.quote, s.anchor, s.under]
                         for s in self.sections],
            "parts": [[p.text, p.section, p.kind] for p in self.parts]},
            ensure_ascii=False, separators=(",", ":"))

    @classmethod
    def from_json(cls, text: str) -> FilingText:
        raw = json.loads(text)
        return cls(raw["form"], tuple(Part(*p) for p in raw["parts"]),
                   tuple(Section(*s) for s in raw["sections"]), raw["notes"], raw["version"])


def group_of(label: str) -> str:
    """The section a label belongs to: every note is ``NOTES``."""
    return NOTES if label.startswith(NOTE) else label


def read_filing(html: str, form: str) -> FilingText:
    """A 10-K's or 10-Q's HTML as labelled text. Raises ``ValueError`` for
    another form, or a document with no text."""
    if form not in FORMS:
        raise ValueError(f"only {' and '.join(FORMS)} reports are read, not {form!r}")
    return label_blocks(read_blocks(html), form)


def label_blocks(blocks: Sequence[Block], form: str) -> FilingText:
    """``read_filing`` from the blocks on."""
    labeller = _Labeller(blocks, form)
    labels = labeller.labels()
    parts = tuple(Part(b.text, label, _kind(b, label))
                  for b, label in zip(labeller.blocks, labels, strict=True))
    notes = {}
    for block, label in zip(labeller.blocks, labels, strict=True):
        if label.startswith(NOTE) and label not in notes:
            notes[label] = _note_name(block)
    return FilingText(form, parts, labeller.sections(labels), notes)


_NOTE_NUMBER = _any_case(r"^\W*(note|notes)?\s*\(?\d+[a-z]?\)?[\s.:\-]*")


def _note_name(first: Block) -> str:
    """A note's title: its first line without its number, or its XBRL name in
    words when that line is a paragraph."""
    title = _NOTE_NUMBER.sub("", first.text)
    if title and len(first.text) < 110:
        return title[:70]
    tag = first.note.split(":")[-1].replace("TextBlock", "").replace("Disclosure", "")
    return re.sub(r"(?<!^)(?=[A-Z])", " ", tag)


def _kind(block: Block, label: str) -> str:
    """Whether a block is compared (module docstring)."""
    if label == "exhibits":
        few = block.table and len(re.findall(r"[A-Za-z]{2,}", block.text)) < 4
        return ROW if few else TEXT
    if block.table:
        return ROW
    if _EXHIBIT_ROW.match(block.text):
        return TEXT
    if block.beside_figures and not is_sentence_end(block.text):
        return ROW
    return HEADING if _is_title(block) else TEXT


def _is_title(block: Block) -> bool:
    return ((block.bold or block.italic or block.text.isupper())
            and not _LIST_ITEM.match(block.text) and not is_sentence_end(block.text)
            and not _SAYS & set(re.findall(r"[a-z]+", block.text.lower())))


# ----------------------------------------------------------------- the labeller
@dataclass(frozen=True)
class _Item:
    """An "Item 7" line: a heading, or a row of the contents table."""

    at: int                      # the block's index
    key: str                     # its section, or OTHER
    number: str                  # "7", "7A"

    @property
    def rank(self) -> tuple[int, str]:
        return int(re.match(r"\d+", self.number).group()), self.number


@dataclass(frozen=True, order=True)
class _Start:
    """Where a section starts, and how that was found: an "item" heading, a
    "link" from the contents, a "title", or a "stop" that only ends one."""

    at: int
    key: str
    how: str


class _Labeller:
    """The rules of the module docstring, on one report's blocks."""

    def __init__(self, blocks: Sequence[Block], form: str) -> None:
        self.blocks = [_item_first(b) for b in blocks]
        self.form = form
        self._running = _running_heads(self.blocks)
        items, titles = self._headings()
        self._contents = self._find_contents(items)
        self._items = [i for i in items if i.at not in self._contents]
        self._titles = [t for t in titles if t.at not in self._contents]
        # A report laid out as a glossy one, with an index in place of headings.
        self._index_only = bool(self._contents) and not self._items
        self._starts = [_Start(i.at, i.key, "item") for i in self._items]
        self._listed: dict[str, str] = {}               # what the contents say of a section
        self._links: dict[str, tuple[str, ...]] = {}
        self._anchors = {a: i for i, b in reversed(list(enumerate(self.blocks)))
                         for a in b.anchors}
        self._quotes: dict[str, str] = {}               # the short text under a heading
        self._pages: dict[str, list[tuple[int, int]]] = {}
        self._offset = self._page_offset()
        self._read_contents()
        for key in _SEARCH[form]:
            self._search(key)
        self._settle_starts()

    # ---------------------------------------------------- headings, contents
    def _headings(self) -> tuple[list[_Item], list[_Start]]:
        """Every item line, and every title that stands alone. A running head
        ("Item 7. Management's discussion" on each page) counts once."""
        items: list[_Item] = []
        titles: list[_Start] = []
        part, seen = "1", set()
        for i, block in enumerate(self.blocks):
            text = block.text.strip()
            item = _ITEM.match(text)
            if item and i in self._running:
                mark = (part, item.group(2), (item.group(3) or "").lower())
                if mark in seen or not item.group(4).strip():
                    continue
                seen.add(mark)
            line = _PART_LINE.match(text) if len(text) < 60 else None
            if line:
                part = _PARTS[line.group(1).lower()]
            if item and len(text) < 330:
                if item.group(1):
                    part = _PARTS[item.group(1).lower()]
                found = self._item(i, item)
                if found:
                    items.append(found)
            elif len(text) < 130 and not block.links and not (
                    block.table and re.search(r"\d", text)):
                title = _TITLE_TAIL.sub("", text.lower()).strip(" .:")
                if i in self._running:
                    if title in seen:
                        continue
                    seen.add(title)
                key = self._title_key(i, title)
                if key:
                    titles.append(_Start(i, key, "stop" if key == "stop" else "title"))
        return items, titles

    def _item(self, i: int, item: re.Match) -> _Item | None:
        number = item.group(2) + (item.group(3) or "").upper()
        title = item.group(4).strip()
        if not title and i + 1 < len(self.blocks):
            title = self.blocks[i + 1].text[:120]       # "Item 7." alone on its line
        title = title.lower()
        if _REFERENCE.match(title):                     # "Item 7 of this report"
            return None
        if self.form == QUARTERLY:
            key = next((k for k, words in _ITEMS_10Q if words in title[:90]), None)
            if key is None and _OTHER_ITEM.search(title[:120]):
                key = OTHER
        else:
            key = _ITEMS_10K.get(number)
            if key and not _IN_TITLE[key].search(title[:140]):
                key = OTHER if _OTHER_ITEM.search(title[:120]) else None
            if key is None and number not in _ITEMS_10K and (
                    not title or _OTHER_ITEM.search(title[:140])):
                key = OTHER
        return _Item(i, key, number) if key else None

    def _title_key(self, i: int, title: str) -> str | None:
        """The section a lone title starts, "stop", ``OTHER`` or None."""
        block, text = self.blocks[i], self.blocks[i].text.strip()
        if _STOP.match(title):
            return "stop"
        if _OTHER_TITLE.match(title):
            return OTHER
        if not (block.bold or text.isupper() or block.anchors
                or len(text.split()) >= 2 and text[0].isupper()):
            return None
        for key, pattern in _ALONE.items():
            if pattern.fullmatch(title):
                rows = sum(b.table for b in self.blocks[i + 1:i + 16])
                # A statement's name heads the statement only above its rows.
                return None if key == "fs" and _STATEMENT.match(title) and rows < 9 else key
        return None

    def _find_contents(self, items: list[_Item]) -> set[int]:
        """The contents table's blocks: the first run of five or more items
        with next to nothing between them, and the rows around it."""
        found: set[int] = set()
        run: list[_Item] = []
        last_page: int | None = None

        def close() -> None:
            nonlocal last_page
            numbers = {item.number for item in run}
            first = last_page is None or bool(run) and self._page(run[0].at) <= last_page + 1
            if len(run) >= 5 and len(numbers) >= 4 and numbers & {"1", "1A", "2", "3"} and first:
                found.update(item.at for item in run)
                last_page = self._page(run[-1].at)
            run.clear()

        for item in items:
            if run and (self._words_between(run[-1].at, item.at) > 45
                        or self.form == ANNUAL and item.rank <= run[-1].rank):
                close()
            if self.form == QUARTERLY and any(item.key == r.key != OTHER for r in run):
                close()
            block = self.blocks[item.at]
            if run or block.table or block.links or _LOOKS_LISTED.search(block.text):
                run.append(item)
        close()
        return self._rows_around(found) if found else self._unnumbered_contents()

    def _rows_around(self, found: set[int]) -> set[int]:
        blocks, n = self.blocks, len(self.blocks)
        first, last = min(found), max(found)
        if self._page(last) - self._page(first) <= 3:
            found.update(range(first, last + 1))
        while last + 1 < n and (_is_contents_row(blocks[last + 1]) or (
                last + 2 < n and _is_contents_row(blocks[last + 2])
                and len(blocks[last + 1].text) < 130
                and self._page(last + 1) == self._page(last))):
            last += 1
            found.add(last)
        while first > 0 and (_is_contents_row(blocks[first - 1]) or (
                first > 1 and _is_contents_row(blocks[first - 2])
                and len(blocks[first - 1].text) < 130)):
            first -= 1
            found.add(first)
        return found

    def _unnumbered_contents(self) -> set[int]:
        """A contents table without item numbers: ten or more rows running,
        near the front."""
        found: set[int] = set()
        run: list[int] = []
        for i, block in enumerate(self.blocks[:400]):
            follows = i + 1 < len(self.blocks) and _is_contents_row(self.blocks[i + 1])
            if _is_contents_row(block) or len(block.text) < 60 and run and follows:
                run.append(i)
                continue
            if len(run) >= 10:
                found.update(run)
            run = []
        if len(run) >= 10:
            found.update(run)
        return found

    def _words_between(self, a: int, b: int) -> int:
        return sum(len(self.blocks[i].text.split()) for i in range(a + 1, b)
                   if i not in self._running and not _is_contents_row(self.blocks[i]))

    def _page(self, i: int) -> int:
        return self.blocks[i].page

    # --------------------------------------------------------- each section
    def _page_offset(self) -> int | None:
        """What to add to a printed page number for the page counted from the
        file's breaks: the difference most running heads agree on."""
        votes = Counter(self.blocks[i].page - int(number) for i in self._running
                        for number in re.findall(r"(?<!\d)\d{1,3}(?!\d)", self.blocks[i].text))
        if not votes:
            return None
        offset, count = votes.most_common(1)[0]
        return offset if count >= 10 else None

    def _read_contents(self) -> None:
        """What the contents table says of each section, and links to."""
        blocks, n = self.blocks, len(self.blocks)
        for i in sorted(self._contents):
            item = _ITEM.match(blocks[i].text)
            title = item.group(4) if item else ""
            key = next((k for k in _SEARCH[self.form]
                        if item and _IN_TITLE[k].search(title[:150])), None)
            if key is None or key in self._listed:
                continue
            more, j = "", i + 1
            while j < min(n, i + 7) and len(blocks[j].text) < 120 \
                    and not _ITEM.match(blocks[j].text):
                more += " " + blocks[j].text
                j += 1
            self._listed[key] = (_IN_TITLE[key].sub("", title) + " " + more).strip()
            # A row's link may sit on its page number, a block of its own.
            beside = i + 1 < n and not _ITEM.match(blocks[i + 1].text)
            self._links[key] = blocks[i].links + (blocks[i + 1].links if beside else ())

    def _search(self, key: str) -> None:
        """Where ``key`` starts when its heading has too little under it, or
        there's none: the module docstring's rules 2 and 3."""
        blocks, n = self.blocks, len(self.blocks)
        have = [s for s in self._starts if s.key == key]
        size = sum(self._length(s.at) for s in have)
        if key == "exhibits" and have and size < 500:   # the list itself often comes later
            self._starts += [t for t in self._titles if t.key == key and t.at > have[0].at
                             and _EXHIBIT_TITLE.match(blocks[t.at].text.strip())]
        if have and size >= (_LONG if key in _LONG_SECTIONS else _SHORT):
            return
        said = " ".join(blocks[j].text for s in have for j in range(s.at + 1, min(s.at + 5, n))
                        if j not in self._running and not _ITEM.match(blocks[j].text))[:500]
        if have:
            self._quotes[key] = said
            if key in _CAN_POINT and (self.form == QUARTERLY
                                      or not re.search(r"pages? \d", said)):
                return                                  # short on purpose
        if self._find_by_pages(key, said, bool(have)):
            return
        listed = self._listed.get(key, "")
        if not have:
            if _NOT_GIVEN.search(listed):
                return
            linked = [self._anchors[a] for a in self._links.get(key, ())
                      if a in self._anchors and self._anchors[a] not in self._contents]
            if linked:
                self._starts.append(_Start(min(linked), key, "link"))
                return
        first, last = min(self._contents, default=0), max(self._contents, default=-1)
        self._starts += [t for t in self._titles if t.key == key and (
            t.at > last or not self._contents or self._index_only and t.at < first)]

    def _find_by_pages(self, key: str, said: str, have: bool) -> bool:
        """The pages a pointer or the index gives for ``key``."""
        text = said if have else (self._listed.get(key, "") if self._index_only else "")
        if self._offset is None or not text:
            return False
        if have or not self._index_only:
            text = " ".join(_PAGES_NAMED.findall(text))
        last = max(b.page for b in self.blocks)
        found = []
        for first, to, one in _PAGES.findall(text):
            a, b = int(first or one), int(to or one)
            if 0 < a <= b <= last:
                found.append((a + self._offset, b + self._offset))
        if found:
            self._pages[key] = found
        return bool(found)

    def _length(self, at: int) -> int:
        """The words from a start to the next one."""
        end = min((s.at for s in self._starts if s.at > at), default=len(self.blocks))
        return sum(len(self.blocks[i].text.split()) for i in range(at + 1, end)
                   if i not in self._running)

    def _settle_starts(self) -> None:
        """Add the titles that end a section, and keep one start a block."""
        starts, titles = self._starts, self._titles
        items = [s.at for s in starts if s.how == "item"]
        if any(s.how in ("title", "link") for s in starts):
            starts += [t for t in titles if t.key == OTHER]
        starts += [_Start(t.at, OTHER, "stop") for t in titles
                   if t.how == "stop" and t.at > min(items, default=0)]
        if not self._index_only:                        # accounts printed after the last item
            tagged = next((i for i, b in enumerate(self.blocks) if b.note), len(self.blocks))
            starts += [t for t in titles
                       if t.key == "fs" and max(items, default=0) < t.at <= tagged]
        firm = {s.at for s in starts if s.how != "title"}
        self._starts = sorted({s for s in starts if s.how != "title" or s.at not in firm})

    # ---------------------------------------------------------- the labels
    def labels(self) -> list[str]:
        labels = self._from_starts()
        self._from_pages(labels)
        for i, block in enumerate(self.blocks):
            if i in self._contents:
                labels[i] = CONTENTS
            elif i in self._running:
                labels[i] = RUNNING
            elif block.note and not block.note.lower().startswith(("cyd:", "ecd:")):
                labels[i] = NOTE + block.note_id        # cyd, ecd: cybersecurity and pay
        return labels

    def _from_starts(self) -> list[str]:
        """Each block's section by the last start before it."""
        at = {s.at: s for s in self._starts}
        key, how, labels = FRONT, "item", []
        for i, block in enumerate(self.blocks):
            start = at.get(i)
            if start and self._takes_over(start, key, how, block):
                key, how = start.key, "item" if start.how == "stop" else start.how
            labels.append(key)
        return labels

    @staticmethod
    def _takes_over(start: _Start, key: str, how: str, block: Block) -> bool:
        """Whether ``start`` ends the section ``key``. A lone title that isn't
        a section's own ends only what a title began, and a "stop" only the
        short sections: "Forward-looking statements" sits inside long ones."""
        if start.key == OTHER and start.how == "title":
            return how != "item" and key != "fs"
        if start.how == "stop" and key not in _STOPPABLE:
            return bool((_STOPS_ACCOUNTS if key == "fs" else _STOPS_ANYTHING).match(block.text))
        return True

    def _from_pages(self, labels: list[str]) -> None:
        """Sections the index gives by page, the narrowest last so it wins."""
        pages, first_only = self._page_ranges()
        blocks, n = self.blocks, len(self.blocks)
        for key, ranges in sorted(pages.items(), key=lambda kv: -sum(b - a for a, b in kv[1])):
            for first, last in ranges:
                on_page = next((i for i, b in enumerate(blocks) if b.page == first), None)
                if on_page is None:
                    continue
                begin = next((t.at for t in self._titles
                              if t.key == key and self._page(t.at) == first), on_page)
                others = {t.at for t in self._titles if t.key not in (key, "stop")}
                for i in range(begin, n):
                    if self._page(i) > last or first_only and i > begin and i in others:
                        break
                    if i not in self._contents:
                        labels[i] = key

    def _page_ranges(self) -> tuple[dict[str, list[tuple[int, int]]], bool]:
        """The page ranges, and whether the index gives only first pages: each
        section then runs to the next one's."""
        ranges = self._pages
        single = [a == b for found in ranges.values() for a, b in found]
        if not (self._index_only and single and sum(single) > 0.6 * len(single)):
            return ranges, False
        firsts = {a for found in ranges.values() for a, _b in found}
        for i in self._contents:
            item = _ITEM.match(self.blocks[i].text)
            if item:
                firsts |= {int(x) + self._offset for x in re.findall(
                    r"(?<!\d)(\d{1,3})(?:\s*-\s*\d{1,3})?(?!\d)", item.group(4)[-24:])}
        end = max(b.page for b in self.blocks) + 1

        def run_on(key: str, a: int, b: int) -> tuple[int, int]:
            if b > a:
                return a, b
            following = min((f for f in firsts if f > a), default=end)
            # The next section may start on this one's last page.
            return a, max(a, following - (key not in ("mda", "business")))
        return {key: [run_on(key, a, b) for a, b in found]
                for key, found in ranges.items()}, True

    # ---------------------------------------------------------- the states
    def sections(self, labels: list[str]) -> tuple[Section, ...]:
        words = Counter()
        for block, label in zip(self.blocks, labels, strict=True):
            words[label] += len(block.text.split())
        out: list[Section] = []
        for key in WANTED[self.form]:
            state = self._state(key, words[key])
            under = ""
            if state == NOT_FOUND:
                under = next((s.key for s in reversed(out) if s.state == FOUND), FRONT)
            anchor = next((a for a in self._links.get(key, ()) if a in self._anchors
                           and self._anchors[a] not in self._contents), "")
            out.append(Section(key, state, words[key],
                               self._quotes.get(key, "") if state == POINTS else "",
                               anchor, under))
        return tuple(out)

    def _state(self, key: str, words: int) -> str:
        starts = [s for s in self._starts if s.key == key]
        if key in self._pages:
            pages, _first_only = self._page_ranges()
            noted = any(b.note and first <= b.page <= last
                        for b in self.blocks for first, last in pages[key])
            return IN_NOTES if words < 30 and noted else FOUND
        if starts:
            only_items = all(s.how == "item" for s in starts)
            return POINTS if key in self._quotes and only_items else FOUND
        listed = self._listed.get(key)
        if self._contents and (listed is None or _NOT_GIVEN.search(listed)):
            return ABSENT
        return NOT_FOUND


# ------------------------------------------------------------- shapes of a block
def _item_first(block: Block) -> Block:
    """An index row that puts its pages before the item, turned round."""
    match = _PAGES_FIRST.match(block.text) if len(block.text) < 260 else None
    if match is None:
        return block
    return replace(block, text=f"{match.group(2).strip()} {match.group(1).strip()}")


def _is_contents_row(block: Block) -> bool:
    """It links into the file, ends in a page number, or is only one."""
    return (bool(block.links)
            or len(block.text) < 200 and bool(_ENDS_IN_PAGE.search(block.text))
            or bool(_ONLY_PAGE.fullmatch(block.text.lower())))


_PAGE_NUMBER = re.compile(r"[-– ]*(page )?[\divx]{1,5}[-– ]*")
_ITEM_HEAD = re.compile(r"(part (i{1,3}|iv)[\s,]*)?(items? [\d abc,and]+)")
_REPORT_HEAD = re.compile(r"form 10-0|form 10-[kq]|table of contents|^\d* ?\|")
_NAME_AND_PAGE = re.compile(r"\D+ 0|0 \D+")


def _running_heads(blocks: Sequence[Block]) -> set[int]:
    """The running heads, feet and page numbers: short text that recurs on
    many pages once its figures are masked."""
    def masked(text: str) -> str:
        return re.sub(r"\d+", "0", text.lower())

    pages: dict[str, set[int]] = {}
    for block in blocks:
        if len(block.text) <= 130 and len(block.text.split()) <= 16:
            pages.setdefault(masked(block.text), set()).add(block.page)
    enough = max(5, 0.12 * max(b.page for b in blocks))
    often = {text for text, on in pages.items() if len(on) >= enough}
    out = set()
    for i, block in enumerate(blocks):
        text = masked(block.text)
        if (_PAGE_NUMBER.fullmatch(block.text.lower())
                or _ITEM_HEAD.fullmatch(text) and len(pages.get(text, ())) >= 2
                or text in often and (
                    not block.table or _REPORT_HEAD.search(text)
                    or len(text.split()) <= 8 and _NAME_AND_PAGE.fullmatch(text))):
            out.add(i)
    return out
