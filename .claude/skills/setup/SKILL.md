---
name: setup
description: The first-run interview. Asks how the user wants the agent to work (what to call them, their goals, their broker and download folders, the risk they'd accept, their schedule, how blunt to be) and writes their profile, ~/.quant_hub/profile.toml, with their OK. Run it again to change the profile.
---

# /setup: the user's profile

First read `TRADING_CHAT.md` at the root of this repository: the ground
rules and privacy apply here too. This routine writes one file, the
profile, and only with the user's OK of its exact text. It never reads or
writes `settings.toml`, which holds their keys.

Ask one step at a time, in plain words. Say what each answer is for, and
that every step can be skipped: a skipped field keeps its default. They
can stop at any point, and a second run edits what's there.

1. **The install.** Run `py -3.12 -m quant_hub.desk status --json` and
   `py -3.12 -m quant_hub.profile --json`.
   - If the desk command fails, Quant Hub isn't installed in this Python:
     point them to the README's "Getting started" and stop.
   - If a profile exists, show it (values, and which are defaults) and ask
     what to change. Change only that, and keep the rest as it is.
2. **You** → `[you]`: what to call them; their experience with markets
   (`new`, `some`, `experienced`); how far into the math to go (`school`,
   `calculus`, `graduate`).
3. **Goals** → `[goals]`: what they're investing for, in their own words;
   the horizon in years; any dated needs for cash, as a date and what for,
   **never an amount**; the benchmark (`SPY` unless they say otherwise).
4. **Accounts** → `[accounts]`. Say first: **never type an account number
   or a balance here.** The desk reads what they hold from their broker's
   files. Ask:
   - the broker (`fidelity`, `ibkr` or `other`);
   - the account kinds, as words (`taxable`, `traditional`, `roth`, `hsa`,
     `other`);
   - where their positions export and activity download land (two
     folders).
5. **Risk** → `[risk]`, each optional. Say what it's for: "I use this to
   argue with you, never to grade you." Ask about:
   - a fall they'd sit through (a fraction);
   - a bad month they'd accept (whole dollars);
   - the largest single name (a fraction);
   - margin, shorting, and options (`none`, `defined`, `any`).
6. **Schedule** → `[schedule]`: their time zone (an IANA name such as
   `America/Chicago`); the market's open on their clock (`HH:MM`); the day
   for `/week`.
7. **The agent** → `[agent]`.
   - **Tone:** show one sample line in each, about the same made-up book,
     and ask which they want:
     - `blunt`: "Your exits have been no better than luck; this sale looks
       like the last three."
     - `measured`: "On the evidence so far, which is thin, your exits
       haven't beaten luck, and this sale resembles the last three."
   - **Disclaimers:** a one-line reminder per brief that the numbers are
     models and the call is theirs, or none.
   - **Units:** dollars or percent.
   - **Teaching:** each voice's assumption and paper when it matters, or
     not.
   - **Claims:** your own scored claims each `/morning` and `/week`, or
     not. Leave `standard_claims` at its default unless they ask;
     `/scorecard` proposes changes to it later.
8. **Thesis**, optional → `thesis.md`, beside the profile. What they
   believe about markets and their book, in their words, and what would
   prove it wrong. Write it only if they give one, as they say it.
9. **Data and keys.** Say what each source gives and costs:
   - Ken French's factors and Shiller's data are free, with no key;
   - Massive (daily bars without a broker connection) and FRED (the VIX
     and bill rates) are free with a key;
   - Interactive Brokers is optional.

   **They put keys into `settings.toml` themselves.** Show the lines for
   them to add, from the README's "Settings" section and the user guide's
   first run (`docs/guide/first-run.md`), and never read the file.
10. **The daily run.** The desk's record only accrues if a snapshot is
    taken every trading day before the open. Point them to the README's
    scheduling steps. Scheduling a task changes their system, so they run
    it, not you.
11. **Backup.** Show the lines for them to add to `settings.toml`:
    - `[export] include` for their download folders (and the agent's memory
      folder, if they want it backed up);
    - `[backup] offsite` and `recipient` for the encrypted copy off the
      machine.

    The user guide's "Exporting everything" (`docs/guide/data.md`) has
    the one-time key steps.
12. **The profile.** Start from `py -3.12 -m quant_hub.profile --template`,
    fill in their answers, and leave every skipped field commented out.
    Show them the whole file. On their OK, write it in UTF-8 to the `path`
    that `profile --json` reported. Then run `py -3.12 -m quant_hub.profile
    --json` again: it must show no problems. Fix any with them.
13. **The guard,** once the download folders are set. Offer to turn on the
    holdings scan for this clone. It refuses any commit that adds what
    they hold or traded, an account id or a balance, read fresh from their
    downloads each time and never written down:
    - show the line, `git config core.hooksPath .githooks`, and on their
      OK run it in this repository;
    - check it with `py -3.12 -I tools/holdings_scan.py --staged`: it should
      say nothing about missing folders.

    If they'd rather not, it stays off; say that a commit could then carry
    their data unnoticed.
14. **First steps:**
    - import their first downloads (`py -3.12 -m quant_hub.trades
      import-positions FILE` and `import-activity FILE`);
    - take the first snapshot (`py -3.12 -m quant_hub.snapshot`);
    - then `/morning`.

Close with one line on where the profile is, and that `/setup` changes it
any time.
