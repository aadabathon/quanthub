# Filing compare: what a company's newest report changed — the design

**Status: approved 2026-12-25 (section 9). The reader, the store and the
command are built (D196); the page is next.**
[D196](../DECISIONS.md#d196--filing-compare-what-a-companys-newest-report-changed-fc-2026-12-25)
has what changed on the way and the finished code's own numbers. Those below
come from a working prototype run on 225 real filings: the newest two
10-Ks and three 10-Qs of 45 companies. The examples use MSFT and AAPL.

## 1. In short

- **A new page, "Filing compare",** puts a company's newest 10-K or 10-Q
  beside the one before. It lists what was added, dropped and reworded.
- **The whole documents are compared.** Sections are only labels on the
  result, so a heading the program misses costs a label and never hides a
  change.
- **Changed figures and dates are set apart.** A sentence that differs only
  in its numbers isn't called reworded. Those outside the accounts, such as
  a headcount, get a short list of their own.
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
- **"No material changes".** Of the 45 newest 10-Qs, only six carry more
  than 250 words of risk factors. The rest point elsewhere or have none, and
  26 say nothing material changed. The page quotes that as the company's
  claim.
- **When a pointer becomes a full section, that's news.** Three companies
  did it, Apple among them: 2,765 words, against 170 a year before. It's
  marked on the section.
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
where each section starts and ends. On 13 companies the program hadn't seen,
**196 of 208 were right (94%),** and 179 of 182 (98%) leaving out the
financial statements. The first version got 244 of 288 (85%) on 18 others.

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

**Step 3, order.** The paragraphs with the most words added and dropped
come first. It's a rough guide, and section 5 says how rough.

**Changed figures.** Sentences outside management's discussion and the notes
that differ only in a figure, dates aside, are listed by how far it moved.
A 10-K has 10 of them at the median (3 to 25 over 45 companies).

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

With only figures changed and paragraphs moved, 3 of 28,005 sentences were
flagged, and none of 27,997 old ones was called dropped.

**Flagged sentences, judged one by one.** Two readers looked up 220 of them
in both filings:

| Called | Real | Trivial wording | Wrong old sentence | Wrong |
|---|---|---|---|---|
| Added (80) | 66 | 13 | 0 | 1 |
| Dropped (60) | 37 | 18 | 0 | 5 |
| Reworded (80) | 21 | 56 | 3 | 0 |

- **So 211 of 220 were described correctly, and 124 told a reader something.**
- **Of the six wrong ones,** two were exhibits that only got a new number.
  The rest were a heading, a table row and two fragments of a sentence.
- **Of 120 sentences it kept quiet about, 116 were rightly quiet.** Three hid
  a real change. In the fourth, only the number of an accounting standard
  changed, but that made it a different standard.

**What a reader finds unaided.** Two readers took one section each from six
companies' annual reports and listed 114 changes. The program had flagged
105 and had the other nine as quiet. Six of those were changed figures or
dates, such as a headcount from 288 to 235, which is why figures get their
own list: it would show five of the six. The other three were a risk factor
moved down the order, a repeated sentence removed, and one that wasn't new.

**How much is flagged,** as a share of the newest report's words:

| | MSFT | AAPL | The 13 fresh companies |
|---|---|---|---|
| 10-K against last year | 26% | 36% | 12–44% |
| 10-Q against the three | 14% | 19% | 7–24% |

So a 10-K still leaves a lot to read (281 paragraphs for MSFT), and most of
it is routine. Readers who couldn't see the scores rated 320 flagged
paragraphs from eight companies: 181 were routine, 98 minor, 34 notable and
7 important.

**The order helps, but not much.** The top quarter by words changed holds 20
of the 41 notable or important ones, where chance gives about 10. The top
half holds 35. Weighing rare words, putting new text before rewording, or
putting risk factors first did no better, so the simplest is used.

## 6. The page

Filing compare (`FC`) sits beside Filings in the sidebar. A "Compare" button
on a 10-K or 10-Q in Filings opens it on that report. Showing reads the store
only; "Fetch from SEC" gets what's missing. A mock with the app's own
components fits at 1280 and 1920 px.

- **The list, first:** one line for each changed paragraph, with the kind,
  the section, the words added and dropped, and how it starts. A switch
  orders it by most changed or as filed.
- **Below it, the change itself:** the new paragraph with added words marked,
  and the old one with dropped words struck through. They stack at 1280 px
  and sit side by side at 1920.
- **"In context"** shows the paragraphs around it. "Open on SEC.gov" opens
  the filing, at the section when its contents table has a link to it.
- **The side column:** every section with its counts, or its state when it
  has none. Sections that weren't found come first, in the warning colour. A
  click filters the list.
- **Under it, what isn't listed:** figures changed, moved, cut differently,
  and seen in an earlier report. Each count opens its sentences.

## 7. Storage and fetching

- **Schema v27** (debts plan v26): one table, `filing_texts`, with the
  accession number, the parser's version, when it was fetched, and the
  labelled blocks, compressed. The comparison is computed each time.
- **Size, compressed:** a 10-K averages 118 KB (the largest 321) and a 10-Q
  46 KB. A company's five filings are about 375 KB, so 20 companies are
  about 7.5 MB, beside a store of 37 MB. The daily copies multiply that.
  *(As built, about a third more: D196.)*
- **Fetching** goes through `SecClient`: up to five documents for a company,
  only when you ask, and only those not stored. Reports don't change once
  filed, so none is fetched twice. A better parser needs a new fetch.

## 8. For scripts and agents

    python -m quant_hub.filing_compare MSFT [--form 10-Q] [--section risk] [--json]

It only reads the store. The JSON has both filings' accession numbers and
links, each section's state, and each change with its class, section, old
and new text. A section that wasn't found is in it as `not_found`. When a
report isn't stored, it says which and exits 1.

## 9. Decisions

All five were approved as recommended on 2026-12-25.

1. **Its own page, or part of Filings?** *Recommended:* its own, opened
   from Filings. *Or:* a tab there, with one page fewer but half the room.
2. **Keep the text?** *Recommended:* yes, for the companies you compare. It
   works offline and agents can read it. *Or:* keep nothing, and fetch up
   to five documents each time.
3. **What comes first?** *Recommended:* one list for the whole report, most
   words changed first, with a click on a section to narrow it. *Or:* section
   by section as filed, which is easier to follow and buries more.
4. **Should the daily run mention a new report?** *Recommended:* not in the
   first build. *Or:* a line in its notes for held names, at one SEC request
   a name a day. Alerts stay prices and dates either way.
5. **Compare the tables too?** *Recommended:* no. *Or:* list new and dropped
   row names, which would show a new segment or debt line, with more noise.

## 10. Not verified when this was written

The three fixes have been tried since, and all are kept (D196).

- **No person has checked any of this.** The readers were models, and where
  "real" ends and "trivial" begins is their judgement.
- **The unaided reading** covered annual reports only.
- **Three fixes the errors point to, not yet tried:** ignore an exhibit's
  number, keep an accounting standard's number, and leave out headings and
  table rows that read like sentences.
- **Links to a section on SEC.gov** weren't clicked.
- **Foreign filers** (20-F, 6-K) weren't tried and are out of scope.

The prototype stayed outside the repository.
