---
name: week
description: The user's weekly brief. Covers the week on the desk, every voice, the record, the news, next week's calendar and the questions to settle before the next open. It also records your own claims.
---

# /week: the weekly brief

First read `TRADING_CHAT.md` at the root of this repository and follow it,
starting with the profile (`py -3.12 -m quant_hub.profile --json`): the
ground rules, the commands, claims and privacy. Then read the last brief,
the newest `*-week.md` in `~/.quant_hub/agent/`, and say what changed since
it. The profile's `[schedule] week_day` is when this usually runs.

## 1. Bring the book current

1. **Read the book's age.** Run `py -3.12 -m quant_hub.desk status --json`
   and note `book.export_day`, `book.history_imported` and
   `book.current_to`.
2. **Import anything newer.** List the newest files in the profile's
   `[accounts] positions_folder` and `activity_folder`. For any positions
   export newer than `export_day`, run
   `py -3.12 -m quant_hub.trades import-positions FILE`. For any activity
   download newer than `history_imported`, run `import-activity FILE`.
3. **Ask when nothing is new enough.** If neither folder has anything from
   the past week, or the folders aren't set, tell the user first: trades
   made since aren't in the book. Ask for fresh downloads, with their
   broker's steps (`TRADING_CHAT.md`). Wait for their answer, or their
   go-ahead to go on without them.
4. **Re-take the snapshot if needed.** If you imported something, or
   `status` says the snapshot is behind the last session, run
   `py -3.12 -m quant_hub.snapshot`, which takes a few minutes. Then run
   `status` again.

## 2. Read

- `py -3.12 -m quant_hub.desk status --json`
- `py -3.12 -m quant_hub.desk changes --since <a week ago> --json`. If it
  says "nothing to show" because no snapshot is that old, compare with the
  oldest one instead: `--since <its number>`, from `stored` in
  `desk view --json`. Then say which dates the change covers.
- `py -3.12 -m quant_hub.desk view --json`
- `py -3.12 -m quant_hub.desk record --json`
- `py -3.12 -m quant_hub.trades trips --since <a week ago> --json`
- `py -3.12 -m quant_hub.decide --list --json`
- `py -3.12 -m quant_hub.positioning --json`: who's crowded in 50 futures
  markets. If it says `"stored": false`, leave it out of the brief, and tell
  the user once that `py -3.12 -m quant_hub.positioning --fetch` starts it.
  Otherwise run it again with `--fetch --json`, for Friday's report.

## 3. Write the brief

Keep it to about one screen, in the profile's units:

1. **The headline:**
   - the book's value and its change over the week, split into price
     moves (each holding's units × its price change) and trades and cash;
   - the benchmark's week (`[goals] benchmark`);
   - the regime, and whether it moved.
2. **The voices:**
   - **Where they stand.** Each voice's 21-session 5%, 50% and 95%, its
     chances of a 10% and a 20% fall within 63 sessions, and its
     volatility.
   - **Where they disagree most, and why:** each voice's one assumption.
   - **What each proposes,** and its effect under the other voices.
   - **Each voice's record so far:** n, skill, p, by regime; "too early"
     while `desk record` says so.
3. **The fundamental and market lens.** Search the web for public tickers
   and topics only:
   - For each holding with earnings in the next 14 days, or a week's move
     beyond ±10%: its news (results, guidance, downgrades). Split the move
     into the market (β × the benchmark's week) and the stock's own part.
   - The week's drivers: the central bank, rates, inflation, jobs, sector
     news. Is the volatility event-driven (a dated catalyst) or regime-like
     (broad and persistent)?
   - Next week's calendar: data releases, the central bank, earnings for
     held names.
   - **Futures positioning,** two or three lines: the day the positions are
     of, how many markets are at a three-year extreme against a usual week
     (`extremes`), which they are, and the biggest moves (`biggest_moves`).
     A usual week has several extremes, so say when the count is ordinary.
     It describes who holds what and doesn't predict: draw no trade from it.
4. **This week's trades.** For each one:
   - what the desk said that day (`desk view --snapshot N`);
   - the claims the user recorded;
   - how it has gone since.

   If there were trades, offer `/review` for the full review.
5. **Judgment:**
   - where the lenses agree and where they conflict;
   - the strongest case against the book's biggest risk, set against the
     user's goals and the risk they've said they'd accept (`[goals]`,
     `[risk]`, the thesis);
   - the user's own record where it bears on that risk (exits, capture).
6. **Your claims:** the standard "llm" set on the newest snapshot, as
   `TRADING_CHAT.md` says (skip it if `[agent] claims` is off, or you
   already claimed on that snapshot). Show them in the brief.
7. **The questions to settle before the next open.**
8. **The scorecard, monthly.** If there's no `*-scorecard.md` in
   `~/.quant_hub/agent/`, or the newest is a month old, offer `/scorecard`
   at the end.

Write it to `~/.quant_hub/agent/<YYYY-MM-DD>-week.md`, creating the folder
if needed. Give it in the chat as your answer. Cite the snapshot (number
and hash) at the top.
