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

## D129 — Your profile: how you want the agent to work for you (2026-12-01)

The agent's routines need to know who they're working for:
- what to call you;
- how much to explain, and how far to derive;
- your goals, in your words;
- your schedule;
- how blunt to be, and whether to teach.

None of that should be written into the routines themselves, or they'd
serve one person. So each user gets a profile: `~/.quant_hub/profile.toml`,
beside the settings, outside git. It's read and checked by
`python -m quant_hub.profile [--json] [--template]`.

**Decided:**
- **TOML, checked as the settings are** (D34). Every field is optional.
  An unknown section or key, a wrong type, or a value out of range is
  reported, and that field keeps its default. A missing file reads as
  every default with `exists: false`. Reading writes nothing.
- **It never holds holdings, balances, loan amounts or account numbers.**
  The desk reads what you hold from your broker's files; the profile is
  only how you want to work. Account kinds are words (`roth`), never
  names or numbers. Needs for cash are dates and what for, never amounts.
- **`[risk]` is context, never a rule.** It's what you've said you'd
  accept: the agent argues with it, and nothing enforces it. There are no
  rule sets and no orders.
- **Your thesis is a file of its own,** `thesis.md` beside the profile, in
  your words, since prose doesn't belong in TOML.
- **Schema 1:** the fields are listed in `quant_hub/profile.py`'s
  docstring. `--template` prints a commented profile of the defaults; a
  test holds every example in it valid and every field named.
- **The command exits 1 when the file has a problem,** so a routine can
  say so before it starts.
- **Claim forms are checked against the desk's targets:** a target, a
  horizon in sessions, and an optional event threshold (`book.return@21`,
  `book.fall@63>=10%`).

**What it rules out:**
- **Markdown with a header block:** friendlier, but nothing can check it.
- **A section of `settings.toml`:** that mixes the app's settings with the
  agent's.
- **A profile committed to the repository:** it's one person's, so it
  stays in their state folder (hard rule 6).

**Next:** the agent's routines move into this repository and read the
profile. Then `/setup`, which writes it by interviewing you.

## D130 — The trading routines, for anyone, in this repository (2026-12-01)

A clone of Quant Hub is now the app and its agent environment. Open a
Claude Code chat in the repository, and six routines are there, as skills
in `.claude/skills/`:
- `/setup`, the interview that writes the profile (D129);
- `/morning`, `/week`, `/consider`, `/review` and `/scorecard`.

The brief they follow is `TRADING_CHAT.md`. They were first written for one
person, then generalized: everything that was that person's now comes from
the profile.

**Decided:**
- **Every routine starts with the profile** (`quant_hub.profile --json`):
  - what to call the user, how much to explain, how far to derive;
  - tone, disclaimers, units, teaching, and whether and what to claim;
  - the open and the weekly day;
  - the broker's download steps and folders;
  - goals, risk and thesis, as context to argue with, never rules.

  With no profile, a routine says so, offers `/setup`, and runs on the
  defaults.
- **What stays the same for everyone:**
  - **The user trades.** No order code exists, and the agent gives no buy
    or sell instruction.
  - **Models are voices with records.**
  - **The agent reads Quant Hub's commands,** and never computes analytics
    of its own.
  - **Claims are recorded so they can be scored.** The agent's go under
    "llm"; the user's go under "me", only with their OK of the exact
    lines.
  - **Web searches carry public tickers only.**
  - **The record lives in files** under `~/.quant_hub/agent/`.
- **The agent never reads `settings.toml`,** which holds the user's API
  keys. `/setup` shows the lines for the user to add themselves.
- **The routines can't drift from the code.**
  `tests/test_agent_routines.py` reads the brief and every skill. Every
  command they name must have a `main`, every subcommand must be one its
  parser takes (asked of the parser itself), every flag must be declared
  in its source, and every profile field must be in the schema.
- **The hygiene test** stops treating the brief's name as private, scans
  `.claude/` (other worktrees aside), and refuses any file named like a
  user's personal state (`profile.toml`, `thesis.md`, `directions.md`,
  `*-estate.md`). `.gitignore` lists them too, with `.claude/worktrees/`
  and `.claude/settings.local.json`.
- **`.claude/settings.json` allows the read-only commands** without
  asking: the profile, the desk, three of `trades`, and `decide --list`.
  Importing, snapshots, recording a decision, web searches and writing a
  brief still ask, outside auto mode, unless the user allows them.

**What it rules out:**
- routines that encode one person's schedule, broker or tone;
- an agent that reads keys, or writes the profile without the user's OK
  of its exact text;
- a brief that names a command the code doesn't have.
