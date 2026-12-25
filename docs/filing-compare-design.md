# Filing compare: what a company's newest report changed — the design

**Status: draft for review, 2026-12-25.** Nothing is built.
Section 9 has the questions, section 10 what isn't verified. The numbers
come from a working prototype run on 225 real filings: the newest two
10-Ks and three 10-Qs of 45 companies. The examples use MSFT and AAPL.

## 1. In short

- **A new page, "Filing compare",** puts a company's newest 10-K or 10-Q
  beside the one before. It lists what was added, dropped and reworded.
- **The whole documents are compared.** Sections are only labels on the
  result, so a heading the program misses costs a label and never hides a
  change.
- **Changed figures and dates are set apart.** A sentence that differs only
  in its numbers is counted, not listed as reworded.
- **No model and no opinion.** The method is word counts, in the standard
  library. No new dependency.

One example: Microsoft's fiscal 2026 10-K dropped its paragraph on the
Inflection AI deal, a related-party matter because a Microsoft director
co-founded that company. It added OpenAI as a related party.

## 2. Which documents

| Newest | Compared with |
|---|---|
| 10-K | Last year's 10-K |
| 10-Q | Last quarter's 10-Q, the same quarter's a year ago, and the last 10-K before it |

- **A 10-Q needs all three.** Text that's new since last quarter is often
  last year's text for that season. Marking what any of the three already
  said cut the words flagged from 37% to 14% for MSFT, and from 31% to 19%
  for AAPL.
- **"Last quarter" for a first-quarter 10-Q** is the third quarter's: the
  10-K covers the fourth.
- **"No material changes".** When a 10-Q's risk factors only point to the
  10-K, the page says so in those words. It isn't "nothing changed".
- **Amendments** (10-K/A, 10-Q/A) are listed beside the original and never
  picked as the newest or the earlier report. Many hold one part only.
- **No earlier report.** A company reorganized under a new filer number
  starts with none. The page says "No earlier report under this filer".

## 3. Reading the filing

The parser (`html.parser`) turns the HTML into blocks: paragraphs, headings
and table rows. It skips the hidden inline-XBRL header.

- **Nothing visible is lost:** in all 225 filings the blocks hold as many
  letters as the page's visible text, to four decimals.
- **Notes to the accounts** come whole from the inline XBRL tags that wrap
  each note.
- **Other sections** come from the numbered item headings, then the
  contents table (its links or its page numbers), then known titles.
- **Table rows aren't compared,** except the exhibit list. Financials
  already shows the figures.

Each section ends in one of five states, and the page prints it:

| State | The page says |
|---|---|
| Found | Its changes, or "Compared: no change in wording" |
| Points elsewhere | "Refers to …", with the sentence |
| Absent | "Not in this report's contents" |
| Within the notes | "Given in the notes", with a link |
| **Not found** | **"Couldn't find this section. Its text is compared under …"** |

**How often it's right.** Separate model readers, not a person, checked
where each section starts and ends:

| | Right | |
|---|---|---|
| First version, 18 companies it hadn't seen | 244 of 288 | 85% |
| Final version, 13 more it hadn't seen | 196 of 208 | 94% |
| The same, without the financial statements | 179 of 182 | 98% |

- **Of the 12 errors,** nine are financial statements that end too late,
  usually inside the first note. One is an exhibit list with a wrong end.
- **Two were missed:** one 10-Q's management discussion, which the program
  reported as not found, and one 10-K's exhibit index, which it did not.

## 4. The comparison

The unit is a sentence. Changes are shown by paragraph.

**Step 1, match.** Each sentence gets a key: its words, lower case, with
figures, dates, months and quarters masked. Equal keys match wherever they
sit in the other filing. The pair is then *same*, *figures changed*, or
*moved*. Sentences only split or joined differently match too, when the
run of words is identical.

**Step 2, pair what's left.** For an old sentence `a` and a new one `b`:

    w(t)   = ln(N / df_t)       N sentences in both filings, df_t with word t
    S(a,b) = 2·Σ w(common) / (Σ w(a) + Σ w(b))

- **`S` is 1 for the same words and 0 for none in common.** Rare words
  count most, so two sentences don't pair on "the Company may".
- **Pairs at 0.55 or more are *reworded*,** taken best first, each sentence
  once. Two in the same section get 0.03 extra, which settles ties.
- **What's left is *added* or *dropped*.**
- **Small words** (a, the, that) can differ quietly. *Not, no, may, will,
  could, would, any* and *certain* can't: they change the meaning.

**Step 3, order.** Within a section, the paragraphs with the most words
added and dropped come first. This is weak, and section 5 says how weak.

**A dependency isn't worth it.** A comparison takes 0.1 to 2.7 seconds, so
speed buys nothing. An embedding model could pair heavy rewrites better,
but it's a large download whose scores can't be checked by hand.

## 5. What was measured

**Edits planted in real filings** (13 companies, 260 of each kind):

| Planted | Flagged |
|---|---|
| A sentence or a paragraph added | 520 of 520 |
| One word swapped, or a third of the words | 520 of 520 |
| One word that flips the meaning (may → will, "not" added) | 260 of 260 |
| A sentence dropped | 255 of 260. The other five still stand elsewhere in the filing |
| A sentence split in two, nothing changed | 39 of 260, wrongly |

**False alarms.** With only figures changed and paragraphs moved, 3 of
26,776 untouched sentences were flagged, none of 1,229 moved ones, and none
of 27,997 old ones was called dropped.

**How much is flagged,** as a share of the newest report's words:

| | MSFT | AAPL | The 13 fresh companies |
|---|---|---|---|
| 10-K against last year | 26% | 36% | 12–44% |
| 10-Q against the three | 14% | 19% | 7–24% |

So a 10-K still leaves a lot to read, and most of it is routine. Readers who
couldn't see the scores rated 320 flagged paragraphs from eight companies:
181 were routine, 98 minor, 34 notable and 7 important.

**The order helps, but not much.**
- **The top quarter by words changed** holds 20 of the 41 notable or
  important ones, where chance gives about 10, and 5 of the 7 important.
- **A subtler score,** counting how rare each changed word is in the other
  filing, did no better (also 20 and 5). So the simple one is used.
- **By section,** notable or important were 11 of 56 in business, 10 of 46
  in risk factors, 10 of 101 in the notes and 8 of 91 in management's
  discussion.

## 6. The page

Filing compare sits beside Filings in the sidebar. A "Compare" button on a
10-K or 10-Q in Filings opens it on that report.

- **The header:** ticker, form, the two dates, both links to SEC.gov, and
  "Fetch". Showing reads the store only.
- **The side column, first:** each section with its state and its counts of
  added, dropped and reworded. Not-found sections come first, in the
  warning colour. A click filters the list.
- **The main column:** the changed paragraphs, by section in the filing's
  order: business, risk factors, legal, management's discussion, notes, the
  rest. A switch shows them in document order instead.
- **One change:** the new paragraph with added words marked, the old one
  with dropped words struck through, and each one's section and date.
  "In context" shows the paragraphs either side.
- **Quiet classes:** figures changed, moved, recut and seen before are
  counts under the list. Each opens its own list.
- **At 1280 px** the old and new paragraphs stack; at 1920 they sit side by
  side. The side column keeps its usual width.
- **The SEC link opens the document.** It goes to the section where the
  filing's own contents table has a link, and to the top otherwise.

## 7. Storage and fetching

- **Schema v27** (debts plan v26): one table, `filing_texts`, with the
  accession number, the parser's version, when it was fetched, and the
  labelled blocks, compressed. The comparison is computed each time.
- **Size, compressed:** a 10-K averages 118 KB (the largest 321) and a 10-Q
  46 KB. A company's five filings are about 375 KB, so 20 companies are
  about 7.5 MB, beside a store of 37 MB. The daily copies multiply that.
- **Fetching** goes through `SecClient`: up to six documents for a company,
  only when you ask, and only those not stored. Reports don't change once
  filed, so none is fetched twice. A better parser needs a new fetch.

## 8. For scripts and agents

    python -m quant_hub.filing_compare MSFT [--form 10-Q] [--section risk] [--json]

It only reads the store. The JSON has both filings' accession numbers and
links, each section's state, and each change with its class, section, old
and new text. A section that wasn't found is in it as `not_found`. When a
report isn't stored, it says which and exits 1.

## 9. Questions

1. **Its own page, or part of Filings?** *Recommended:* its own, opened
   from Filings. *Or:* a tab there, with one page fewer but half the room.
2. **Keep the text?** *Recommended:* yes, for the companies you compare. It
   works offline and agents can read it. *Or:* keep nothing, and fetch up
   to six documents each time.
3. **What comes first?** *Recommended:* by section, then the most words
   changed. *Or:* one list for the whole report, which puts long routine
   notes at the top.
4. **Should the daily run mention a new report?** *Recommended:* not in the
   first build. *Or:* a line in its notes for held names, at one SEC request
   a name a day. Alerts stay prices and dates either way.
5. **Compare the tables too?** *Recommended:* no. *Or:* list new and dropped
   row names, which would show a new segment or debt line, with more noise.

## 10. Not verified

- **How often a flagged sentence is right.** A sample of 340 sentences is
  drawn, but its judging isn't finished.
- **What a reader finds and the program misses.** Readers listed 114 changes
  in five companies' sections unaided. They aren't matched to the program's
  list yet.
- **No person has checked any of this.** The readers were models.
- **How many 10-Qs say "no material changes"** wasn't counted.
- **The page is described, not drawn.** Nothing was rendered at 1280 px.
- **Foreign filers** (20-F, 6-K) weren't tried and are out of scope.

The prototype stays outside the repository.
