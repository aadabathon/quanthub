"""What a 10-K or 10-Q added, dropped and reworded against an earlier one
(FC, D196).

The last of Filing compare's three steps. ``compare`` takes two reports as
``filing_sections.read_filing`` gives them, and says what changed, by
paragraph. Word counts and the standard library: no model, no opinion.

**The unit is a sentence,** of every paragraph the reader marked as text.
Each gets a **key**: its words in lower case, with every figure, date, month
and quarter masked as ``0``. So "Revenue rose 12% in 2026" and "Revenue rose
9% in 2025" have one key. Two exceptions:

- **an exhibit's own number** ("10.23") is left out of its key, since the
  list is renumbered whenever one joins or leaves;
- **an accounting standard's number** is kept: ASU 2023-07 isn't ASU 2023-09.

**Step 1, match.** In order, and wherever each sentence sits in the other
report:

1. the same text (``SAME``), or the same but for an exhibit's number;
2. the same key: ``FIGURES``, only a figure or a date differs. A sentence of
   ``MOVED_WORDS`` words or more in another section is ``MOVED``;
3. a sentence whose key the other report has, once more or once less than
   this one: ``REPEATED``;
4. sentences only cut or joined differently: ``RECUT`` (see ``_recut``).

**Step 2, pair what's left.** For an old sentence a and a new one b, with N
the sentences in both reports and df(t) those holding the word t::

    w(t)   = ln((N + 1) / df(t))
    S(a,b) = 2 * sum of w over the words in common / (sum of w in a + in b)

S is Dice's coefficient with each word weighed by its inverse document
frequency: 1 for the same words, 0 for none in common. Rare words count
most, so two sentences don't pair on "the Company may". A word used twice
counts twice, up to the smaller count of the two.

Pairs with S of ``PAIR`` or more are ``REWORDED``, the best pair first and
each sentence once. ``SAME_SECTION`` is added for two in the same section,
which only settles near ties. A pair that differs in small words alone (a,
the, that) is ``MINOR``. *Not, no, may, will, could, would, any* and
*certain* aren't small: they change what's said.

**Step 3, what's left** is ``ADDED`` or ``DROPPED``, unless its words stand
in the other report as a heading or a table's row (``REPEATED``).

**A 10-Q's extra reports.** Text that's new since last quarter is often last
year's text for the season. An added or reworded sentence that another
earlier report has, whole or in at least ``SEEN_SHARE`` of its runs of
``SEEN_RUN`` words, is ``SEEN``.

**Order.** Paragraphs with the most words added and dropped come first. It's
a rough guide: the design found the top half held 35 of 41 paragraphs a
reader called notable. Weighing rare words did no better.

**What it assumes:**

- A sentence ends at ". ", "! " or "? " before a capital, or at a semicolon.
  Abbreviations (``_ABBREVIATION``) don't end one.
- Sentences with under ``FEWEST_WORDS`` words are too short to say anything
  alone, and aren't compared.
- ``PAIR`` is a judgment, set on 14 companies' reports. Lower, and unrelated
  sentences pair. Higher, and a rewrite reads as one dropped and one added.

**How far to trust it** (D196). In 16 companies' annual reports the rules
hadn't seen, with edits planted: all 320 added sentences were flagged, and
all 960 with one word swapped or a third of them. Of 320 dropped ones, 314
were: the other six are said more than once. With only the figures changed
and 20 paragraphs moved, 6 of 35,006 sentences were flagged, each cut by a
page or a move. A changed figure in a sentence that's otherwise the same is
counted, not listed, except in the short list ``Comparison.figures``.
"""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from difflib import SequenceMatcher

from quant_hub.data.filing_sections import (
    ABSENT,
    CONTENTS,
    FOUND,
    FRONT,
    IN_NOTES,
    NAMES,
    NOT_FOUND,
    NOTES,
    OTHER,
    POINTS,
    RUNNING,
    TEXT,
    WANTED,
    FilingText,
    Section,
    group_of,
)

PAIR = 0.55
SAME_SECTION = 0.03
FEWEST_WORDS = 3
MOVED_WORDS = 8                  # a shorter sentence is said in many places
SEEN_RUN, SEEN_SHARE = 4, 0.85
FRONT_WORDS = 12                 # the cover's names and boxes are shorter than a sentence
_COMMON = 400                    # a word in more leftovers than this finds no pair by itself
_ROUGH = 0.2                     # so the first look at a pair is this much more lenient

SAME, FIGURES, MOVED, REPEATED, RECUT, MINOR, SEEN = (
    "same", "figures", "moved", "repeated", "recut", "minor", "seen")
ADDED, DROPPED, REWORDED = "added", "dropped", "reworded"
#: What the list shows, and what's counted but not listed.
LISTED = (ADDED, DROPPED, REWORDED)
QUIET = (FIGURES, MOVED, REPEATED, RECUT, MINOR, SEEN)

#: Where a changed figure isn't already in the accounts or their discussion.
FIGURE_SECTIONS = frozenset(("business", "risk", "legal", "cyber", FRONT))

_SMALL = frozenset(
    "a an the of to in on at by for from with and or as that which this these those our we us its "
    "it is are was were be been has have had can such all other also".split())


# ------------------------------------------------------------------ the result
@dataclass(frozen=True)
class Run:
    """A stretch of a paragraph, ``marked`` when it's what changed."""

    text: str
    marked: bool = False


@dataclass(frozen=True)
class Change:
    """One sentence: ``text`` as the newer report has it (the older one's,
    when dropped), and ``was``, the older sentence it matches or pairs with.
    ``score`` is S for a reworded one."""

    kind: str
    section: str                 # its label
    name: str                    # and that in words
    text: str
    was: str = ""
    score: float = 0.0
    seen_in: str = ""            # SEEN: which earlier report


@dataclass(frozen=True)
class FigureChange:
    """A sentence outside the accounts where only a figure moved, and by how
    much of the older figure at most (0.25: a quarter)."""

    change: Change
    moved: float


@dataclass(frozen=True)
class Passage:
    """A changed paragraph. ``added`` and ``dropped`` count words, figures
    aside. ``new`` and ``old`` are its text with what changed marked: ``old``
    holds every older paragraph its sentences came from."""

    kind: str
    section: str
    name: str
    added: int
    dropped: int
    new: tuple[Run, ...] = field(repr=False)
    old: tuple[Run, ...] = field(repr=False)
    changes: tuple[Change, ...] = field(repr=False)
    at: int                      # its first and last part, in the newer report, or in the
    until: int                   # older one when ``in_old`` (a dropped paragraph)
    in_old: bool
    place: tuple[int, int]       # sorts paragraphs as filed
    also: tuple[str, ...] = ()   # other sections with the same new paragraph

    @property
    def words(self) -> int:
        return self.added + self.dropped

    @property
    def starts(self) -> str:
        """The first words that changed, for the list."""
        return next((c.text for c in self.changes if c.kind != REWORDED),
                    self.changes[0].text)


@dataclass(frozen=True)
class SectionRow:
    """A section and what the comparison says of it: its paragraphs added,
    dropped and reworded, and in ``says`` what those counts don't tell."""

    key: str
    name: str
    state: str
    added: int
    dropped: int
    reworded: int
    says: str = ""

    @property
    def changed(self) -> int:
        return self.added + self.dropped + self.reworded


@dataclass(frozen=True)
class Comparison:
    """A report against an earlier one. ``passages`` are the most changed
    first; ``quiet`` holds the sentences counted but not listed, by kind."""

    new: FilingText = field(repr=False)
    old: FilingText = field(repr=False)
    passages: tuple[Passage, ...] = field(repr=False)
    quiet: Mapping[str, tuple[Change, ...]] = field(repr=False)
    figures: tuple[FigureChange, ...] = field(repr=False)
    sections: tuple[SectionRow, ...]
    words: int                   # in the newer report's compared sentences
    flagged: int                 # of them, in added and reworded sentences

    @property
    def share(self) -> float:
        """How much of the newer report's text is new or reworded."""
        return self.flagged / self.words if self.words else 0.0

    def as_filed(self) -> tuple[Passage, ...]:
        return tuple(sorted(self.passages, key=lambda p: p.place))


def compare(new: FilingText, old: FilingText,
            earlier: Sequence[tuple[str, FilingText]] = ()) -> Comparison:
    """``new`` against ``old`` (module docstring). ``earlier`` holds more
    earlier reports with what to call each ("last year's 10-K"): what they
    already said isn't news."""
    if new.form != old.form:
        raise ValueError(f"a {new.form} is compared with a {new.form}, not a {old.form}")
    a, b = _Report(old), _Report(new)
    _match(b, a)
    _pair(b, a)
    for name, text in earlier:
        _mark_seen(b, _Report(text), name)
    passages = _passages(b, a)
    quiet = {kind: tuple(b.change(s) for s in b.sentences if s.kind == kind) for kind in QUIET}
    quiet[REPEATED] += tuple(a.change(s) for s in a.sentences if s.kind == REPEATED)
    return Comparison(
        new, old, passages, quiet, _figure_changes(b), _section_rows(new, old, passages),
        sum(len(s.text.split()) for s in b.sentences),
        sum(len(s.text.split()) for s in b.sentences if s.kind in (ADDED, REWORDED)))


# ------------------------------------------------------------------- sentences
_SENTENCE_END = re.compile(
    r"[.!?][\"')\]]*\s+(?=[\"'(\[]*[A-Z0-9•])|;\s+(?=and |or |[a-z(])")
_ABBREVIATION = re.compile(
    r"(?:\b(?:Inc|Corp|Co|Ltd|No|Nos|v|vs|Mr|Ms|Mrs|Dr|Jr|Sr|St|et al|e\.g|i\.e|approx|Sec|Art|"
    r"Jan|Feb|Mar|Apr|Aug|Sept|Sep|Oct|Nov|Dec|Fed|Cal|Del|Supp|Ex|L\.P|N\.A|N\.V|S\.A|U\.S|"
    r"U\.K|E\.U|D\.C|[A-Z])\.)[\"')\]]*\s*$")


def sentences(text: str) -> list[str]:
    """A paragraph's sentences (module docstring, "What it assumes")."""
    out, start = [], 0
    for end in _SENTENCE_END.finditer(text):
        if not _ABBREVIATION.search(text[start:end.start() + 1]):
            out.append(text[start:end.end()].strip())
            start = end.end()
    rest = text[start:].strip()
    return [*out, rest] if rest else out


_STANDARD = re.compile(r"\b20\d\d-\d\d\b")
_STANDARD_NAMED = re.compile(r"\basus?\b|accounting standards? updates?")
_AS_LETTERS = str.maketrans("0123456789-", "abcdefghijx")
_STANDARD_WORD = "std"
# What the key masks, in order: each step reads what the one before left.
_MASKS = tuple((re.compile(pattern), mask) for pattern, mask in (
    (r"\bq[1-4]\b", "0"),
    (r"\b(january|february|march|april|may(?= \d)|june|july|august|september|october|november|"
     r"december|jan\.|feb\.|mar\.|apr\.|aug\.|sept?\.|oct\.|nov\.|dec\.)(?= ?\d|,)", "0"),
    (r"\(?[$€£¥]?\d[\d,]*(?:\.\d+)?\)?%?", "0"),
    (r"\b0(?:st|nd|rd|th)\b", "0"),
    (r"\b(first|second|third|fourth) (?:fiscal )?quarters?\b", "0 quarter"),
    (r"\b(three|six|nine|twelve|0)(?: and (?:three|six|nine|twelve|0))?[ -]"
     r"(months?|weeks?|quarters?)\b", r"0 \2"),
    (r"0 (million|billion|thousand|trillion)\b", "0"),
    (r"[^a-z0-9%$ ]+", " "),
    (r"\b0(?: 0)+\b", "0")))


def key(sentence: str) -> str:
    """A sentence's words with its figures and dates masked (module
    docstring). A standard's number becomes a word of letters, so the masks
    leave it."""
    text = sentence.lower()
    if _STANDARD_NAMED.search(text):
        text = _STANDARD.sub(
            lambda m: f" {_STANDARD_WORD}{m.group().translate(_AS_LETTERS)} ", text)
    for pattern, mask in _MASKS:
        text = pattern.sub(mask, text)
    return " ".join(text.split())


def _words(sentence_key: str) -> list[str]:
    return [w for w in sentence_key.split() if w != "0"]


def _plain(text: str) -> str:
    """The text without case or punctuation, figures kept."""
    return re.sub(r"[^a-z0-9%$.]+", " ", text.lower()).strip(" .")


# An exhibit's own number or letter, at the start: "10.23*", "(10)(d)", "10-ii", "101.INS".
_EXHIBIT_NUMBER = re.compile(
    r"^[\W_]*(?:exhibit\s+)?(?:\(?\d{1,3}(?!\d)\)?(?:[.\-]\d+|[.\-]?\s?\([a-z\d]{1,4}\)|"
    r"-[a-z]{1,2}\b|\.?[a-z]\b|\.\s?(?:ins|sch|cal|def|lab|pre)\b)*|(?:\([a-z]{1,4}\))+)[\W_]*",
    re.IGNORECASE)
_FILED_ELSEWHERE = re.compile(
    r"incorporated (?:herein )?by (?:this )?reference|"
    r"(?:filed|furnished) (?:herewith|as exhibit)", re.IGNORECASE)


class _Sentence:
    """One sentence, and what the comparison finds of it."""

    __slots__ = ("text", "body", "key", "words", "section", "group", "paragraph", "at",
                 "kind", "match", "score", "seen_in")

    def __init__(self, text: str, body: str, section: str, paragraph: int, at: int) -> None:
        self.text = text                     # as filed
        self.body = body                     # without an exhibit's number
        self.key = key(body)
        self.words = _words(self.key)
        self.section, self.group = section, group_of(section)
        self.paragraph, self.at = paragraph, at
        self.kind: str | None = None
        self.match: _Sentence | None = None
        self.score = 0.0
        self.seen_in = ""

    def pair_with(self, other: _Sentence, kind: str, score: float = 0.0) -> None:
        for one, two in ((self, other), (other, self)):
            one.match, one.kind, one.score = two, kind, score


@dataclass
class _Paragraph:
    section: str
    part: int                                # the report's part it starts at,
    text: str
    until: int                               # and the last one, when a page break cut it
    pieces: list[tuple[str, _Sentence | None]] = field(default_factory=list)


class _Report:
    """A report's paragraphs and sentences, for matching."""

    def __init__(self, filing: FilingText) -> None:
        self.filing = filing
        self.paragraphs = self._join()
        self.sentences: list[_Sentence] = []
        for i, paragraph in enumerate(self.paragraphs):
            self._split(i, paragraph)
        self.keys = {s.key for s in self.sentences}
        # Everything in the report, tables and headings too, for step 3.
        self.everything = " " + " ".join(key(p.text) for p in filing.parts) + " "

    def _join(self) -> list[_Paragraph]:
        """The compared paragraphs, those a page break cut in two joined:
        one that starts in lower case after one that doesn't end."""
        out: list[_Paragraph] = []
        for i, part in enumerate(self.filing.parts):
            if part.kind != TEXT or part.section in (CONTENTS, RUNNING):
                continue
            if part.section == FRONT and len(part.text.split()) < FRONT_WORDS:
                continue
            last = out[-1] if out else None
            if (last and last.section == part.section and part.text[:1].islower()
                    and not last.text.endswith(tuple(".:;!?\"')"))):
                last.text += " " + part.text
                last.until = i
            else:
                out.append(_Paragraph(part.section, i, part.text, i))
        return out

    def _split(self, number: int, paragraph: _Paragraph) -> None:
        text = paragraph.text
        exhibit = (_EXHIBIT_NUMBER.match(text) if paragraph.section == "exhibits"
                   or _FILED_ELSEWHERE.search(text) else None)
        label = text[:exhibit.end()] if exhibit else ""
        for body in sentences(text[len(label):]):
            sentence = _Sentence(label + body, body, paragraph.section, number,
                                 len(self.sentences))
            label = ""                       # only the first sentence has it
            said = sum(not w.startswith(_STANDARD_WORD) for w in sentence.words)
            if said >= FEWEST_WORDS:
                self.sentences.append(sentence)
            paragraph.pieces.append((sentence.text, sentence if said >= FEWEST_WORDS else None))

    def left(self) -> list[_Sentence]:
        return [s for s in self.sentences if s.kind is None]

    def change(self, s: _Sentence) -> Change:
        return Change(s.kind, s.section, self.filing.name_of(s.section), s.text,
                      s.match.text if s.match else "", round(s.score, 2), s.seen_in)


# ------------------------------------------------------------- step 1, match
def _match(new: _Report, old: _Report) -> None:
    """Steps 1.1 to 1.4 of the module docstring."""
    _match_equal(new, old, lambda s: _plain(s.text), SAME)
    _match_equal(new, old, lambda s: _plain(s.body), SAME)
    _match_equal(new, old, lambda s: s.key, FIGURES)
    # A sentence said more often than before, or less, isn't news.
    for one, other in ((new, old), (old, new)):
        for s in one.left():
            if s.key in other.keys:
                s.kind = REPEATED
    ours, theirs = new.left(), old.left()
    _recut(ours, theirs)
    _recut(theirs, ours)


def _match_equal(new: _Report, old: _Report, reading: Callable[[_Sentence], str],
                 kind: str) -> None:
    """Match the sentences ``reading`` gives the same text for, as ``kind``.
    Of several, the one in the same section and nearest the same place in its
    report."""
    waiting: dict[str, list[_Sentence]] = defaultdict(list)
    for s in old.left():
        waiting[reading(s)].append(s)
    for s in new.left():
        found = waiting.get(reading(s))
        if not found:
            continue
        here = [o for o in found if o.group == s.group] or found
        place = s.at / len(new.sentences)
        o = min(here, key=lambda o: abs(o.at / len(old.sentences) - place))
        found.remove(o)
        moved = o.group != s.group and len(s.words) >= MOVED_WORDS
        s.pair_with(o, MOVED if moved else kind)


def _recut(pieces: list[_Sentence], wholes: list[_Sentence]) -> None:
    """Mark ``pieces`` that are only ``wholes`` cut or joined differently.

    Leftovers that follow one another in a paragraph are one run of words. A
    piece must sit whole inside a run of the other report's, small words at
    its ends aside: of several runs, the one where it sits in the shortest
    sentences. Those must then have no word left over but small ones:
    otherwise something was dropped, and all stay as they are."""
    runs = _runs(wholes)
    starts: dict[tuple[str, ...], set[int]] = defaultdict(set)
    for r, (words, _spans) in enumerate(runs):
        for i in range(len(words) - 2):
            starts[tuple(words[i:i + 3])].add(r)
    covered = [[False] * len(words) for words, _spans in runs]
    hits = []
    for piece in pieces:
        words = _trim(piece.key.split())
        if len(words) < 3 or piece.kind:
            continue
        found = []
        for r in starts.get(tuple(words[:3]), ()):
            run, spans = runs[r]
            at = next((i for i in range(len(run) - len(words) + 1)
                       if run[i:i + len(words)] == words), None)
            if at is not None:
                end = at + len(words)
                found.append((sum(q - p for _s, p, q in spans if p < end and q > at), r, at, end))
        if found:
            _length, r, at, end = min(found)
            covered[r][at:end] = [True] * len(words)
            hits.append((piece, r, at, end))
    whole = set()
    for (words, spans), seen in zip(runs, covered, strict=True):
        for s, i, j in spans:
            rest = [w for w, c in zip(words[i:j], seen[i:j], strict=True) if not c]
            if any(seen[i:j]) and all(w in _SMALL or w == "0" for w in rest):
                whole.add(id(s))
    for piece, r, i, j in hits:
        sources = [s for s, p, q in runs[r][1] if p < j and q > i]
        if all(id(s) in whole for s in sources):
            piece.kind = RECUT
            piece.match = sources[0]
            for s in sources:
                s.kind, s.match = RECUT, piece


_Spans = list[tuple[_Sentence, int, int]]


def _runs(left: Iterable[_Sentence]) -> list[tuple[list[str], _Spans]]:
    """Leftovers next to each other in a paragraph as one list of words, with
    where each sentence starts and ends in it."""
    out: list[tuple[list[str], _Spans]] = []
    last: _Sentence | None = None
    for s in left:
        if last is None or s.paragraph != last.paragraph or s.at != last.at + 1:
            out.append(([], []))
        words, spans = out[-1]
        spans.append((s, len(words), len(words) + len(s.key.split())))
        words += s.key.split()
        last = s
    return out


def _trim(words: list[str]) -> list[str]:
    """``words`` without the small ones at either end."""
    i, j = 0, len(words)
    while i < j and words[i] in _SMALL:
        i += 1
    while j > i and words[j - 1] in _SMALL:
        j -= 1
    return words[i:j]


# ---------------------------------------------------- steps 2 and 3, the rest
def _pair(new: _Report, old: _Report) -> None:
    """Pair the leftovers by S, then call what's left added or dropped."""
    ours, theirs = new.left(), old.left()
    holding = Counter(w for s in (*new.sentences, *old.sentences) for w in set(s.words))
    total = len(new.sentences) + len(old.sentences)
    weight = {w: math.log((total + 1) / n) for w, n in holding.items()}

    counts = [Counter(s.words) for s in theirs]
    sums = [sum(weight[w] * n for w, n in c.items()) for c in counts]
    holders: dict[str, list[int]] = defaultdict(list)
    for j, c in enumerate(counts):
        for w in c:
            holders[w].append(j)

    pairs = []
    for i, s in enumerate(ours):
        mine = Counter(s.words)
        size = sum(weight[w] * n for w, n in mine.items())
        # A first look through the rarer words only, then S on all of them.
        rough: dict[int, float] = defaultdict(float)
        for w, n in mine.items():
            if len(holders.get(w, ())) <= _COMMON:
                for j in holders.get(w, ()):
                    rough[j] += weight[w] * min(n, counts[j][w])
        for j, common in rough.items():
            if 2 * common / (size + sums[j]) < PAIR - _ROUGH:
                continue
            common = sum(weight[w] * min(n, counts[j][w]) for w, n in mine.items())
            score = 2 * common / (size + sums[j])
            if score >= PAIR:
                bonus = SAME_SECTION if s.group == theirs[j].group else 0.0
                pairs.append((score + bonus, score, i, j))
    pairs.sort(key=lambda p: -p[0])
    for _ranked, score, i, j in pairs:
        if ours[i].kind is None and theirs[j].kind is None:
            added, dropped = _changed_words(theirs[j], ours[i])
            small = not (set(added) | set(dropped)) - _SMALL
            ours[i].pair_with(theirs[j], MINOR if small else REWORDED, score)

    for one, other, kind in ((new, old, ADDED), (old, new, DROPPED)):
        for s in one.left():
            s.kind = REPEATED if f" {s.key} " in other.everything else kind


def _changed_words(old: _Sentence, new: _Sentence) -> tuple[list[str], list[str]]:
    """The words the newer sentence adds and drops, figures aside."""
    added: list[str] = []
    dropped: list[str] = []
    steps = SequenceMatcher(None, old.words, new.words, autojunk=False).get_opcodes()
    for step, i1, i2, j1, j2 in steps:
        if step != "equal":
            dropped += old.words[i1:i2]
            added += new.words[j1:j2]
    return added, dropped


def _mark_seen(new: _Report, earlier: _Report, name: str) -> None:
    """Mark what another earlier report already said (module docstring)."""
    said = {run for s in earlier.sentences for run in _runs_of(s.key)}
    for s in new.sentences:
        if s.kind in (ADDED, REWORDED):
            runs = _runs_of(s.key)
            if s.key in earlier.keys or (
                    len(runs) >= 3 and len(runs & said) / len(runs) >= SEEN_SHARE):
                s.kind, s.seen_in = SEEN, name


def _runs_of(sentence_key: str) -> set[tuple[str, ...]]:
    words = sentence_key.split()
    return ({tuple(words[i:i + SEEN_RUN]) for i in range(len(words) - SEEN_RUN + 1)}
            or {tuple(words)})


# ------------------------------------------------------------------ paragraphs
def _passages(new: _Report, old: _Report) -> tuple[Passage, ...]:
    """The changed paragraphs, the most words changed first. A dropped
    sentence goes with the new paragraph that most of its own paragraph's
    sentences went to, or makes a dropped paragraph when none did."""
    went: dict[int, Counter] = defaultdict(Counter)
    after: dict[int, int] = {}               # an old paragraph -> the new one before it
    last = -1
    for s in old.sentences:
        after.setdefault(s.paragraph, last)
        if s.match is not None:
            went[s.paragraph][s.match.paragraph] += 1
            last = s.match.paragraph

    ours: dict[int, list[_Sentence]] = defaultdict(list)
    gone: dict[int, list[_Sentence]] = defaultdict(list)
    for s in new.sentences:
        if s.kind in (ADDED, REWORDED):
            ours[s.paragraph].append(s)
    for s in old.sentences:
        if s.kind == DROPPED:
            home = went.get(s.paragraph)
            if home:
                ours[home.most_common(1)[0][0]].append(s)
            else:
                gone[s.paragraph].append(s)

    out = [_passage(new, old, p, changed, (p, 0)) for p, changed in ours.items()]
    out += [_passage(old, old, p, changed, (after[p], p + 1), in_old=True)
            for p, changed in gone.items()]
    out.sort(key=lambda p: (-p.words, p.place))
    return tuple(_merged(out))


def _passage(report: _Report, old: _Report, number: int, changed: list[_Sentence],
             place: tuple[int, int], in_old: bool = False) -> Passage:
    added = dropped = 0
    for s in changed:
        if s.kind == ADDED:
            added += len(s.words)
        elif s.kind == DROPPED:
            dropped += len(s.words)
        else:
            more, fewer = _changed_words(s.match, s)
            added, dropped = added + len(more), dropped + len(fewer)
    paragraph = report.paragraphs[number]
    compared = [s for _text, s in paragraph.pieces if s is not None]
    kind = (DROPPED if in_old else
            ADDED if all(s.kind == ADDED for s in compared) else REWORDED)
    before = sorted({s.match.paragraph if s.kind == REWORDED else s.paragraph
                     for s in changed if s.kind != ADDED})
    return Passage(
        kind, paragraph.section, report.filing.name_of(paragraph.section), added, dropped,
        () if in_old else _marked(paragraph, newer=True),
        tuple(run for p in before for run in _marked(old.paragraphs[p], newer=False)),
        tuple((old if s.kind == DROPPED else report).change(s) for s in changed),
        paragraph.part, paragraph.until, in_old, place)


def _merged(passages: list[Passage]) -> list[Passage]:
    """One entry for a paragraph filed in two places."""
    out: dict[tuple, Passage] = {}
    also: dict[tuple, list[str]] = defaultdict(list)
    for p in passages:
        same = (p.kind, tuple(key(c.text) for c in p.changes))
        if same in out:
            also[same].append(p.name)
        else:
            out[same] = p
    return [replace(p, also=tuple(also[same])) if also[same] else p
            for same, p in out.items()]


def _marked(paragraph: _Paragraph, newer: bool) -> tuple[Run, ...]:
    """A paragraph with what changed marked: whole sentences added or
    dropped, and the words that differ in a reworded one, figures too."""
    out: list[Run] = []
    for text, s in paragraph.pieces:
        if s is not None and s.kind in (ADDED, DROPPED):
            out.append(Run(text, True))
        elif s is not None and s.kind == REWORDED:
            out += _word_runs(text, s.match.text, newer)
        else:
            out.append(Run(text))
    joined: list[Run] = []
    for run in out:
        if joined and joined[-1].marked == run.marked:
            joined[-1] = Run(f"{joined[-1].text} {run.text}", run.marked)
        else:
            joined.append(run)
    return tuple(joined)


def _word_runs(text: str, other: str, newer: bool) -> list[Run]:
    """``text`` as runs, those not in ``other`` marked. Punctuation and case
    don't count."""
    mine, theirs = text.split(), other.split()
    plain = [[re.sub(r"[^a-z0-9%$.]+", "", w.lower()).strip(".") for w in side]
             for side in (mine, theirs)]
    if newer:                                # both sides must see the same steps
        steps = SequenceMatcher(None, plain[1], plain[0], autojunk=False).get_opcodes()
        spans = [(step, j1, j2) for step, _i1, _i2, j1, j2 in steps]
    else:
        steps = SequenceMatcher(None, plain[0], plain[1], autojunk=False).get_opcodes()
        spans = [(step, i1, i2) for step, i1, i2, _j1, _j2 in steps]
    return [Run(" ".join(mine[i:j]), step != "equal") for step, i, j in spans if j > i]


# --------------------------------------------------------------------- figures
_MONTH = (r"(?:january|february|march|april|may|june|july|august|september|october|november|"
          r"december)")
_DATE = re.compile(
    rf"{_MONTH}\s+\d{{1,2}}(?:,?\s*(?:19|20)\d\d)?|{_MONTH},?\s+(?:19|20)\d\d|"
    r"\b(?:19|20)\d\d\b(?!\s*(?:employees|stores|patents))", re.IGNORECASE)
_POINTER = re.compile(
    r"\b(?:item|note|part|page|pages|section|rule|form|exhibit|no\.|topic|asu|level|tier)"
    r"\s*\(?\d[\w.\-]*", re.IGNORECASE)
_NUMBER = re.compile(r"(?<![\w.])\$?\d[\d,]*(?:\.\d+)?")


def _numbers(text: str) -> list[float]:
    """The figures in ``text``: not its dates, nor "Note 12"."""
    text = _POINTER.sub(" ", _DATE.sub(" ", text))
    return [float(n.strip("$").replace(",", "")) for n in _NUMBER.findall(text)]


def _figure_changes(new: _Report) -> tuple[FigureChange, ...]:
    """Sentences outside the accounts where only a figure moved, the furthest
    first."""
    out = []
    for s in new.sentences:
        if s.kind not in (FIGURES, MINOR) or s.group not in FIGURE_SECTIONS:
            continue
        pairs = zip(_numbers(s.text), _numbers(s.match.text), strict=False)
        moved = max((abs(a - b) / abs(b) if b else float(a != b) for a, b in pairs), default=0.0)
        if moved > 0:
            out.append(FigureChange(new.change(s), moved))
    return tuple(sorted(out, key=lambda f: -f.moved))


# -------------------------------------------------------------------- sections
def _section_rows(new: FilingText, old: FilingText,
                  passages: Sequence[Passage]) -> tuple[SectionRow, ...]:
    """Every section with its counts, those not found first, then as in the
    form."""
    counts: dict[str, Counter] = defaultdict(Counter)
    for p in passages:
        counts[group_of(p.section)][p.kind] += 1
    order = list(WANTED[new.form])
    order.insert(order.index("fs") + 1, NOTES)
    rows = []
    for name in (FRONT, *order, OTHER):
        section, n = new.section(name), counts[name]
        if section is None and not n:
            continue
        rows.append(SectionRow(
            name, NAMES[name], section.state if section else FOUND, n[ADDED], n[DROPPED],
            n[REWORDED], _says(section, old.section(name), sum(n.values()))))
    return tuple(sorted(rows, key=lambda r: r.state != NOT_FOUND))


def _says(new: Section | None, old: Section | None, changed: int) -> str:
    """What a section's counts don't tell."""
    if new is None:
        return ""
    if new.state == NOT_FOUND:
        return f"Couldn't find this section. Its text is compared under {NAMES[new.under]}."
    if new.state == ABSENT:
        return "Not in this report's contents."
    if new.state == IN_NOTES:
        return "Given in the notes."
    if new.state == POINTS:
        before = (f" The earlier report had {old.words:,} words here."
                  if old and old.state == FOUND else "")
        return (f'It only says: "{new.quote}"' if new.quote else "Its heading, and no text.") \
            + before
    if old and old.state == POINTS:
        return f"In full now: {new.words:,} words, against {old.words:,} in the earlier report."
    if old and old.state == NOT_FOUND:
        return ("Couldn't find this section in the earlier report. Its text there is compared "
                f"under {NAMES[old.under]}.")
    return "" if changed else "Compared: no change in wording."
