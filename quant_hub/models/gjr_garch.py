r"""GJR-GARCH(1,1) with Student-t errors: bad news and fat tails (D189).

GARCH(1,1) (``models/garch.py``) treats an up day and a down day of the same
size alike, and draws its errors from a normal law. This model drops both
assumptions. Whether that forecasts better was tested before it was built
(``docs/gjr-garch-study.md``): it does, on the US market since 1928, mostly
on volatility and the deepest fall.

The variance recursion
----------------------
.. math::

   r_t = c + \varepsilon_t, \qquad \varepsilon_t = \sqrt{h_t}\,z_t, \qquad
   z_t \text{ iid, symmetric}, \quad \mathbb E z = 0, \quad \mathbb E z^2 = 1,

   h_{t+1} = \omega + \bigl(\alpha + \gamma\,\mathbb 1\{\varepsilon_t < 0\}\bigr)
             \varepsilon_t^2 + \beta h_t .

An up day adds :math:`\alpha\varepsilon^2` to tomorrow's variance, a down day
:math:`(\alpha + \gamma)\varepsilon^2` (Glosten, Jagannathan and Runkle,
1993). With :math:`\gamma = 0` and normal errors it's GARCH(1,1).

* **Positivity:** :math:`\omega > 0,\ \alpha \ge 0,\ \alpha + \gamma \ge 0,\
  \beta \ge 0`. That's enough, because no term is then negative. It's needed,
  because with a negative slope one large shock of that sign makes the next
  h negative. :math:`\gamma` itself may be negative.
* **The asymmetry term's expectation.** :math:`z^2\mathbb 1\{z<0\}` and
  :math:`z^2\mathbb 1\{z>0\}` have the same law when z is symmetric, and add
  up to :math:`z^2`, so each has mean ½. As :math:`z_t` is independent of
  :math:`h_t`, :math:`\mathbb E[\mathbb 1\{\varepsilon_t<0\}\varepsilon_t^2]
  = \tfrac12 \mathbb E h_t`.
* **Stationarity.** So :math:`\mathbb E h_{t+1} = \omega + p\,\mathbb E h_t`
  with **persistence** :math:`p = \alpha + \gamma/2 + \beta`. It settles when
  :math:`p < 1`, at :math:`V_L = \omega/(1-p)`, where every recursion here
  starts.

The Student-t error, scaled to variance one
-------------------------------------------
Write :math:`T = N\sqrt{\nu/W}`, N normal and W an independent
:math:`\chi^2_\nu`. Then :math:`\mathbb E T^2 = \nu\,\mathbb E[1/W] =
\nu/(\nu-2)`. :math:`\mathbb E[1/W]` integrates :math:`w^{\nu/2-2}` near zero,
which is finite only when :math:`\nu > 2`: at or below 2 the error has no
variance, so h couldn't be one. Scaled, :math:`z = T\sqrt{(\nu-2)/\nu}` has
density

.. math::  f_\nu(z) = \frac{\Gamma(\frac{\nu+1}2)}{\Gamma(\frac\nu2)
           \sqrt{\pi(\nu-2)}}\Bigl(1 + \frac{z^2}{\nu-2}\Bigr)^{-(\nu+1)/2}

and a day's log-likelihood is :math:`\ln f_\nu(\varepsilon_t/\sqrt{h_t}) -
\tfrac12\ln h_t` (Bollerslev, 1987). As :math:`\nu \to \infty` it's the
normal's, so with :math:`\gamma = 0` it becomes ``fit_garch11``'s.

The forecast over n days
------------------------
The same expectation gives :math:`\mathbb E h_{t+j+1} - V_L =
p\,(\mathbb E h_{t+j} - V_L)`, GARCH(1,1)'s recursion with this p. So
``garch.average_variance_forecast``, which reads only p and :math:`V_L`,
gives the average variance here too. The errors are uncorrelated, so n times
it is the variance of the n-day log return.

**That return is not a t.** A sum of t's isn't one, even with h constant, and
here h moves as well. It's skewed too: for :math:`i < j`,
:math:`\mathbb E[\varepsilon_i h_j] = p^{\,j-i-1}\gamma\,\mathbb
E[\varepsilon_i^3;\ \varepsilon_i<0]`, negative when :math:`\gamma > 0`. So
:math:`\mathbb E[(\sum\varepsilon)^3] = 3\sum_{i<j}\mathbb
E[\varepsilon_i\varepsilon_j^2] < 0`, though each day is symmetric (for
:math:`\nu > 3`). It has no closed form: ``gjr_steps`` simulates it.

The fit
-------
Joint maximum likelihood over :math:`(c, \omega, \alpha, \gamma, \beta,
\nu)`, by the shared Nelder--Mead (``models/optimize.py``) in coordinates
where every point is a valid model, with s the sample's standard deviation:

.. math::  \frac cs,\quad \ln\frac{\omega}{s^2},\quad \mathrm{logit}\,p,\quad
           \bigl(\beta, \tfrac\alpha2, \tfrac{\alpha+\gamma}2\bigr) =
           p\,\mathrm{softmax}(x_3, x_4, 0),\quad
           \nu = \min(500,\ 2.05 + e^{x_5}).

It starts from three fixed points and from ``fit_garch11``'s answer, then
restarts from its best point until that gains less than :math:`10^{-6}`.
There's no variance targeting (fixing :math:`V_L` at the sample's variance):
GARCH(1,1)'s fit has none, so the two differ only in the model.

**When a fit is no use** (``GJRFit.refusal``): it didn't converge; p is above
``MAX_PERSISTENCE``, so there's no long-run level to forecast towards; or
:math:`\nu` is at its floor, where the variance barely exists. **Two bounds
are ordinary answers** and only noted (``GJRFit.notes``): :math:`\alpha = 0`,
up days add nothing (two thirds of the study's fits), and a large
:math:`\nu`, errors as good as normal (a tenth).

Assumptions and units
---------------------
Equally spaced decimal log returns, finite, at least ``MIN_OBSERVATIONS``.
Parameters are per period. The errors are symmetric: the market's own still
have a longer left tail than the t's. No jumps, and one set of parameters
for the whole sample.
"""

from __future__ import annotations

import math
from collections.abc import Iterator
from dataclasses import dataclass

import numpy as np

from quant_hub.models.garch import fit_garch11
from quant_hub.models.optimize import nelder_mead

MIN_OBSERVATIONS = 100
"""Smallest sample the six-parameter fit accepts. The voice asks for more."""
MAX_PERSISTENCE = 0.9995
"""Above it a shock's half-life passes five years, and V_L means nothing."""
NU_FLOOR, NU_CAP = 2.05, 500.0
"""The range fitted: the variance exists only above 2, and at 500 the t's 1%
quantile is within 0.2% of the normal's."""
_NU_NEAR_FLOOR, _NU_NORMAL = 2.1, 200.0
_ALPHA_ZERO = 1e-4
_RESTARTS, _RESTART_GAIN = 5, 1e-6
_NU_START = 8.0
_STARTS = ((0.03, 0.10, 0.90), (0.05, 0.10, 0.75), (0.02, 0.06, 0.935))   # alpha, gamma, beta


@dataclass(frozen=True)
class GJRParameters:
    """Per-period parameters of a stationary GJR-GARCH(1,1) with
    standardized Student-t errors (module docstring)."""

    mean: float
    omega: float
    alpha: float
    gamma: float
    beta: float
    nu: float

    def __post_init__(self) -> None:
        values = (self.mean, self.omega, self.alpha, self.gamma, self.beta, self.nu)
        if not all(math.isfinite(value) for value in values):
            raise ValueError("GJR parameters must be finite")
        if self.omega <= 0:
            raise ValueError("omega must be positive")
        if self.alpha < 0 or self.beta < 0 or self.alpha + self.gamma < 0:
            raise ValueError("alpha, beta and alpha + gamma must be non-negative")
        if self.persistence >= 1:
            raise ValueError("alpha + gamma/2 + beta must be < 1 for stationarity")
        if self.nu <= 2:
            raise ValueError("nu must be above 2, or the error has no variance")

    @property
    def persistence(self) -> float:
        r""":math:`\alpha + \gamma/2 + \beta`, the fraction of variance that persists."""
        return self.alpha + self.gamma / 2 + self.beta

    @property
    def unconditional_variance(self) -> float:
        r""":math:`V_L = \omega/(1-p)`, in return-squared units."""
        return self.omega / (1.0 - self.persistence)


@dataclass(frozen=True)
class GJRSimulation:
    """One simulated stationary return path and its pre-return variances."""

    parameters: GJRParameters
    returns: np.ndarray
    conditional_variances: np.ndarray


@dataclass(frozen=True)
class GJRFit:
    """Maximum-likelihood result for one return sample.

    ``conditional_variances[t]`` is :math:`h_t`, known before ``returns[t]``,
    and ``next_variance`` the first one after the sample."""

    parameters: GJRParameters
    negative_log_likelihood: float
    conditional_variances: np.ndarray
    next_variance: float
    converged: bool
    iterations: int

    @property
    def refusal(self) -> str:
        """Why nothing should be claimed from this fit, or "" (module docstring)."""
        p = self.parameters
        if not self.converged:
            return "the fit didn't converge"
        if p.persistence > MAX_PERSISTENCE:
            return (f"shocks to variance never fade in the fit (persistence "
                    f"{p.persistence:.4f}), so it has no long-run level")
        if p.nu < _NU_NEAR_FLOOR:
            return f"the fitted errors have almost no variance (nu {p.nu:.2f}, 2 is the limit)"
        return ""

    @property
    def notes(self) -> tuple[str, ...]:
        """The ordinary bounds this fit sits on (module docstring)."""
        out = []
        if self.parameters.alpha < _ALPHA_ZERO:
            out.append("up days add nothing to variance (alpha at zero)")
        if self.parameters.nu > _NU_NORMAL:
            out.append(f"the errors are as good as normal (nu above {_NU_NORMAL:.0f})")
        return tuple(out)


def t_shocks(nu: float, size: int, rng: np.random.Generator) -> np.ndarray:
    """Student-t draws scaled to variance one."""
    return rng.standard_t(nu, size) * math.sqrt((nu - 2.0) / nu)


def log_density(z: np.ndarray, nu: float) -> np.ndarray:
    r""":math:`\ln f_\nu(z)`, the standardized t's (module docstring)."""
    if not nu > 2:
        raise ValueError("nu must be above 2, or the error has no variance")
    return _log_constant(nu) - 0.5 * (nu + 1.0) * np.log1p(np.square(z) / (nu - 2.0))


def simulate_gjr(parameters: GJRParameters, n_observations: int,
                 seed: int | None = None) -> GJRSimulation:
    """Simulate ``n_observations`` returns, starting at :math:`V_L`."""
    if n_observations < 1:
        raise ValueError(f"n_observations must be >= 1, got {n_observations}")
    p = parameters
    shocks = t_shocks(p.nu, n_observations, np.random.default_rng(seed)).tolist()
    down = p.alpha + p.gamma
    returns, variances, h = [], [], p.unconditional_variance
    for z in shocks:
        e = math.sqrt(h) * z
        returns.append(p.mean + e)
        variances.append(h)
        h = p.omega + (down if e < 0 else p.alpha) * e * e + p.beta * h
    return GJRSimulation(p, np.array(returns), np.array(variances))


def gjr_variances(returns: np.ndarray, parameters: GJRParameters) -> np.ndarray:
    """:math:`h_1, \\dots, h_{n+1}`: every day's variance from the recursion,
    started at :math:`V_L`, and the one after the sample."""
    values = _validate(returns, 1)
    return np.array(_recursion((values - parameters.mean).tolist(), parameters.omega,
                               parameters.alpha, parameters.alpha + parameters.gamma,
                               parameters.beta))


def negative_log_likelihood(returns: np.ndarray, parameters: GJRParameters) -> float:
    """The sample's negative log-likelihood (module docstring)."""
    values = _validate(returns, 1)
    h = gjr_variances(values, parameters)[:-1]
    z = (values - parameters.mean) / np.sqrt(h)
    return -float(np.sum(log_density(z, parameters.nu) - 0.5 * np.log(h)))


def gjr_steps(parameters: GJRParameters, h_next: float, rng: np.random.Generator,
              paths: int, days: int) -> Iterator[np.ndarray]:
    """Driftless days from tomorrow's variance ``h_next``, one session at a
    time: each step is one log return per path."""
    if not (math.isfinite(h_next) and h_next > 0):
        raise ValueError("next variance must be positive")
    p = parameters
    h = np.full(paths, h_next)
    for _ in range(days):
        eps = np.sqrt(h) * t_shocks(p.nu, paths, rng)
        yield eps
        h = p.omega + (p.alpha + p.gamma * (eps < 0)) * eps ** 2 + p.beta * h


def fit_gjr(returns: np.ndarray, max_iterations: int = 1000) -> GJRFit:
    """Fit by maximum likelihood (module docstring). ``max_iterations``
    applies to each simplex. Raises for a series no variance model can fit;
    a fit that ran but is no use says so in ``refusal``."""
    values = _validate(returns, MIN_OBSERVATIONS)
    if max_iterations < 1:
        raise ValueError(f"max_iterations must be >= 1, got {max_iterations}")
    scale = float(np.std(values, ddof=0))
    if scale <= 0:
        raise ValueError("fitting requires returns with positive variance")
    objective = _objective(values, scale)
    results = [nelder_mead(objective, start, max_iterations) for start in _starts(values, scale)]
    iterations = sum(r.iterations for r in results)
    best = min(results, key=lambda r: r.value)
    converged = best.converged
    for _ in range(_RESTARTS):
        again = nelder_mead(objective, best.x, max_iterations)
        iterations += again.iterations
        gain = best.value - again.value
        if gain > 0:
            best, converged = again, again.converged
        if gain < _RESTART_GAIN:
            converged = converged or again.converged
            break
    parameters = _decode(best.x, scale)
    h = gjr_variances(values, parameters)
    return GJRFit(parameters, best.value, h[:-1], float(h[-1]), converged, iterations)


def _validate(returns: np.ndarray, at_least: int) -> np.ndarray:
    values = np.asarray(returns, dtype=float)
    if values.ndim != 1:
        raise ValueError("returns must be one-dimensional")
    if len(values) < at_least:
        raise ValueError(f"returns must contain at least {at_least} observations")
    if not np.isfinite(values).all():
        raise ValueError("returns must contain only finite values")
    return values


def _log_constant(nu: float) -> float:
    return (math.lgamma(0.5 * (nu + 1.0)) - math.lgamma(0.5 * nu)
            - 0.5 * math.log(math.pi * (nu - 2.0)))


def _recursion(innovations: list[float], omega: float, up: float, down: float,
               beta: float) -> list[float]:
    """The variances, on plain floats: a Python loop over a list runs about
    three times faster than over a numpy array, and a fit makes thousands."""
    h = omega / (1.0 - 0.5 * (up + down) - beta)
    out = [h]
    for e in innovations:
        h = omega + (down if e < 0 else up) * e * e + beta * h
        out.append(h)
    return out


def _objective(values: np.ndarray, scale: float):
    def objective(x: np.ndarray) -> float:
        try:
            p = _decode(x, scale)
        except (OverflowError, ValueError):
            return float("inf")
        e = values - p.mean
        h = np.array(_recursion(e.tolist(), p.omega, p.alpha, p.alpha + p.gamma, p.beta)[:-1])
        with np.errstate(all="ignore"):
            value = -float(np.sum(log_density(e / np.sqrt(h), p.nu) - 0.5 * np.log(h)))
        return value if math.isfinite(value) else float("inf")

    return objective


def _decode(x: np.ndarray, scale: float) -> GJRParameters:
    p = 1.0 / (1.0 + math.exp(-float(x[2])))
    top = max(float(x[3]), float(x[4]), 0.0)
    shares = [math.exp(float(x[3]) - top), math.exp(float(x[4]) - top), math.exp(-top)]
    total = sum(shares)
    beta, alpha, down = p * shares[0] / total, 2 * p * shares[1] / total, 2 * p * shares[2] / total
    nu = min(NU_CAP, NU_FLOOR + math.exp(min(float(x[5]), 50.0)))
    # alpha + (down - alpha) can round below zero when down is about zero.
    return GJRParameters(float(x[0]) * scale, math.exp(float(x[1])) * scale ** 2, alpha,
                         max(down - alpha, -alpha), beta, nu)


def _encode(p: GJRParameters, scale: float) -> np.ndarray:
    persistence = p.persistence
    tiny = 1e-6 * persistence                       # a share of zero has no logarithm
    down = max((p.alpha + p.gamma) / 2, tiny)
    return np.array([p.mean / scale, math.log(p.omega / scale ** 2),
                     math.log(persistence / (1.0 - persistence)),
                     math.log(max(p.beta, tiny) / down),
                     math.log(max(p.alpha / 2, tiny) / down),
                     math.log(p.nu - NU_FLOOR)])


def _starts(values: np.ndarray, scale: float) -> list[np.ndarray]:
    """Three fixed points and GARCH(1,1)'s answer, nudged off :math:`\\gamma = 0`.
    The last is left out when the nudge would leave the stationary region."""
    mean, variance = float(np.mean(values)), scale ** 2
    points = [GJRParameters(mean, variance * (1.0 - a - g / 2 - b), a, g, b, _NU_START)
              for a, g, b in _STARTS]
    nested = fit_garch11(values).parameters
    try:
        points.append(GJRParameters(nested.mean, nested.omega, max(nested.alpha - 0.01, 1e-4),
                                    0.02, nested.beta, _NU_START))
    except ValueError:
        pass
    return [_encode(p, scale) for p in points]
