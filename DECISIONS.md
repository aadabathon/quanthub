# DECISIONS.md — why Quant Hub is the way it is

Numbered, append-only. Each entry is a decision, why it was made, and what
it rules out. To change one, add a later entry that says why; never edit
an old one silently. The code cites these numbers (`D127`), so an agent
or a reader can find the reasoning behind a line.

**Numbers below D127.** The code also cites D1–D126. Those decisions were
kept in the maintainer's private notes before this log existed, and
aren't published here. The code and ARCHITECTURE.md say what each one
decided where it matters. A summary of each may be added later.

**Numbering.** One sequence, in this file only. Before you number a new
entry, check the newest number on `main` and in open pull requests. If two
entries race for one number, whichever merges second takes the next free
one, in its code citations too.

## D127 — Design decisions are recorded here, in the open (2026-12-01)

Until now Quant Hub's design decisions lived in its maintainer's private
notes, beside notes about one person's accounts and choices. So every
change to Quant Hub needed a second change in a private place, just for
its notes. Parallel agents numbering entries there raced each other, and
a stranger who clones the code couldn't read the reasoning it cites.

**Decided:**
- **Decisions about the software are recorded here, in full, from D127
  on.** That includes design, mathematics, data, layering, the desk, the
  agent's routines, and how the repository works.
- **Nothing about one person goes here, ever:** accounts, holdings,
  returns, debts, a thesis, a choice about one's own money (hard rule 6).
  Those stay in the person's private notes, and a user's settings and data
  stay in their state folder.
- **A change and its decision go in one pull request** in this repository.

**What it rules out:**
- a second, private place that must change in step with this one;
- numbers taken in two logs at once.
