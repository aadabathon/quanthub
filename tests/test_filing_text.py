"""Reading a 10-K's or 10-Q's HTML and labelling its sections (FC, D196), on
made-up filings."""

import pytest

from filing_fixtures import LEGAL, MDA, NOTES, RISK, annual, paragraphs, quarterly, row
from quant_hub.data.filing_sections import (
    ABSENT,
    ANNUAL,
    CONTENTS,
    FOUND,
    HEADING,
    NOT_FOUND,
    POINTS,
    QUARTERLY,
    ROW,
    RUNNING,
    TEXT,
    WANTED,
    FilingText,
    read_filing,
)
from quant_hub.data.filing_text import is_sentence_end, read_blocks

SENTENCE = "The company makes garden tools and sells them through hardware stores in three regions."


def texts(html):
    return [b.text for b in read_blocks(html)]


# ------------------------------------------------------------------ the blocks
def test_typography_and_white_space_dont_make_a_difference():
    fancy = "<p>The company\u2019s\u00a0 \u201cbest\u201d\n year \u2014 so far</p>"
    assert texts(fancy) == ["The company's \"best\" year - so far"]


def test_hidden_text_scripts_and_the_xbrl_header_are_skipped():
    html = ("<title>no</title><style>p{}</style><ix:header><p>no</p></ix:header>"
            '<div style="display: none"><p>no</p><div>no</div></div><p>yes</p><script>no</script>')
    assert texts(html) == ["yes"]


def test_a_table_of_figures_is_a_row_and_a_layout_table_is_paragraphs():
    figures = f"<table>{row('Net sales', '$', '812', '745')}</table>"
    (block,) = read_blocks(figures)
    assert block.table and block.text == "Net sales $ 812 745"
    layout = f"<table>{row('•', SENTENCE)}{row('(a)', SENTENCE)}</table>"
    first, second = read_blocks(layout)
    assert (first.text, first.table) == (SENTENCE, False)
    assert second.text == f"(a) {SENTENCE}"


def test_prose_beside_two_figures_is_marked_and_beside_one_isnt():
    blocks = read_blocks(f"<table>{row(SENTENCE, '10', '12')}{row(SENTENCE, '7')}</table>")
    assert [b.beside_figures for b in blocks if b.text == SENTENCE] == [True, False]


def test_a_block_knows_its_style_page_links_and_note():
    html = ('<p id="a"><b>Head</b> x</p><p style="font-weight:700">Styled</p>'
            '<div style="page-break-after:always"></div><p><a href="#a">Go</a></p>'
            '<ix:nonNumeric name="us-gaap:DebtDisclosureTextBlock" id="n1" continuedAt="c1">'
            "<p>We owe money.</p></ix:nonNumeric><p>Foot</p>"
            '<ix:continuation id="c1"><p>And more.</p></ix:continuation>')
    head, styled, go, debt, foot, more = read_blocks(html)
    assert head.anchors == ("a",) and not head.bold and head.page == 1
    assert styled.bold
    assert go.links == ("a",) and go.page == 2
    assert debt.note == more.note == "us-gaap:DebtDisclosureTextBlock"
    assert debt.note_id == more.note_id == "n1" and foot.note == ""


def test_a_filing_with_no_text_is_refused():
    with pytest.raises(ValueError, match="no text"):
        read_blocks("<html><body><p> </p></body></html>")


@pytest.mark.parametrize("text, ends", [
    ("We sell tools.", True), ('We sell "tools."', True), ("We sell tools.(1)", False),
    ("Selling tools", False), ("and we sell tools;", True), ("Net sales*", False)])
def test_what_ends_as_a_sentence(text, ends):
    assert is_sentence_end(text) is ends


# ---------------------------------------------------------------- the sections
def section_of(filing: FilingText, text: str) -> str:
    return next(p.section for p in filing.parts if p.text.startswith(text[:40]))


def test_every_section_of_a_10k_is_found():
    filing = read_filing(annual(), ANNUAL)
    assert [s.key for s in filing.sections] == list(WANTED[ANNUAL])
    assert {s.key: s.state for s in filing.sections if s.state != FOUND} == {}
    assert section_of(filing, RISK[1]) == "risk"
    assert section_of(filing, MDA[0]) == "mda"
    assert section_of(filing, LEGAL[0]) == "legal"
    assert all(s.anchor == s.key for s in filing.sections)
    assert filing.section("risk").words > 100


def test_the_notes_come_from_their_tags():
    filing = read_filing(annual(), ANNUAL)
    title, (text, *_rest) = NOTES["DebtDisclosureTextBlock"]
    label = section_of(filing, text)
    assert label.startswith("note:") and filing.name_of(label) == "Note: Debt"
    assert section_of(filing, title) == label
    assert filing.name_of("risk") == "Risk factors"


def test_contents_and_running_feet_are_set_apart():
    filing = read_filing(annual(), ANNUAL)
    kinds = [p.section for p in filing.parts]
    assert kinds.count(RUNNING) >= 9
    assert kinds.count(CONTENTS) >= 9
    assert not any("Form 10-K" in p.text for p in filing.parts
                   if p.section not in (RUNNING, CONTENTS, "exhibits", "front"))


def test_a_10qs_short_sections_are_quoted():
    filing = read_filing(quarterly(), QUARTERLY)
    risk = filing.section("risk")
    assert risk.state == POINTS
    assert risk.quote.startswith("There have been no material changes to the risk factors")
    assert filing.section("mda").state == FOUND


def test_a_section_the_contents_dont_list_is_absent():
    filing = read_filing(annual(leave_out=("cyber",)), ANNUAL)
    assert filing.section("cyber").state == ABSENT


def test_a_section_with_no_heading_is_not_found_and_its_text_kept():
    html = annual().replace("<b>Item 3. Legal Proceedings</b>", "<b>Lawsuits</b>")
    html = html.replace('<a href="#legal">Item 3.</a>', "Item 3.")
    filing = read_filing(html, ANNUAL)
    legal = filing.section("legal")
    assert (legal.state, legal.under) == (NOT_FOUND, "cyber")
    assert section_of(filing, LEGAL[0]) == "cyber"


def test_what_isnt_compared_is_marked():
    filing = read_filing(annual(business=[
        "<b>Our Regions</b>", "<b>We may lose customers</b>", "<b>• Hiring and training plans</b>",
        SENTENCE]), ANNUAL)
    kind = {p.text: p.kind for p in filing.parts}
    assert kind["Our Regions"] == HEADING
    assert kind["We may lose customers"] == TEXT            # a verb: it says something
    assert kind["• Hiring and training plans"] == TEXT
    assert kind["Net sales $ 812 $ 745"] == ROW
    assert kind[SENTENCE] == TEXT


def test_a_long_row_name_beside_figures_isnt_a_paragraph():
    name = "Income tax on foreign profits, net of the credit for tax paid to other states"
    filing = read_filing(annual().replace(
        "<p>Annual report", f"<table>{row(name, '4', '5')}{row(SENTENCE, '4', '5')}</table>"
        "<p>Annual report"), ANNUAL)
    kind = {p.text: p.kind for p in filing.parts}
    assert (kind[name], kind[SENTENCE]) == (ROW, TEXT)


def test_a_report_survives_the_store():
    filing = read_filing(annual(), ANNUAL)
    assert FilingText.from_json(filing.to_json()) == filing


def test_other_forms_and_empty_reports_are_refused():
    with pytest.raises(ValueError, match="10-K and 10-Q"):
        read_filing(annual(), "20-F")
    with pytest.raises(ValueError, match="no text"):
        read_filing("<p></p>", ANNUAL)
    with pytest.raises(ValueError, match="needs some text"):
        FilingText(ANNUAL, (), ())
    assert read_filing(paragraphs([SENTENCE]), ANNUAL).section("risk").state == NOT_FOUND
