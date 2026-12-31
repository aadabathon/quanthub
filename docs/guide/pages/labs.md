# The labs

The seven pages that fit models: the Simulator, the Options Lab, the
GARCH, Volatility, Kalman and Markov Labs, and Research. Each entry has
five parts (the [plan](../../guide-plan.md#3-a-pages-entry)): For, Needs,
Using it, Reading it, Shows nothing?

- **Each starts in a world whose truth is known.** The Simulator, and
  every lab's Synthetic mode, make a world from parameters you set,
  seeded, so a fit can be checked against what made it: the TRUE column
  beside the fit. Nothing is fetched or stored
  ([synthetic worlds](../data.md#synthetic-worlds)). Research's are its
  controlled worlds.
- **Then real history.** The GARCH, Kalman and Markov Labs' Market
  history, the Options Lab's **Load**, the Volatility Lab's **Compare
  with history** and Research's sources read
  [daily bars](../data.md#daily-bars) from the source you pick:
  - `file` reads your CSV imports, and nothing else;
  - `ibkr` and `massive` fetch the days the store lacks, and store them.
    Massive's free plan serves two years, whatever the lookback;
  - `synthetic` makes a series up for any symbol, the same one each time.
    Its "SPY" isn't SPY, and the page says "synthetic" wherever it names
    its data.
  - **The defaults:** the GARCH, Kalman and Markov Labs' Market history
    and the Volatility Lab's Compare with history open on `massive` when
    it's keyed, else `ibkr` when it's on, else `file` (D162); a saved
    choice is kept. The Options Lab opens on `manual`, and Research on
    its controlled world.
  - **Prices** is Adjusted by default on the GARCH, Kalman and Markov
    Labs and Research, which need returns. A CSV with only `close` is
    traded: on Adjusted the three labs use it as traded and say
    "adjusted prices not stored, so traded" (D162), while Research
    refuses it, since its P&L would miss every dividend: choose Traded
    there. The Options and
    Volatility Labs have no Prices choice: they use adjusted closes, or
    traded ones where no adjusted are stored (D38).
  - **IBKR on but not connected:** `ibkr` serves the bars it stored
    before, and the lab adds " · offline, stored bars through `<date>`"
    where it names its data. With none stored, it says "not connected to
    IBKR". Press **Connect IBKR** (top right), or pick another source.
- **Option chains** feed the Volatility Lab's Market chain and the
  Options Lab's Surface: [option-chain
  snapshots](../data.md#option-chain-snapshots), which only IBKR fetches.
  The source `stored` serves the newest saved one without a connection.
- **No lab reads your book,** French's, FRED's or the economy data.
  Research's cash rate is a number you type.
- **Each fits itself the first time it's shown,** in under two seconds,
  the Markov Lab in about four. A fresh install opens on the synthetic
  world, so none opens empty.
- **Each keeps its inputs,** its mode included, and reopens in them. A
  lab left on Market history, or the Volatility Lab left on Market chain,
  fits that again when next shown, and says why if it can't.
- **"Reading it"** links the decision, the module whose docstring holds
  the math, and the papers the lab implements. Those are in the
  literature canon, `quant_hub/data/canon/`, by strand (the file named),
  and on Research's Timeline tab. Decisions before D127 are cited by
  number, as the code cites them: [DECISIONS.md](../../../DECISIONS.md)
  starts there.
- **"Shows nothing?"** quotes each message as the page shows it. They were
  found on 2026-12-05 by opening each lab on an empty scratch store, then
  again with daily bars (the test suite's made-up closes, under `file`),
  then with an option chain stored. Every button was pressed on every
  source, once with IBKR off and once with it on but never connected; no
  socket could reach the network. A message marked *(from the code)* was
  read there, not seen. Words in angle brackets, like `<SYM>`, stand for
  what changes.
- **A field that can't be read** says so in the page's header, on every
  lab: "`<field>` must be a number (got `<text>`)", "`<field>` must be a
  whole number", "`<field>` must be at least `<n>`" or "`<field>` is
  required". Fix the field and run again.

## Simulator

**Ctrl+K:** its name.

**For:** geometric Brownian motion with the drift and volatility you set:
one sample path and a Monte Carlo of many, with what the path estimates
set against the truth. It's synthetic only, by design.

**Needs:** nothing. It runs on [synthetic
worlds](../data.md#synthetic-worlds), never stored, and simulates itself
the first time it's shown: 500 paths of 252 days in under a second.

**Using it:**
- **GBM process:** S₀, μ and σ (% a year), Days, Seed (blank for a new
  draw each time) and Paths. **Run simulation**, or Enter in a field.
- **Paths:** **Sample path** shows path 1's close, its drawdown and its
  rolling volatility; **Monte Carlo** shows every path's percentiles as a
  fan. **Vol window** re-estimates the rolling volatility on the same
  path, without a new draw.
- **Return distribution:** the sample path's returns, Log or Simple.

**Reading it:**
- **Estimates:** TRUE is what you set, ESTIMATE what the sample path gives
  back. Over a year, σ̂ lands near σ while μ̂ can be far from μ: drift is
  the hard part to measure. μ − σ²/2 is the log price's drift.
- **Terminal price S(T):** all the paths' ends. Its mean is the closed
  form S₀·exp(μT), above the median, since it's lognormal.
- **One draw drives every chart and number** (D15), and μ̂ inverts Itô
  (D16). The math: [`data/simulation.py`](../../../quant_hub/data/simulation.py)
  and [`data/stats.py`](../../../quant_hub/data/stats.py), with GBM in
  [`data/synthetic.py`](../../../quant_hub/data/synthetic.py). The papers:
  Bachelier (1900), Itô (1951), Osborne (1959) and Samuelson (1965), in
  `random-prices.json`.

**Shows nothing?**
- "Simulated `<n>` paths × `<n>` days", in the header: the run worked.
- "No simulation yet" / "Set the process on the right and press Run
  simulation." *(from the code)*: only before the first run, which starts
  on its own.
- A field's problem, such as "Days must be at least 2": fix it.

## Options Lab

**Ctrl+K:** its name.

**For:** European options on one underlying: a contract priced with its
greeks, or a market price turned into implied vol; positions of several
legs, with their P&L and risk; and a Monte Carlo check of the closed form.

**Needs:** nothing. It opens on manual inputs: spot 100, vol 20%, rate 5%.
The rest is optional:
- **Load** reads spot and realized vol from [daily
  bars](../data.md#daily-bars): pick a Source and a Symbol, and the vol is
  realized over the Vol lookback. `synthetic`'s SPY loaded at 454.70.
- **Surface** prices each contract from the newest stored [option
  chain](../data.md#option-chain-snapshots) for the symbol, fetched on
  the Volatility Lab (Market chain, source `ibkr`).

**Using it:**
- **Underlying:** Source (`manual`, or a market source), Symbol, Vol
  lookback (days) and **Load**; then Spot, Vol %, Rate % and Div yield %,
  which you can change by hand. **Flat σ** or **Surface**. The badge says
  MANUAL, LOADED, EDITED (Spot or Vol typed by hand) or SURFACE. Load
  clears EDITED. After Surface, Flat σ keeps the chain's spot, and the
  subtitle says "spot: the chain's".
  A successful Load returns to Flat σ.
  Loading another symbol, or the same one more than 20% away, re-centres
  the strikes on spot.
- **Pricer:** Call or Put, Strike and Days to expiry; **Price from σ**,
  or **σ from price** with the option's market quote. The chart is Price,
  Delta, Gamma, Theta or Vega against spot, at four times to expiry.
- **Strategy:** a Template (eleven, from a long call to a calendar), with
  Strike width % and Days to expiry, then **Use template**; or legs by
  hand (Qty ±, type, strike, days, Paid / share) with **Add leg** and
  **Remove**. Shares ± adds stock. **Days forward** moves the scenario
  date.
- **Monte Carlo:** Paths (10K, 100K or 1M), Seed and Antithetic variates;
  **Run Monte Carlo** prices the Pricer's contract. It never runs on its
  own: a change to the inputs marks the result stale.

**Reading it:**
- **Greeks** are in a trader's units: theta a day, vega and rho per
  point (D25). The Pricer's are per share; the Strategy's are the
  position's, in shares and dollars, ×100 a contract.
- **A blank premium** enters a leg at model fair value, a hypothetical
  trade; a typed one is what was paid. A calendar's numbers are sampled,
  not exact, and marked "≈".
- **Days forward** holds each leg's σ, rate and dividend yield fixed: no
  vol dynamics.
- **Monte Carlo:** the running estimate with its 95% band, narrowing like
  1/√n, and the z-score of the gap to the closed form. CONSISTENT means
  the closed form is inside the 95% interval; OUTSIDE 95% is "expected
  about 1 run in 20"; INVESTIGATE is a large disagreement.
- **On a surface,** each contract takes the surface's implied vol and its
  expiry's carry at its own strike. Spot is the chain's, and the vol, rate
  and dividend fields grey out.
- Why and how: D25, D26, D28 and D29;
  [`models/black_scholes.py`](../../../quant_hub/models/black_scholes.py),
  [`models/strategy.py`](../../../quant_hub/models/strategy.py),
  [`models/option_monte_carlo.py`](../../../quant_hub/models/option_monte_carlo.py)
  and [`models/market_surface.py`](../../../quant_hub/models/market_surface.py).
  The papers: Black and Scholes (1973), Merton (1973) and Boyle (1977),
  in `derivatives.json`.

**Shows nothing?**
- "Load failed: no imported `<SYM>` bars from `<date>` to `<date>`:
  import a CSV from the Dashboard's Market data card": the source `file`
  has none. Import a CSV, or pick another source.
- "Load failed: not connected to IBKR: press Connect IBKR (top right), or pick another source": the source
  `ibkr`, with nothing stored. Do either.
- "No surface: no saved `<SYM>` chain yet: fetch one on the Volatility
  Lab's Market chain with the source ibkr (IBKR on and connected).":
  fetch one there, then press Surface again.
- "Can't price this contract" and "Can't value this position" *(from the
  code)*, with the reason in the header, such as "Strike must be at least
  0.01": fix the field.
- "No simulation yet" / "Run Monte Carlo to price the Pricer tab's
  contract.": press it. After a change: "Inputs changed since this run;
  run again to update."
- "Monte Carlo failed: `<reason>`" *(from the code)*.

## GARCH Lab

**Ctrl+K:** its name.

**For:** GARCH(1,1) conditional volatility, fitted to a synthetic process
whose parameters you set, or to a real history.

**Needs:**
- **Synthetic:** nothing. It fits itself the first time it's shown:
  2,520 days in under a second.
- **Market history:** [daily bars](../data.md#daily-bars) for the symbol
  over the lookback, five years by default, from the Source.

**Using it:**
- **Synthetic** or **Market history.**
- **Synthetic:** Mean % / day, ω ×10⁻⁶, α, β, Days and Seed.
- **Market history:** Source, Symbol, Lookback (calendar days) and Prices
  (adjusted by default).
- **Fit GARCH,** or Enter in a field.

**Reading it:**
- **Conditional volatility:** the daily log returns above; below, the
  fitted σₜ, annualized, with its long-run level. In Synthetic the true σₜ
  is drawn dashed beneath it, so the fit shows where it departs.
- **Standardized residuals** against N(0, 1): what's left once each day
  is scaled by its σₜ. Tails fatter than the normal's are what GARCH
  doesn't explain.
- **Fitted process:** μ, ω, α, β, the persistence α + β and the long-run
  vol, with TRUE beside them in Synthetic; the −log-likelihood, and the
  optimizer's iterations.
- Volatility is annualized with 252 days (D16). The math:
  [`models/garch.py`](../../../quant_hub/models/garch.py). The papers: Engle
  (1982) and Bollerslev (1986), in `econometrics.json`.

**Shows nothing?**
- "Fitted `<n>` returns in `<n>` iterations", in the header: the fit
  worked.
- "No fit yet" / "Choose an input on the right and press Fit GARCH."
  *(from the code)*: only before the first fit, which starts on its own.
- "no imported `<SYM>` bars from `<date>` to `<date>`: import a CSV from
  the Dashboard's Market data card": the source `file` has none. Import a
  CSV, or pick another source.
- "… · adjusted prices not stored, so traded", in the fit's subtitle:
  your CSV has `close` but not `adj_close`, so the fit is on traded
  closes though Prices is Adjusted (D162). Each dividend is a small drop
  in them; import a file with `adj_close` for total returns.
- "not connected to IBKR: press Connect IBKR (top right), or pick another source": the source
  `ibkr`, with nothing stored for the window. Do either.
- "ibkr is offline (not connected to IBKR) and has no stored adjusted
  `<SYM>` bars for `<date>`..`<date>`: press Connect IBKR (top right), or pick another source":
  what IBKR stored is traded only. Choose Traded, or connect.
- "Optimizer did not converge; treat this fit with caution" *(from the
  code)*: the fit is shown, but its numbers may not be the maximum.

## Volatility Lab

**Ctrl+K:** its name.

**For:** implied-volatility surfaces. A chain, quoted off a known surface
or fetched, is turned into implied vols, fitted expiry by expiry or as one
surface, and checked for arbitrage. Its variance is then set against
GARCH's forecast and the volatility realized: the variance premium.

**Needs:**
- **Synthetic:** nothing. It fits itself the first time it's shown: 126
  quotes over six expiries, in under a second.
- **Market chain:** an [option chain](../data.md#option-chain-snapshots).
  **Fetch & fit** with the source `ibkr` fetches one and stores it (IBKR
  on, TWS running, and option market data). The day's first IBKR chain
  also lists each expiry's strikes, which takes about 40 s. The source
  `stored` fits the newest saved one, with no connection.
- **Compare with history** and the **Variance premium:** [daily
  bars](../data.md#daily-bars) for the symbol (for SPX chains, SPY's) from
  its Source, which opens on the default above. A market chain priced
  against `synthetic` history says "Priced from synthetic: made-up
  prices, not `<SYM>`'s. Pick massive, ibkr or file in Compare with
  history.", above its numbers.
- **Premium history:** a market chain's stored snapshots, at least two
  days of them, and each day's first is read. **Collect today's chains** on
  Data, the collection when TWS connects, or the scheduled
  [`chains`](../commands.md#chains) takes them.

**Using it:**
- **Chain:** **Synthetic**, with the chain (spot, rate, dividend,
  expiries, strikes), the quote noise (spread, noise, seed) and the true
  SSVI surface (ATM vol now, long run, κ, skew ρ, curvature η), then
  **Generate & fit**. Or **Market chain**: Source, Symbol, Target
  expiries (days), Strikes / expiry and a Fallback rate %, then **Fetch &
  fit**.
- **Surface fit:** **Smiles**, **Term structure** or **Surface**, which
  is a **Heatmap** or **3D** (drag to rotate, scroll to zoom).
- **Compare with history,** on Term structure: Source, Symbol, Lookback
  (days) and **Load**.
- **Fit by expiry:** **SVI** or **SSVI**. Switching refits the chain on
  the page; it never fetches again.
- **Variance premium:** **Load history**, with Compare with history's
  source, symbol and lookback.

**Reading it:**
- **Smiles:** implied vol against log-moneyness ln(K/F), a panel per
  expiry, each on its own scale.
- **Fit by expiry:** each expiry's ATM vol, the fit's beside the truth's
  (Synthetic) or the provider's own model IV (Market chain), with χ² per
  point. χ²/pt ≈ noise² when what's left is pure quote noise.
- **Checks:** butterfly and calendar arbitrage, at and between the fitted
  expiries, and the quotes used and left out (no bid, outside the bounds,
  in the money).
- **A market chain has no truth:** each expiry's forward and discount
  come from put–call parity first, on the Carry card.
- **SVI or SSVI:** SSVI has no static arbitrage by construction and is
  steadier on noisy chains, but live SPY and SPX smiles fit better with
  SVI, the default (D35).
- **Term structure:** ATM IV and √K_var (the model-free implied variance)
  by expiry, hollow where over half of it comes from the extrapolated
  wings. Loaded history adds GARCH's expected vol and trailing realized
  vols.
- **Variance premium:** the fit's implied variance against GARCH (fitted
  on bars up to the chain's day) and against the vol realized, in vol
  points. **Premium history** sets each stored day's 30-day implied
  against the vol realized after it and before it.
- **3D:** white lines are the fitted expiries. Between them total
  variance is interpolated, and the note says how much of the mesh is
  extrapolated. In Synthetic, an orange wireframe is the true surface.
- Why and how: D30, D32, D33, D34, D35, D63 and D75 to D77;
  [`models/vol_surface.py`](../../../quant_hub/models/vol_surface.py),
  [`models/svi.py`](../../../quant_hub/models/svi.py),
  [`models/ssvi_fit.py`](../../../quant_hub/models/ssvi_fit.py),
  [`models/carry.py`](../../../quant_hub/models/carry.py),
  [`models/implied_variance.py`](../../../quant_hub/models/implied_variance.py),
  [`models/variance_premium.py`](../../../quant_hub/models/variance_premium.py)
  and [`services/vol_context.py`](../../../quant_hub/services/vol_context.py).
  The papers: Carr and Madan (1998), Demeterfi and others (1999),
  Britten-Jones and Neuberger (2000), Gatheral (2004), Lee (2004),
  Bollerslev, Tauchen and Zhou (2009), Carr and Wu (2009) and Gatheral and
  Jacquier (2014), in `derivatives.json`.

**Shows nothing?**
- "Fitted `<n>` expiries from `<n>` quotes", in the header: the fit of a
  synthetic chain worked. A market chain's names its snapshot instead.
- "No fit yet" / "Set up the experiment above and press Generate & fit."
  *(from the code)*: only before the first fit, which starts on its own.
- "Fit failed: no saved `<SYM>` chain yet: fetch one on the Volatility
  Lab's Market chain with the source ibkr (IBKR on and connected)":
  Market chain with the source `stored`, and no chain stored for
  the symbol. With IBKR off, `stored` is the only chain source, so turn
  IBKR on to fetch one. Left on Market chain, the page shows this as it
  opens, under "No fit yet": press **Synthetic**, then **Generate & fit**.
- "Fit failed: not connected to IBKR: press Connect IBKR (top right), or pick another source": Market
  chain with the source `ibkr`. Connect, or pick `stored` for the newest
  saved chain.
- "No comparison yet" / "Press Load history. It uses the source, symbol
  and lookback of Compare with history, on the Term structure view: for
  SPX chains, SPY's bars.": press it.
- "History load failed: no imported `<SYM>` bars from `<date>` to
  `<date>`: import a CSV from the Dashboard's Market data card": the
  source `file` has none. The premium cards keep the last pricing that
  worked. "History load failed: not connected to IBKR: press Connect IBKR (top
  right), or pick another source": the source `ibkr`, with nothing stored.
- "`<SYM>` bars are stored ones only: not connected to IBKR", in the
  Variance premium card: it's priced against what IBKR stored before.
  Connect for today's.
- "No history yet" / "A synthetic chain has no history. A market chain's
  is its stored snapshots, one a day (D63).": fit a market chain.
- "No history yet" / "`<n>` stored days of `<SYM>` so far. The chart
  needs two, and each day's window completes 30 calendar days later.":
  keep collecting the chain, one snapshot a day. "No stored `<SYM>`
  chains." *(from the code)*: none at all.
- "No 3D surface", with the reason *(from the code)*: the heatmap still
  shows the fit.

## Kalman Lab

**Ctrl+K:** its name.

**For:** a hidden price level, and its trend if you ask for one, filtered
from noisy closes: a local level or local linear trend model, fitted by
maximum likelihood, with the filter and the smoother.

**Needs:**
- **Synthetic:** nothing. It fits itself the first time it's shown:
  2,520 days of a local level in under a second, of a local trend in
  about one and a half.
- **Market history:** [daily bars](../data.md#daily-bars) for the symbol
  over the lookback, five years by default, from the Source.

**Using it:**
- **Synthetic** or **Market history;** **Local level** or **Local
  trend.**
- **Synthetic:** Level σ % / day, Noise σ % / close, Slope σ bp / day
  (for the trend), Days and Seed.
- **Market history:** Source, Symbol, Lookback (calendar days) and
  Prices.
- **Fit model;** the chart shows **3M**, **1Y** or **ALL**. The fit
  always uses the whole sample.

**Reading it:**
- **The filtered level,** with its 95% band, is what could be known each
  day. **The smoothed level** uses the whole sample: hindsight, for
  research only, never a day's decision. In Synthetic, the true level is
  drawn beneath them.
- **Local trend:** the slope, shown as an annualized drift with its band.
- **Standardized innovations** are the one-day-ahead surprises, against
  N(0, 1). Fat tails are jumps a Gaussian model can't see.
- **As an EWMA:** a local level's filter is the best exponentially
  weighted average, so its steady-state gain and half-life say how fast
  it forgets.
- **A variance fitted to zero** gets a note saying what that means.
- The math: [`models/kalman.py`](../../../quant_hub/models/kalman.py),
  with the 252-day annualization of D16. The papers: Kalman (1960) and
  Rauch, Tung and Striebel (1965), in `econometrics.json`.

**Shows nothing?**
- "Fitted `<n>` closes in `<n>` iterations", in the header: the fit
  worked.
- "No fit yet" / "Choose an input on the right and press Fit model."
  *(from the code)*: only before the first fit, which starts on its own.
- "no imported `<SYM>` bars from `<date>` to `<date>`: import a CSV from
  the Dashboard's Market data card": the source `file` has none. Import a
  CSV, or pick another source.
- "… · adjusted prices not stored, so traded", in the fit's subtitle:
  your CSV has `close` but not `adj_close`, so the fit is on traded
  closes though Prices is Adjusted (D162). Each dividend is a small drop
  in them; import a file with `adj_close` for total returns.
- "not connected to IBKR: press Connect IBKR (top right), or pick another source": the source
  `ibkr`, with nothing stored for the window. Do either.
- "ibkr is offline (not connected to IBKR) and has no stored adjusted
  `<SYM>` bars for `<date>`..`<date>`: press Connect IBKR (top right), or pick another source":
  what IBKR stored is traded only. Choose Traded, or connect.
- "Optimizer did not converge; treat this fit with caution" *(from the
  code)*.

## Markov Lab

**Ctrl+K:** its name.

**For:** hidden volatility regimes in daily returns: a Gaussian hidden
Markov model with two or three regimes, or the count BIC picks. Each
day's regime is filtered, smoothed and decoded, with the odds of each
regime ahead.

**Needs:**
- **Synthetic:** nothing. It fits itself the first time it's shown: the
  three-regime world, with Auto, in about four seconds.
- **Market history:** [daily bars](../data.md#daily-bars) for the symbol
  over the lookback, five years by default, from the Source.

**Using it:**
- **Synthetic** or **Market history;** **2 regimes**, **3 regimes** or
  **Auto (BIC)**, which fits one, two and three and keeps the lowest BIC.
- **Synthetic:** True world (two regimes, three or none), Days and Seed.
- **Market history:** Source, Symbol, Lookback (calendar days) and
  Prices.
- **Fit regimes.** The chart shows **Filtered**, **Smoothed** or
  **Viterbi**, over **1Y**, **3Y** or **ALL**.

**Reading it:**
- **Regimes are sorted by vol,** so the calmest is always green and the
  most turbulent always orange, in every panel and table.
- **Filtered** uses the returns up to each day's close, the only ones
  that could be traded on; the parameters use the whole window, as the
  subtitle says. **Smoothed** and **Viterbi** (the single likeliest path)
  use the whole sample: hindsight.
- **Estimates:** each regime's vol, drift, expected stay, long-run share
  and share of these days, with TRUE beside them in Synthetic; then the
  log-likelihood, and the BIC of each count tried.
- **Transitions and odds:** a row is today's regime and a column
  tomorrow's, with the truth in brackets in Synthetic. The odds run from
  the last day's filtered probabilities to the long run.
- **Notes** say when EM stopped without converging (usually more regimes
  than the data supports: compare the BICs), when a regime sits on the
  variance floor (stale prices, not a market regime), and when the count
  differs from the synthetic world's.
- **Auto on the two-regime world** takes about eight seconds: there, a
  three-regime fit has nothing to find, and runs out its iterations.
- The math: [`models/markov.py`](../../../quant_hub/models/markov.py), with
  D16's annualization. The papers: Viterbi (1967), Baum and others (1970),
  Dempster, Laird and Rubin (1977), Hamilton (1989) and Kim (1994), in
  `econometrics.json`.

**Shows nothing?**
- "Fitted `<n>` regimes (lowest BIC) to `<n>` returns · `<n>` EM
  iterations", in the header: the fit worked. "(lowest BIC)" is there
  when Regimes is Auto (BIC). A one-regime fit says "Fitted 1 regime to
  `<n>` returns" *(from the code)*.
- "No fit yet" / "Choose an input on the right and press Fit regimes."
  *(from the code)*: only before the first fit, which starts on its own.
- "no imported `<SYM>` bars from `<date>` to `<date>`: import a CSV from
  the Dashboard's Market data card": the source `file` has none.
- "… · adjusted prices not stored, so traded", in the fit's subtitle:
  your CSV has `close` but not `adj_close`, so the fit is on traded
  closes though Prices is Adjusted (D162). Each dividend is a small drop
  in them; import a file with `adj_close` for total returns.
- "not connected to IBKR: press Connect IBKR (top right), or pick another source": the source
  `ibkr`, with nothing stored for the window. Do either.
- "ibkr is offline (not connected to IBKR) and has no stored adjusted
  `<SYM>` bars for `<date>`..`<date>`: press Connect IBKR (top right), or pick another source":
  what IBKR stored is traded only. Choose Traded, or connect.
- "BIC chose `<n>` regimes; this world has `<m>`, so there's no TRUE
  column to line up. Short samples often can't tell regimes apart.": the
  fit's count isn't the world's. With a count picked by hand, not Auto
  (BIC), it says "You chose `<n>` regimes; …".
- "EM stopped at `<n>` iterations without converging. That usually means
  more regimes than the data supports: compare the BIC values." *(from
  the code)*.

## Research

**Ctrl+K:** its name.

**For:** turning a hypothesis into an experiment you can repeat:
backtests that walk forward with explicit costs, against a matched
buy-and-hold; sweeps with the deflated Sharpe ratio; every run saved, so
it replays exactly; and the literature, as a timeline and a library.
(This was the main README's "Research workspace" section.)

**Needs:**
- **Nothing, for a controlled world:** the Source **Controlled world**
  makes a null random walk, a planted trend or a mean-reverting level,
  seeded ([synthetic worlds](../data.md#synthetic-worlds)). Start there:
  a method worth trusting finds nothing in the random walk and finds the
  planted trend.
- **For real prices:** [daily bars](../data.md#daily-bars) for every
  symbol in the Universe, over the dates, from the Source.
- **For papers:** nothing. The canon's 258 papers are listed, each
  linking to its source; their PDFs aren't bundled, so import your own.
  Runs, notes and PDFs are kept as [research runs and
  papers](../data.md#research-runs-and-papers).

**Using it:**
- **Experiments** has Data, Rule and Costs forms, then **Run**:
  - **Data:** Source; Control world, World prices and Seed, or Prices,
    From and Through; the Universe, comma separated; and your Hypothesis,
    written before you look.
  - **Rule:** Strategy, Signal / risk days, Threshold, Training prices,
    Refit every, Target vol % and Gross cap %. The rules are momentum,
    mean reversion, Kalman trend and level, GARCH volatility targeting,
    and Markov calm-regime; each one's threshold is explained under it.
  - **Costs:** Half spread and Commission in bps, Cash rate % a year, and
    Initial equity.
- **Parameter sweep:** Risk / signal days (evenly spaced), Thresholds,
  and the Effective independent trials you assume; **Run grid**. The GARCH
  rule has no threshold, so it has no grid: run it one experiment at a
  time.
- **Evidence:** Trades, Fits (pick one for its detail) and Robustness, the
  sweep's heatmap. **Research notes:** your conclusion, the next test, and
  what would reject the hypothesis; **Save notes**.
- **Saved runs:** every run and every sweep trial, searchable. Pick one
  to replay it.
- **Timeline:** the canon by year and strand. Pick a paper for its
  question, what it changed and assumed, its links, and the modules that
  implement it; **Open PDF**, **Open source** or **Attach PDF…**.
- **Papers:** the library. **Import PDFs…**, search, and a reading desk
  for each paper's details, status and notes, with **Save paper**, **New
  reference**, **Attach PDF…**, **Open PDF**, **Open source**, **Link
  run** and **Open linked run**.
- **From Python,** the pure engine runs on its own. Target weights use
  decision dates and earn the next session's return; costs include entry
  and rebalancing as weights drift, paid from equity:

  ```python
  import pandas as pd
  from quant_hub.models.backtest import BacktestConfig, backtest
  from quant_hub.models.backtest_stats import performance_summary

  dates = pd.bdate_range("2025-01-02", periods=4)
  prices = pd.DataFrame({"ASSET": [100, 110, 99, 105]}, index=dates)
  targets = pd.DataFrame({"ASSET": [0.0, 1.0, 1.0]}, index=dates[:-1])
  run = backtest(prices, targets, BacktestConfig(half_spread_bps=2, commission_bps=1))
  report = performance_summary(run.net_returns, turnover=run.turnover)
  # The first 10% jump was observed before entering: the strategy does not earn it.
  print(run.equity)
  ```

  `walk_forward_targets` passes only training history to fitting, and
  history through the decision date to prediction. A run made outside
  Research, such as a model's daily β with a cash rate that moves day by
  day (French's bills), can be recorded (`ResearchService.record`) and is
  kept with the same evidence as Research's own.

**Reading it:**
- **Windows:** training prices come before each test block, and the
  reported returns leave the warm-up out. Model rules refit on rolling
  training windows and use forward filters. A decision at day t's close
  earns t to t + 1. Rules are long or cash only.
- **Sizing:** each asset gets an equal budget, scaled to the target vol
  and capped at the gross cap; the rest is cash.
- **The benchmark** buys an equal-weight basket on the same first test
  close, with the same costs, and holds it. Its exposure is 100%,
  whatever the risk target.
- **The tiles:** net return over the test window, CAGR, volatility,
  Sharpe over cash with its IID standard error, the deepest drawdown and
  turnover. The line under the chart gives the training and test dates,
  the return before costs, the fees and the Sortino ratio.
- **Sweeps:** every trial and the sweep's record are saved. The deflated
  Sharpe ratio assumes IID returns and the count of independent trials you
  give it. The test window that picked the best trial is **not an
  untouched holdout**, and searches you ran outside the grid still count.
- **Saved runs** replay the exact prices and target weights they kept.
  They don't fetch newer bars or refit. Each keeps its configuration,
  where its data came from, the fitted parameters, a fingerprint of the
  code, its statistics and your conclusion, and says when the code has
  changed since. Trading at the close is an idealization; impact, taxes,
  borrowing costs and corrections for serial dependence are left out.
- Why and how: D41, D42, D58 and D80;
  [`models/backtest.py`](../../../quant_hub/models/backtest.py) and
  [`models/backtest_stats.py`](../../../quant_hub/models/backtest_stats.py)
  for the accounting and the statistics,
  [`models/strategies.py`](../../../quant_hub/models/strategies.py) and
  [`models/research_worlds.py`](../../../quant_hub/models/research_worlds.py),
  and [`services/research.py`](../../../quant_hub/services/research.py). The
  papers: Sharpe (1966), Lo (2002) and Bailey and López de Prado (2014) in
  `methodology.json`, with the rules' own in `asset-pricing.json`,
  `efficiency.json` and `econometrics.json`.

**Shows nothing?**
- "Start with a control" / "Run the default random walk: a useful
  research workflow should expose noise as well as find a planted edge.":
  press Run.
- "no imported `<SYM>` bars from `<date>` to `<date>`: import a CSV from
  the Dashboard's Market data card": the source `file` lacks a symbol in
  the Universe.
- "`<SYM>` was imported with traded prices only: choose Traded, or import
  a file with an adj_close column": choose Traded. Research doesn't fall
  back as the labs do: on traded prices a held leg's P&L misses every
  dividend (D162).
- "not connected to IBKR: press Connect IBKR (top right), or pick another source": the source
  `ibkr`, with nothing stored for the window. Do either.
- "ibkr is offline (not connected to IBKR) and has no stored adjusted
  `<SYM>` bars for `<date>`..`<date>`: press Connect IBKR (top right), or pick another source":
  what IBKR stored is traded only. Choose Traded, or connect.
- "Pick a paper" / "Click a dot or a label. Scroll to zoom into a decade,
  drag to move through time.": on the Timeline, pick one.
- "The literature canon didn't load", with the reason *(from the code)*:
  a canon file is broken. Your own papers still show.
- *(From the code:)* "Heatmap lookbacks must have equal spacing and at
  least two values"; "choose a 2×2 to 5×5 grid, at most 25 trials";
  "effective independent trials must be between 1 and grid size"; "start
  date must precede end date"; "the selected file is not a PDF"; "this is
  a reference; attach a local PDF to read it here"; and "local PDF is
  missing; attach it again to relink", which **Attach PDF…** repairs
  without losing the notes.
- "saved evidence fingerprint does not match" and "saved accounting no
  longer replays within tolerance" *(from the code)*: a saved run's
  evidence has changed since it was saved, so it isn't shown.
