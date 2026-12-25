---
name: consider
description: Before the user trades. Covers what the desk says about the move they're weighing, their own record on trades like it, the news, and the strongest case against. It turns their expectation into claims and records the decision once they confirm. Pass what they're weighing, e.g. "/consider trim MSFT by 5".
argument-hint: what you're weighing
---

# /consider: before a trade

First read `TRADING_CHAT.md` at the root of this repository and follow it,
starting with the profile (`py -3.12 -m quant_hub.profile --json`). What
they're weighing is the argument: $ARGUMENTS

1. **Is the desk current?** Run `py -3.12 -m quant_hub.desk status --json`.
   If the book or the snapshot is behind, every number is of the old book:
   say so first.
2. **The desk on it:** run `py -3.12 -m quant_hub.desk view --json`.
   - Give each voice's claims on the book and on the name, if it's held:
     its 21- and 63-session return band, its fall chances and its
     volatility.
   - Give the proposals, and their effect under the other voices.
   - **The what-if:** run
     `py -3.12 -m quant_hub.desk whatif --trade "SYM ±units" --json`
     (or `"SYM ±$amount"`; repeat `--trade` for several) in the background.
     It can take minutes. It gives every voice's claims on the book after
     the trade, beside the book as held, at the snapshot's closes. Show:
     - what the trade does to each voice's 21-session 5% and 95%, its fall
       chances and its volatility;
     - β before and after;
     - any flag: short, or cash below zero.
   - **If it says the held book "differs"** from the stored claims, the
     data moved since the snapshot. The comparison is still like for like.
3. **Their record on trades like it:**
   - Run `py -3.12 -m quant_hub.trades timing --json`: entries or exits,
     their window p and markouts.
   - Run `py -3.12 -m quant_hub.trades trips --json` for this name's past
     round trips.
   - Say what it means for this trade. For a sale, for instance: have their
     exits beaten luck so far, and did the names keep rising after?
4. **Their own limits:** set the trade against `[risk]` (the largest single
   name, the fall and the bad month they've said they'd accept; margin,
   shorting, options) and `[goals]` (horizon, dated needs). Say where it
   crosses one. It's context to weigh, never a rule.
5. **The news:** the name's recent news and next earnings date. Search the
   web for the public ticker only.
   - **Who owns it:** `py -3.12 -m quant_hub.holders SYM --top 10 --json`
     gives the latest quarter's 13F holders, how many added, trimmed or
     sold out, and the institutional share. It's quarterly and up to 45
     days late, so it's context, not a signal. If it says nothing is
     stored, skip it.
6. **The strongest case against,** then the case for, briefly. Don't tell
   them to buy or sell: lay it out, and the call is theirs.
7. **Turn their expectation into claims.**
   - Propose the exact lines, e.g. `MSFT.return@21 q -8%,-2%,2%,6%,14%`
     or `book.fall@63 >= 10% p 30%`.
   - Ask them to confirm or edit.
   - On their OK, record the decision under "me" with
     `py -3.12 -m quant_hub.decide`:
     - each claim as `--claim`;
     - `--trade "SYM ±units"` once they've traded (or what they plan);
     - `--why` in their own words.
   - If you disagree with their claims, record your own under "llm" too
     (`--json`, as `TRADING_CHAT.md` shows).
8. **Offer an alert for an exit they state.** Only when they give a price,
   a day's move or a date to get out, or to look again. Never suggest a
   level of your own.
   - Check `py -3.12 -m quant_hub.alerts list --json` first: they may have
     it already. A changed level is `--replaces ID`.
   - Show the exact line, with their own words as the reason, e.g.
     `py -3.12 -m quant_hub.alerts add "MSFT close <= 400" --why "below here I was wrong"`.
     A price means the close. Use `touch` only if they say touched.
   - Run it only on their OK of that line.
   - If it says the price is beyond the level already, ask which they mean:
     met now (`--if-met record`), or once it has come back (`--if-met wait`).
   - Say when they'd hear: the morning after the session, not live. It
     tells them what happened and doesn't trade.
