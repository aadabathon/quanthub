---
name: review
description: After the user trades. Imports the newest downloads, then sets each new trade beside what the desk said that day, what the user expected and what has happened since. It judges the process, not only the outcome.
---

# /review: after trades

First read `TRADING_CHAT.md` at the root of this repository and follow it,
starting with the profile (`py -3.12 -m quant_hub.profile --json`). Then
read the last `*-review.md` in `~/.quant_hub/agent/` to find where the last
review stopped.

1. **Import the newest downloads.** Import the newest activity download
   from `[accounts] activity_folder` with
   `py -3.12 -m quant_hub.trades import-activity FILE`. If there's a newer
   positions export in `[accounts] positions_folder`, import that too
   (`import-positions FILE`). If nothing is newer than the trades the user
   mentions, or the folders aren't set, ask for a fresh download first,
   with their broker's steps (`TRADING_CHAT.md`).
2. **Find the new trades:** run
   `py -3.12 -m quant_hub.trades trips --since <the last review's date> --json`.
3. **Review each trade:**
   - **The desk that day.** Find the snapshot as of the session before the
     trade with `desk changes --since <that day> --json` (its `old`), or
     `desk view --snapshot N`. Give what each voice claimed and proposed.
     A trade older than the first snapshot has no desk to compare with;
     say so.
   - **What the user expected.** Check `decide --list --json` for the
     decision and its claims. If there's none, say so: that trade has
     nothing to score.
   - **Since then:** the price move, in the profile's units, from the
     newest snapshot.
   - **Timing,** once its windows have passed:
     `py -3.12 -m quant_hub.trades timing --json`, that decision's better
     days and markouts.
4. **Judge the process:**
   - Was it decided with claims?
   - What did the voices warn of?
   - Did it follow the user's measured pattern, from `timing` (entries,
     exits, capture)?
   - Did it cross a limit they set in `[risk]`?
   - What would have changed the call?
5. **Offer to record** any claims the user wants to add now: under "me",
   with their OK of the exact lines.

Write it to `~/.quant_hub/agent/<YYYY-MM-DD>-review.md` and give it in the
chat.
