"""What one report changed against another (FC, D196): the math, planted edits
and a no-change control, on made-up filings."""

import math
import random
import re
from collections import Counter

import pytest

from filing_fixtures import (
    BUSINESS,
    EXHIBITS,
    LEGAL,
    MDA,
    NOTES,
    RISK,
    annual,
    quarterly,
)
from quant_hub.data.filing_compare import (
    ADDED,
    DROPPED,
    FIGURES,
    FRONT_WORDS,
    MINOR,
    MOVED,
    PAIR,
    RECUT,
    REPEATED,
    REWORDED,
    SEEN,
    compare,
    key,
    sentences,
)
from quant_hub.data.filing_sections import (
    ANNUAL,
    CONTENTS,
    FRONT,
    NOT_FOUND,
    QUARTERLY,
    RUNNING,
    TEXT,
    FilingText,
    Part,
    read_filing,
)

NEW_RISK = ("A new law would tax imported steel, and our two foreign suppliers might stop "
            "shipping to us.")


def ten_k(**texts):
    return read_filing(annual(**texts), ANNUAL)


def ten_q(**texts):
    return read_filing(quarterly(**texts), QUARTERLY)


def plain(*texts, section="risk", form=ANNUAL) -> FilingText:
    """A report of these paragraphs alone."""
    return FilingText(form, tuple(Part(t, section) for t in texts), ())


def kinds(comparison) -> list[tuple[str, str]]:
    return [(c.kind, c.text) for p in comparison.passages for c in p.changes]


# ------------------------------------------------------------ sentences and keys
def test_a_paragraph_splits_at_sentences_and_not_at_abbreviations():
    text = ("Made Up Tools, Inc. sells in the U.S. and abroad. Sales rose 1.5% in 2025! "
            "We may grow; or we may not. See No. 4 (as amended).")
    assert sentences(text) == [
        "Made Up Tools, Inc. sells in the U.S. and abroad.", "Sales rose 1.5% in 2025!",
        "We may grow;", "or we may not.", "See No. 4 (as amended)."]
    assert sentences("") == []


@pytest.mark.parametrize("one, other", [
    ("Sales rose 12% to $4.1 billion in 2026.", "Sales rose 9% to $310 million in 2025."),
    ("At March 31, 2026, we owed $4.", "At December 28, 2025, we owed $1,900."),
    ("In the second quarter of 2026 we sold it.", "In the third fiscal quarter of 2025 we sold it."),
    ("For the three and six months ended June 30", "For the nine months ended September 30"),
    ("Our Q2 margin fell.", "Our Q3 margin fell.")])
def test_figures_and_dates_are_masked(one, other):
    assert key(one) == key(other)


def test_what_a_key_keeps():
    assert key("We may sell it.") != key("We will sell it.")
    assert key("ASU 2023-07 applies to us.") != key("ASU 2023-09 applies to us.")
    # Without a standard named, the same digits are only figures.
    assert key("Case 2023-07 was closed.") == key("Case 2023-09 was closed.")


# ------------------------------------------------------------------- the match
def test_a_report_against_itself_has_nothing_to_say():
    for report in (ten_k(), ten_q()):
        same = compare(report, report)
        assert same.passages == () and same.figures == ()
        assert not any(same.quiet.values()) and same.share == 0.0
        assert all(r.changed == 0 for r in same.sections)


def test_only_a_figure_changed_is_counted_and_listed_outside_the_accounts():
    old = ten_k()
    new = ten_k(business=[t.replace("12%", "18%").replace("2025", "2026") for t in BUSINESS],
                mda=[t.replace("$812", "$901").replace("2025", "2026") for t in MDA])
    found = compare(new, old)
    assert found.passages == ()
    assert len(found.quiet[FIGURES]) == 2
    (moved,) = found.figures                           # MD&A's is in the accounts already
    assert "18%" in moved.change.text and "12%" in moved.change.was
    assert moved.moved == pytest.approx(0.5)


def test_a_date_alone_isnt_a_moved_figure():
    old = plain("Our lease of the northern plant runs out on June 30, 2027, under Note 12.")
    new = plain("Our lease of the northern plant runs out on June 30, 2031, under Note 14.")
    found = compare(new, old)
    assert len(found.quiet[FIGURES]) == 1 and found.figures == ()


def test_added_dropped_and_reworded():
    reworded = RISK[4].replace("might not cover the whole loss", "no longer covers floods")
    new = ten_k(risk=[*RISK[:4], reworded, *RISK[5:7], NEW_RISK])
    found = compare(new, ten_k())
    assert sorted(kinds(found)) == sorted([
        (ADDED, NEW_RISK), (DROPPED, RISK[7]),
        (REWORDED, "A flood could stop production for several weeks, and our insurance no longer "
                   "covers floods.")])
    by_kind = {p.kind: p for p in found.passages}
    assert by_kind[ADDED].old == () and by_kind[DROPPED].new == ()
    assert by_kind[ADDED].added == len([w for w in key(NEW_RISK).split() if w != "0"])
    marked = [r.text for r in by_kind[REWORDED].new if r.marked]
    assert " ".join(marked) == "no longer covers floods."
    assert " ".join(r.text for r in by_kind[REWORDED].old if r.marked) == (
        "might not cover the whole loss.")
    risk = next(r for r in found.sections if r.key == "risk")
    assert (risk.added, risk.dropped, risk.reworded) == (1, 1, 1)


def test_the_marked_paragraph_reads_back_whole():
    old = plain("We sell tools. We may close the old plant next year. It is small and slow.")
    new = plain("We sell tools. We will close the old plant this year. It is small and slow.")
    (passage,) = compare(new, old).passages
    assert " ".join(r.text for r in passage.new) == new.parts[0].text
    assert " ".join(r.text for r in passage.old) == old.parts[0].text
    assert [r.text for r in passage.new if r.marked] == ["will", "this"]


def test_moved_text_isnt_news():
    old = ten_k()
    new = ten_k(risk=[t for t in RISK if t != RISK[7]], business=[*BUSINESS, RISK[7]])
    found = compare(new, old)
    assert found.passages == ()
    assert [c.text for c in found.quiet[MOVED]] == [RISK[7]]


def test_a_sentence_said_again_isnt_news():
    found = compare(ten_k(mda=[*MDA, MDA[2]]), ten_k())
    assert found.passages == ()
    assert [c.text for c in found.quiet[REPEATED]] == [MDA[2]]


def test_text_cut_or_joined_differently_isnt_news():
    old = plain("We buy steel on the open market, and our two mills sell it dear. We sell tools.")
    new = plain("We buy steel on the open market. Our two mills sell it dear. We sell tools.")
    for a, b in ((new, old), (old, new)):
        found = compare(a, b)
        assert found.passages == () and found.quiet[RECUT]


def test_a_cut_that_drops_words_is_news():
    old = plain("We buy steel on the open market, and strikes at the mill have made it dear.")
    new = plain("We buy steel on the open market.")
    assert compare(new, old).passages


def test_small_words_alone_are_minor_and_not_isnt_small():
    old = plain("The board of the company reviews the plan in the spring of each year.")
    new = plain("The board of our company reviews that plan in the spring of each year.")
    found = compare(new, old)
    assert found.passages == () and len(found.quiet[MINOR]) == 1
    denied = plain("The board of the company does not review the plan in the spring.")
    said = plain("The board of the company does review the plan in the spring.")
    assert kinds(compare(denied, said)) == [(REWORDED, denied.parts[0].text)]


def test_an_exhibits_number_isnt_a_change_and_a_new_contract_is():
    renumbered = [("10.1", "Employment agreement with our new head of sales, filed herewith."),
                  ("10.2", EXHIBITS[0][1]), ("10.3", EXHIBITS[1][1]), *EXHIBITS[2:]]
    found = compare(ten_k(exhibits=renumbered), ten_k())
    assert kinds(found) == [(ADDED, " ".join(renumbered[0]))]


def test_a_different_standard_is_a_change():
    text = "In November we adopted ASU 2023-07, which asks for more about our segments."
    old, new = plain(text), plain(text.replace("2023-07", "2023-09"))
    assert kinds(compare(new, old)) == [(REWORDED, new.parts[0].text)]


def test_headings_and_rows_arent_compared():
    new = ten_k(business=["<b>Our Regions and Products</b>", *BUSINESS],
                mda=["<b>Results of Operations</b>", *MDA])
    assert compare(new, ten_k()).passages == ()


# ----------------------------------------------------------------- S by hand
def test_s_is_dice_with_each_word_weighed_by_its_rarity():
    old = plain("Alpha beta gamma delta.", "Beta omega sigma kappa.")
    new = plain("Alpha beta gamma theta.", "Beta omega sigma kappa.")
    (change,) = compare(new, old).passages[0].changes
    # Four sentences. Beta is in all of them, alpha and gamma in two, the odd ones in one.
    w = {n: math.log(5 / n) for n in (1, 2, 4)}
    common = w[2] + w[4] + w[2]
    assert change.score == pytest.approx(2 * common / (2 * (common + w[1])), abs=0.005)
    assert change.score >= PAIR


def test_sentences_with_little_in_common_dont_pair():
    old = plain("The company may sell its northern warehouse to a rival.")
    new = plain("The company may issue new shares to pay for research.")
    assert sorted(k for k, _t in kinds(compare(new, old))) == [ADDED, DROPPED]


# -------------------------------------------------------------- a 10-Q's others
def test_what_an_earlier_report_said_is_seen():
    season = "Spring orders came late this year because the northern stores opened in April."
    new, last, year_ago = ten_q(mda=[*MDA, season]), ten_q(), ten_q(mda=[*MDA, season])
    assert kinds(compare(new, last)) == [(ADDED, season)]
    found = compare(new, last, [("last year's 10-Q", year_ago)])
    assert found.passages == ()
    (seen,) = found.quiet[SEEN]
    assert (seen.text, seen.seen_in) == (season, "last year's 10-Q")


def test_a_pointer_that_became_a_section_is_news():
    found = compare(ten_q(risk=RISK), ten_q())
    risk = next(r for r in found.sections if r.key == "risk")
    assert risk.added >= 5
    assert risk.says.startswith("In full now: ")
    quoted = next(r for r in compare(ten_q(), ten_q()).sections if r.key == "risk")
    assert quoted.says.startswith('It only says: "There have been no material changes')


def test_a_section_that_wasnt_found_comes_first_and_says_where_its_text_is():
    html = annual().replace("<b>Item 3. Legal Proceedings</b>", "<b>Lawsuits</b>")
    lost = read_filing(html.replace('<a href="#legal">Item 3.</a>', "Item 3."), ANNUAL)
    found = compare(lost, ten_k())
    first = found.sections[0]
    assert (first.key, first.state) == ("legal", NOT_FOUND)
    assert first.says == ("Couldn't find this section. Its text is compared under "
                          "Cybersecurity.")
    # Its text is still compared: it moved, as far as the labels go.
    assert found.passages == ()
    changed = compare(read_filing(html.replace("None of them", "One of them"), ANNUAL), ten_k())
    assert len(changed.passages) == 1


def test_two_forms_arent_compared():
    with pytest.raises(ValueError, match="a 10-K is compared with a 10-K, not a 10-Q"):
        compare(ten_k(), ten_q())


# -------------------------------------------------------------------- the order
def test_most_changed_first_and_as_filed():
    long = "A flood last spring closed the plant for nine days and cost us the season's best week."
    new = ten_k(business=["We opened a shop.", *BUSINESS], mda=[*MDA, long])
    found = compare(new, ten_k())
    assert [p.section for p in found.passages] == ["mda", "business"]
    assert [p.section for p in found.as_filed()] == ["business", "mda"]
    assert found.passages[0].starts == long
    assert found.words > 400 and 0 < found.share < 0.1


def test_a_dropped_paragraph_sits_where_it_was():
    found = compare(ten_k(risk=[*RISK[:7], *RISK[8:]], mda=[*MDA, NEW_RISK]), ten_k())
    assert [p.kind for p in found.as_filed()] == [DROPPED, ADDED]
    dropped = found.as_filed()[0]
    assert dropped.in_old and dropped.name == "Risk factors"
    assert found.old.parts[dropped.at].text == RISK[7]


def test_the_same_new_paragraph_in_two_sections_is_one_entry():
    found = compare(ten_k(business=[*BUSINESS, NEW_RISK], risk=[*RISK, NEW_RISK]), ten_k())
    (passage,) = found.passages
    assert passage.name == "Business" and passage.also == ("Risk factors",)


# ------------------------------------------------------ planted edits, a control
WORDS = ("anvil barrel candle dragon engine feather garden hammer island jacket kettle ladder "
         "mirror needle orchard pillow quarry ribbon saddle timber umbrella valley window yard "
         "zebra bridge copper dinner eagle forest glove harbor ink jungle kite lemon marble "
         "nickel ocean pepper").split()


def _made_up(rng: random.Random) -> list[str]:
    """Thirty paragraphs of three sentences, each of its own words and figures."""
    def sentence():
        words = rng.sample(WORDS, 9)
        words[4:4] = [str(rng.randint(10, 99)), "percent"]
        return " ".join(words).capitalize() + "."
    return [" ".join(sentence() for _ in range(3)) for _ in range(30)]


def _new_figures(rng: random.Random, text: str) -> str:
    return re.sub(r"\d+", lambda _m: str(rng.randint(10, 99)), text)


@pytest.mark.parametrize("seed", range(5))
def test_planted_edits_are_found_and_nothing_else(seed):
    rng = random.Random(seed)
    old = _made_up(rng)
    new, wanted = list(old), Counter()
    swapped, added, dropped, moved = rng.sample(range(30), 4)
    new[swapped] = new[swapped].replace(sentences(old[swapped])[1].split()[2], "volcano", 1)
    new[added] += " Nobody told the auditors about the missing warehouse receipts."
    new[dropped] = " ".join(sentences(old[dropped])[1:])
    wanted.update([REWORDED, ADDED, DROPPED])
    new.insert(rng.randrange(29), new.pop(moved))
    found = compare(plain(*(_new_figures(rng, t) for t in new)), plain(*old))
    assert Counter(k for k, _t in kinds(found)) == wanted
    assert len(found.passages) == 3


@pytest.mark.parametrize("seed", range(5))
def test_new_figures_and_a_new_order_alone_change_nothing(seed):
    rng = random.Random(100 + seed)
    old = _made_up(rng)
    new = [_new_figures(rng, t) for t in old]
    rng.shuffle(new)
    found = compare(plain(*new), plain(*old))
    assert found.passages == () and found.share == 0.0


def test_every_sentence_is_accounted_for():
    """What's listed, what's counted and what's the same add up to the report."""
    new = ten_k(risk=[*RISK[:6], NEW_RISK, *LEGAL], notes={**NOTES, "LeaseTextBlock": (
        "Note 9. Leases", ["We rent four shops, and the rents rise with prices each spring."])})
    found = compare(new, ten_k())
    said = sum(len(s.split()) for p in new.parts if p.kind == TEXT
               and p.section not in (CONTENTS, RUNNING)
               and (p.section != FRONT or len(p.text.split()) >= FRONT_WORDS)
               for s in sentences(p.text) if len(key(s).replace("0", "").split()) >= 3)
    assert found.words == said
    assert {c.name for p in found.passages for c in p.changes} == {
        "Risk factors", "Note: Leases"}
