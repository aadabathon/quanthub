---
name: morning
description: The user's check before the open on a trading day. Covers the desk's health, their alerts, what moved since the last snapshot, today's events for held names and the macro calendar, and your own claims, in a dozen lines or so.
---

# /morning: before the open

First read `TRADING_CHAT.md` at the root of this repository and follow it,
starting with the profile (`py -3.12 -m quant_hub.profile --json`). Then
read the last `*-morning.md` in `~/.quant_hub/agent/`, if there is one.

1. **Health:** run `py -3.12 -m quant_hub.desk status --json`.
   - Problems go on the first line.
   - If the daily run failed or died, or the snapshot is behind the last
     session, say so with the reason, and offer to run
     `py -3.12 -m quant_hub.snapshot`. It takes a few minutes. If it hasn't
     ended yet, wait for it instead.
   - If the book is behind the user's last trades, say so: those trades
     aren't in the numbers.
   - If a note says option chains are missing or a run failed or died, give
     it one clause with the reason, such as TWS not running. A missed day
     can't be filled in; the next run is today's.
2. **Alerts:** `status`'s `alerts` part. These come before anything else
   in the brief.
   - **Met:** each one, with what happened and the user's own `why` and
     `plan`, word for word. Say what they planned, not what to do. Ask what
     they did, and record it only on their answer
     (`py -3.12 -m quant_hub.alerts answer`). It's in every brief until
     then.
   - **Not checked:** which, since when and why. Never call one of these
     "not met". Offer to run `py -3.12 -m quant_hub.alerts check`.
   - **Otherwise** one clause: how many are watching. None set: say nothing.
3. **What moved:** run `py -3.12 -m quant_hub.desk changes --json`
   (against the snapshot before). Give:
   - the book's change in the profile's units, the market's and the
     regime's;
   - the voices' claims that moved most.
4. **Today:** the open is `[schedule] open_local` in `timezone`. Search the
   web for public tickers and topics only:
   - earnings, guidance or news today for each held name;
   - today's macro releases and central-bank speakers.
5. **Your claims:** the standard "llm" set on the newest snapshot, if
   `[agent] claims` is on, unless you already claimed on it
   (`TRADING_CHAT.md`).

Write about a dozen lines to `~/.quant_hub/agent/<YYYY-MM-DD>-morning.md`
and give them in the chat:
- the status line;
- the alerts met, and those not checked;
- what moved;
- what's on today;
- what, if anything, bears on a decision today. Say "nothing to act on"
  when that's the truth;
- your claims.
