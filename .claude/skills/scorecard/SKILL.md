---
name: scorecard
description: The monthly scorecard. Sets the user and you against the baseline and head to head with every voice and each other, on only the claims you share, overall and by regime. Says honestly how much the evidence can bear yet, and what to change in how you claim.
---

# /scorecard: who adds anything, and where

First read `TRADING_CHAT.md` at the root of this repository and follow it,
starting with the profile (`py -3.12 -m quant_hub.profile --json`). Then
read the last `*-scorecard.md` in `~/.quant_hub/agent/`, if there is one.
Run this about once a month: `/week` offers it when a month has passed
since the last one.

1. **Read:**
   - `py -3.12 -m quant_hub.desk status --json`. If the daily run hasn't
     been resolving, say so first: nothing new gets scored.
   - `py -3.12 -m quant_hub.desk scorecard --json`
   - `py -3.12 -m quant_hub.desk record --json`, for the voices' own
     records and calibration.
2. **How much can it bear?** Each claim adds about one independent window
   per its horizon. A 21-session claim adds one a month, and no p appears
   before 5 windows. Say how many windows each comparison rests on. With
   too few, give the point estimates as **too early**, never as findings.
3. **Against the baseline:** the user ("me"), you ("llm") and each voice.
   For each, give skill, n and p on each claim, overall and in the regimes
   seen.
4. **Head to head,** on the claims both made:
   - me against llm;
   - each of you against each voice.

   Give skill, wins out of paired, and p. This is the fair comparison:
   comparing skill against the baseline across authors mixes different
   samples.
5. **Calibration** of "me" and "llm":
   - Are the 5% and 95% lines crossed about 5% of the time?
   - Do the event chances match how often the events happened?

   Lean too wide or too narrow, and say which.
6. **What to change in how you claim**, as proposals for the user:
   - wider or narrower bands;
   - leaning on a voice that has earned it, in this regime;
   - the standard claims themselves (`[agent] standard_claims`);
   - or claiming less, if you add nothing over the baseline.

   Don't change the profile yourself. Propose, and the user decides (or
   runs `/setup`).
7. **The user's own record,** from step 3. Say where their claims have
   beaten the baseline or you, and where they haven't. Judge the process.

Write it to `~/.quant_hub/agent/<YYYY-MM-DD>-scorecard.md` and give it in
the chat.
