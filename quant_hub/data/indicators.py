r"""Four chart indicators on daily closes: moving averages, Bollinger bands,
RSI and MACD (the Chart page, G; ``docs/godel-chart-design.md``, D183).

They describe the closes they're given. Nothing here is a signal.

Conventions
-----------
:math:`C_t` is the close of stored bar :math:`t = 1, 2, \dots`. Indicators
count **bars, not days**: a missing day is simply not a bar. Each function
returns an array as long as its input, NaN before the first bar it can
cover, so nothing is ever estimated from too few bars.

Moving averages
---------------
.. math::

    \mathrm{SMA}_t = \frac1n \sum_{i=0}^{n-1} C_{t-i}, \qquad
    \mathrm{EMA}_t = \alpha C_t + (1-\alpha)\,\mathrm{EMA}_{t-1},
    \quad \alpha = \frac{2}{n+1},

both from bar :math:`n`, with the EMA seeded by the first SMA,
:math:`\mathrm{EMA}_n = \mathrm{SMA}_n`.

**Why** :math:`\alpha = 2/(n+1)`. Unrolled, the EMA gives the close
:math:`k` bars back the weight :math:`\alpha(1-\alpha)^k`, so its average
age is :math:`\sum_k k\,\alpha(1-\alpha)^k = (1-\alpha)/\alpha`. An SMA's is
:math:`(n-1)/2`. Setting them equal gives :math:`\alpha = 2/(n+1)`. On a
steady trend an average lags by its average age, so both lag by the same
:math:`(n-1)/2` bars.

**The seed fades.** After :math:`k` more bars it still has the weight
:math:`(1-\alpha)^k`: under 1% after 47 bars for :math:`n = 20`, 116 for 50
and 461 for 200.

Bollinger bands
---------------
.. math::

    \mathrm{SMA}_t \pm k\,\sigma_t, \qquad
    \sigma_t = \sqrt{\frac1n \sum_{i=0}^{n-1} (C_{t-i} - \mathrm{SMA}_t)^2},

from bar :math:`n`, with :math:`n = 20` and :math:`k = 2`. The deviation
divides by :math:`n`: the window is described, not used to estimate a
population. Dividing by :math:`n - 1` would widen the bands by
:math:`\sqrt{20/19}`, 2.6%. They are not a 95% band: closes in a window
aren't independent draws around its mean.

RSI (Wilder)
------------
With the gains :math:`U_t = \max(C_t - C_{t-1}, 0)` and the losses
:math:`D_t = \max(C_{t-1} - C_t, 0)`,

.. math::

    G_t = G_{t-1} + \frac{U_t - G_{t-1}}{n}, \qquad
    L_t = L_{t-1} + \frac{D_t - L_{t-1}}{n}, \qquad
    \mathrm{RSI}_t = 100\,\frac{G_t}{G_t + L_t}.

:math:`G` and :math:`L` are seeded by the plain means of the first
:math:`n` gains and losses, which take :math:`n + 1` closes, so it starts at
bar :math:`n + 1`. This is :math:`100 - 100/(1 + G/L)` rewritten, without
its division by zero when nothing fell. When nothing has moved yet,
:math:`G = L = 0` and the RSI is undefined: NaN.

Wilder's :math:`\alpha` is :math:`1/n`, not :math:`2/(n+1)`, so his average
age is :math:`n - 1`: a 14-bar RSI remembers as long as a 27-bar EMA.

MACD
----
.. math::

    \mathrm{MACD}_t = \mathrm{EMA}^{12}_t - \mathrm{EMA}^{26}_t, \quad
    \mathrm{signal} = \mathrm{EMA}^{9}(\mathrm{MACD}), \quad
    \mathrm{histogram} = \mathrm{MACD} - \mathrm{signal}.

The MACD starts at bar 26, and the signal, seeded by the MACD's first nine
values, at bar 34. It's in the price's own units: on a price rising
:math:`b` a bar it settles at :math:`b(26 - 12)/2 = 7b`, the difference of
the two lags. So its size can't be compared between securities.

Scaling
-------
Multiply every close by :math:`c > 0`, as a split adjustment does, and the
averages, the bands and the MACD scale by :math:`c` while the RSI doesn't
change. A dividend adjustment scales only the bars before the ex-date, so
it does move them (the design's section 5).

What others do differently
--------------------------
- **TradingView** seeds an EMA with the first close, so its EMAs and MACD
  differ until the seed fades. Its RSI and Bollinger bands are these.
- **TA-Lib** seeds as here, but starts the MACD's fast EMA on bars 15 to 26,
  so both its averages begin together.
- **pandas** divides a rolling deviation by :math:`n - 1` unless told.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np

BOLLINGER_N, BOLLINGER_K = 20, 2.0
RSI_N = 14
MACD_FAST, MACD_SLOW, MACD_SIGNAL = 12, 26, 9

MIN_LENGTH, MAX_LENGTH = 2, 400
"""The lengths a moving average may have on the page."""


def _series(closes: np.ndarray) -> np.ndarray:
    x = np.asarray(closes, dtype=float)
    if x.ndim != 1:
        raise ValueError(f"closes must be one-dimensional, got shape {x.shape}")
    if not np.isfinite(x).all():
        raise ValueError("closes must all be finite: an indicator counts stored bars only")
    return x


def _length(n: int, name: str = "n") -> int:
    if n != int(n) or n < 1:
        raise ValueError(f"{name} must be a whole number of bars, at least 1; got {n}")
    return int(n)


def _windows(x: np.ndarray, n: int) -> np.ndarray:
    """Every run of ``n`` values, one a row; none when there are too few."""
    if len(x) < n:
        return np.empty((0, n))
    return np.lib.stride_tricks.sliding_window_view(x, n)


def _late(values: np.ndarray, length: int) -> np.ndarray:
    """``values`` at the end of ``length`` bars, NaN before them."""
    out = np.full(length, np.nan)
    if len(values):
        out[length - len(values):] = values
    return out


def _smoothed(x: np.ndarray, n: int, alpha: float) -> np.ndarray:
    """``s[t] = s[t-1] + alpha·(x[t] − s[t-1])``, seeded at the n-th value by
    the mean of the first ``n`` (module docstring)."""
    out = np.full(len(x), np.nan)
    if len(x) < n:
        return out
    s = float(x[:n].mean())
    out[n - 1] = s
    for t in range(n, len(x)):
        s += alpha * (float(x[t]) - s)
        out[t] = s
    return out


def sma(closes: np.ndarray, n: int) -> np.ndarray:
    """The simple average of the last ``n`` closes, from bar ``n``."""
    x, n = _series(closes), _length(n)
    return _late(_windows(x, n).mean(axis=1), len(x))


def ema(closes: np.ndarray, n: int) -> np.ndarray:
    """The exponential average with α = 2/(n+1), from bar ``n``, seeded by
    the first ``n`` closes' mean."""
    x, n = _series(closes), _length(n)
    return _smoothed(x, n, 2.0 / (n + 1))


#: The page's two kinds of moving average.
AVERAGES: dict[str, Callable[[np.ndarray, int], np.ndarray]] = {"SMA": sma, "EMA": ema}


@dataclass(frozen=True)
class Bollinger:
    middle: np.ndarray = field(repr=False)
    lower: np.ndarray = field(repr=False)
    upper: np.ndarray = field(repr=False)


def bollinger(closes: np.ndarray, n: int = BOLLINGER_N, k: float = BOLLINGER_K) -> Bollinger:
    """The SMA and ``k`` population deviations either side, from bar ``n``."""
    x, n = _series(closes), _length(n)
    if not k > 0:
        raise ValueError(f"k must be positive, got {k}")
    middle = sma(x, n)
    width = k * _late(_windows(x, n).std(axis=1), len(x))
    return Bollinger(middle, middle - width, middle + width)


def rsi(closes: np.ndarray, n: int = RSI_N) -> np.ndarray:
    """Wilder's RSI, 0 to 100, from bar ``n + 1``; NaN while nothing has moved."""
    x, n = _series(closes), _length(n)
    if len(x) < 2:
        return np.full(len(x), np.nan)
    change = np.diff(x)
    gain = _smoothed(np.maximum(change, 0.0), n, 1.0 / n)
    loss = _smoothed(np.maximum(-change, 0.0), n, 1.0 / n)
    total = gain + loss
    moved = total > 0                     # False for NaN too
    out = np.full(len(x), np.nan)
    out[1:][moved] = 100.0 * gain[moved] / total[moved]
    return out


@dataclass(frozen=True)
class MACD:
    line: np.ndarray = field(repr=False)
    signal: np.ndarray = field(repr=False)
    histogram: np.ndarray = field(repr=False)


def macd(closes: np.ndarray, fast: int = MACD_FAST, slow: int = MACD_SLOW,
         signal: int = MACD_SIGNAL) -> MACD:
    """The fast EMA less the slow one, its own EMA, and their difference. The
    line starts at bar ``slow``, the other two at ``slow + signal − 1``."""
    x = _series(closes)
    fast, slow, signal = _length(fast, "fast"), _length(slow, "slow"), _length(signal, "signal")
    if fast >= slow:
        raise ValueError(f"fast must be shorter than slow, got {fast} and {slow}")
    line = ema(x, fast) - ema(x, slow)
    started = line[slow - 1:]             # empty when the slow average never starts
    smooth = _late(_smoothed(started, signal, 2.0 / (signal + 1)), len(x))
    return MACD(line, smooth, line - smooth)
