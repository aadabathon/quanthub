"""A filing's HTML as blocks of text: paragraphs, headings and table rows
(FC, D196).

The first of Filing compare's three steps. ``read_blocks`` turns a 10-K's or
10-Q's HTML into a list of ``Block``, in the order the page shows them.
``filing_sections.py`` then labels each with its section, and
``filing_compare.py`` compares two reports. Standard library only
(``html.parser``).

**What a block is.** One paragraph, list item, heading or table row, with
its runs of white space made one space, its curly quotes straight and its
dashes plain. So two reports that differ only in typography read the same.

**Tables.** Filings use tables for two things, and a row is told by what's
in it:

- **a layout table** puts a bullet in one cell and its text in the next. When
  cells of prose (``PROSE_WORDS`` words or more, mostly letters) hold over
  half of a row's characters, each cell is a paragraph. The bullet goes, and
  a short lead such as "(a)" joins the text after it. With two or more
  figures in the row the cell is likelier a row's long name, so it's marked
  ``beside_figures`` for ``filing_sections.py`` to weigh;
- **a table of figures** is anything else: its row is one block, marked
  ``table``, which the comparison leaves out (except the exhibit list's).

**What's skipped:** the hidden inline-XBRL header, scripts, styles, and
anything styled ``display:none``. Everything else is kept. The design
measured 225 real filings: the blocks hold as many letters as the page's
visible text, to four decimals.

**What each block remembers,** for the labels:

- its **anchors** (``id`` and ``name``) and the **links** into the file that
  its text carries, for the contents table;
- whether it's all **bold** or *italic* (at least ``STYLED`` of its
  characters), for headings;
- its **page**, counted from the page breaks in the styles;
- the **note** to the accounts it sits in. Inline XBRL wraps each note whole
  in a tag whose name ends in ``TextBlock``. A note cut by a page break goes
  on in an ``ix:continuation``, found through ``continuedAt``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from html.parser import HTMLParser

#: Changes whenever a filing would read, or be labelled, differently: the
#: stored text says which version read it, so an older one can be told apart.
READER_VERSION = 1

PROSE_WORDS = 10                # a cell with this many words is a sentence, not a label
PROSE_LETTERS = 0.6             # and this share of its characters are letters
LEAD_WORDS = 4                  # "(a)" or "Item 1." before a paragraph: fewer words than this
STYLED = 0.9                    # a block is bold when this share of its characters is
NESTED = 7                      # an end tag closes one of the last few opened: filings leave
                                # tags open, and close ones they never opened

_VOID = frozenset("br hr img input meta link col area base embed source track wbr".split())
_PARAGRAPH = frozenset("p div li h1 h2 h3 h4 h5 h6 ul ol blockquote center section article pre "
                       "dt dd".split())
_HIDDEN = frozenset(("ix:header", "script", "style", "title", "head"))
_PAGE_BREAK = re.compile(r"page-break-(after|before):always|break-(after|before):page")
_BOLD = re.compile(r"font-weight:(bold|[6-9]00)")
_NOT_BOLD = re.compile(r"font-weight:(normal|[1-5]00)")
_SPACE = re.compile("[\\s\u00a0\u2000-\u200b\u202f\u3000\ufeff]+")
_FIGURE = re.compile(r"[\s$€£¥(]*\d[\d,.]*[\s)%*]*|[-—–$€£¥%()\s]+")
_BULLET = re.compile("[•●○▪■◦·\\-–—*☐☒o§\uf0b7]")
_PLAIN = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"',
                        "\u2010": "-", "\u2011": "-", "\u2012": "-", "\u2013": "-",
                        "\u2014": "-", "\u2212": "-", "\u00ad": None})


@dataclass(frozen=True)
class Block:
    """One paragraph, heading or table row, as the module docstring says."""

    text: str
    table: bool = False
    bold: bool = False
    italic: bool = False
    anchors: tuple[str, ...] = ()
    links: tuple[str, ...] = ()        # the anchors its links point to
    note: str = ""                     # its note's XBRL name, "us-gaap:DebtDisclosureTextBlock"
    note_id: str = ""                  # and that tag's own id
    page: int = 1
    beside_figures: bool = False       # a cell of prose in a row with two or more figures


def is_sentence_end(text: str) -> bool:
    """Whether ``text`` ends as a sentence does, closing quotes, brackets and
    footnote marks aside."""
    return text.rstrip("\"')]*†‡+# ”’").endswith((".", "!", "?", ";"))


def read_blocks(html: str) -> list[Block]:
    """The blocks of a filing's HTML, in order (module docstring). Raises
    ``ValueError`` when there's no text in it."""
    reader = _Reader()
    reader.feed(html)
    reader.close()
    blocks = reader.finish()
    if not blocks:
        raise ValueError("the filing has no text to read")
    return blocks


class _Reader(HTMLParser):
    """Collects text until a tag ends the paragraph, then makes a block of
    it. ``_rows`` holds the open table rows, innermost last, each a list of
    cells and each cell a list of blocks: a table inside a cell gives its
    rows to that cell."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._blocks: list[Block] = []
        self._skipping = 0                              # depth inside something hidden
        self._styles: list[tuple[str, bool, bool]] = [] # open tags: (tag, bold, italic)
        self._rows: list[list[list[Block]]] = []
        self._page = 1
        self._tags: list[tuple[str, str | None]] = []   # open XBRL tags: (tag, a note's id)
        self._note_names: dict[str, str] = {}           # a note's id -> its XBRL name
        self._continues: dict[str, str] = {}            # a continuation's id -> what it continues
        self._anchors: list[str] = []
        self._links: list[str] = []
        self._start_text()

    def _start_text(self) -> None:
        self._text: list[str] = []
        self._size = self._bold = self._italic = 0      # characters: all, bold, italic
        self._note: str | None = None

    # ------------------------------------------------------------- blocks
    def finish(self) -> list[Block]:
        self._end_paragraph()
        return [replace(b, text=b.text.translate(_PLAIN), note_id=origin,
                        note=self._note_names.get(origin, ""))
                for b in self._blocks for origin in (self._first_part(b.note_id),)]

    def _first_part(self, note_id: str) -> str:
        """The note a continuation belongs to, following it back."""
        seen = set()
        while note_id in self._continues and note_id not in seen:
            seen.add(note_id)
            note_id = self._continues[note_id]
        return note_id

    def _end_paragraph(self) -> None:
        text = _SPACE.sub(" ", "".join(self._text)).strip()
        if text:
            block = Block(text, False, self._bold >= STYLED * self._size,
                          self._italic >= STYLED * self._size, tuple(self._anchors),
                          tuple(self._links), "", self._note or "", self._page)
            self._anchors, self._links = [], []         # an empty block leaves them for the next
            self._add([block])
        self._start_text()

    def _add(self, blocks: list[Block]) -> None:
        """Into the open cell, or the filing."""
        if not self._rows:
            self._blocks.extend(blocks)
            return
        cells = self._rows[-1]
        if not cells:
            cells.append([])
        cells[-1].extend(blocks)

    def _end_row(self) -> None:
        pieces = [block for cell in self._rows.pop() for block in cell]
        if pieces:
            self._add(_paragraphs(pieces) if _is_layout(pieces) else [_figures(pieces)])

    # ------------------------------------------------------------- events
    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self._skipping:
            self._skipping += tag not in _VOID
            return
        given = dict(attrs)
        style = (given.get("style") or "").replace(" ", "").lower()
        if tag in _HIDDEN or "display:none" in style:
            self._skipping = int(tag not in _VOID)
            return
        self._break_page(style)
        if tag in _PARAGRAPH:
            self._end_paragraph()
        elif tag == "tr":
            self._end_paragraph()
            self._rows.append([])
        elif tag in ("td", "th"):
            self._end_paragraph()
            if self._rows:
                self._rows[-1].append([])
        elif tag == "br":
            self._text.append(" ")
        self._anchor(given.get("id") or (given.get("name") if tag == "a" else None))
        if tag == "a" and (given.get("href") or "").startswith("#"):
            self._links.append(given["href"][1:])
        if tag in ("ix:nonnumeric", "ix:continuation"):
            self._open_note(tag, given)
        if tag not in _VOID:
            self._open_style(tag, style)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self._skipping:
            return
        given = dict(attrs)
        if tag == "br":
            self._text.append(" ")
        if tag in ("a", "div", "span", "p"):
            self._anchor(given.get("id") or given.get("name"))
        self._break_page((given.get("style") or "").replace(" ", "").lower())

    def handle_endtag(self, tag: str) -> None:
        if self._skipping:
            self._skipping -= tag not in _VOID
            return
        if tag in _VOID:
            return
        if tag in _PARAGRAPH or tag in ("td", "th", "tr"):
            self._end_paragraph()
        if tag == "tr" and self._rows:
            self._end_row()
        if tag in ("ix:nonnumeric", "ix:continuation"):
            at = _innermost(self._tags, tag, len(self._tags))
            if at is not None:
                del self._tags[at]            # XBRL tags may overlap: only this one ends
        at = _innermost(self._styles, tag, NESTED)
        if at is not None:
            del self._styles[at:]

    def handle_data(self, data: str) -> None:
        if self._skipping:
            return
        self._text.append(data)
        size = len(data.strip())
        if not size:
            return
        if self._note is None:                # the outermost note at its first letter
            self._note = next((note for _tag, note in self._tags if note), "")
        self._size += size
        if self._styles:
            _tag, bold, italic = self._styles[-1]
            self._bold += size * bold
            self._italic += size * italic

    # -------------------------------------------------------------- parts
    def _anchor(self, name: str | None) -> None:
        if name:
            self._anchors.append(name)

    def _break_page(self, style: str) -> None:
        if _PAGE_BREAK.search(style):
            self._end_paragraph()
            self._page += 1

    def _open_note(self, tag: str, given: dict[str, str | None]) -> None:
        """A note to the accounts, or a part of one. Any other tagged text
        (a figure in words) is kept on the stack as no note."""
        name = given.get("name") or ""
        if tag == "ix:nonnumeric" and not name.lower().endswith("textblock"):
            self._tags.append((tag, None))
            return
        note = given.get("id") or name or "?"
        self._tags.append((tag, note))
        if name:
            self._note_names[note] = name
        if given.get("continuedat"):
            self._continues[given["continuedat"]] = note

    def _open_style(self, tag: str, style: str) -> None:
        bold = italic = False
        if self._styles:
            _tag, bold, italic = self._styles[-1]
        if _NOT_BOLD.search(style):
            bold = False
        elif tag in ("b", "strong") or _BOLD.search(style):
            bold = True
        if tag in ("i", "em", "u") or "font-style:italic" in style \
                or "text-decoration:underline" in style:
            italic = True
        self._styles.append((tag, bold, italic))


def _innermost(stack: list[tuple], tag: str, depth: int) -> int | None:
    """Where the innermost open ``tag`` is, among the last ``depth``."""
    for i in range(len(stack) - 1, max(-1, len(stack) - 1 - depth), -1):
        if stack[i][0] == tag:
            return i
    return None


# -------------------------------------------------------------- table rows
def _is_prose(block: Block) -> bool:
    letters = sum(c.isalpha() for c in block.text)
    return (len(block.text.split()) >= PROSE_WORDS
            and letters > PROSE_LETTERS * len(block.text))


def _is_layout(pieces: list[Block]) -> bool:
    prose = sum(len(b.text) for b in pieces if _is_prose(b))
    return prose > 0.5 * sum(len(b.text) for b in pieces)


def _paragraphs(pieces: list[Block]) -> list[Block]:
    """A layout row's paragraphs: bullets dropped, a short lead joined to the
    text after it, and the anchors and links of both kept with that text."""
    out: list[Block] = []
    lead: list[Block] = []
    figures = sum(bool(_FIGURE.fullmatch(b.text)) for b in pieces) >= 2
    for piece in pieces:
        if _BULLET.fullmatch(piece.text):
            if piece.anchors or piece.links:
                lead.append(replace(piece, text=""))
        elif len(piece.text.split()) < LEAD_WORDS and not out:
            lead.append(piece)
        else:
            text = _joined([*lead, piece], like=piece) if lead else piece
            out.append(replace(text, beside_figures=True) if figures else text)
            lead = []
    return out


def _figures(pieces: list[Block]) -> Block:
    """A row of figures, as one block."""
    shown = [b for b in pieces if not _BULLET.fullmatch(b.text)] or pieces
    row = _joined(pieces, like=shown[0])
    return replace(row, text=" ".join(b.text for b in shown), table=True,
                   bold=all(b.bold for b in shown), italic=all(b.italic for b in shown))


def _joined(pieces: list[Block], like: Block) -> Block:
    """``pieces`` as one block, with the style, page and note of ``like``."""
    return replace(like, text=" ".join(b.text for b in pieces if b.text),
                   anchors=tuple(a for b in pieces for a in b.anchors),
                   links=tuple(a for b in pieces for a in b.links))
