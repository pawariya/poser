"""Accuracy, a confidence interval, and a binomial test for POSER trials.

The accuracy is how often the first claim matched the ground truth. The
interval is a Wilson score interval around that rate. The p-value is an
exact two-sided binomial test of "this rate equals a baseline" (default
one half, a coin flip). It is not itself the accuracy.
"""

from math import comb, sqrt


def wilson_interval(successes: int, trials: int, z: float = 1.96) -> tuple[float, float]:
    if trials <= 0:
        return (0.0, 0.0)
    phat = successes / trials
    z2 = z * z
    denom = 1 + z2 / trials
    center = (phat + z2 / (2 * trials)) / denom
    margin = z * sqrt(phat * (1 - phat) / trials + z2 / (4 * trials * trials)) / denom
    return (max(0.0, center - margin), min(1.0, center + margin))


def _pmf(k: int, trials: int, baseline: float) -> float:
    return comb(trials, k) * baseline**k * (1 - baseline) ** (trials - k)


def binomial_p_value(successes: int, trials: int, baseline: float = 0.5) -> float:
    """Exact two-sided p-value for observing `successes` under Bin(trials, baseline)."""
    if trials <= 0:
        return 1.0
    if not 0 < baseline < 1:
        raise ValueError("baseline must be between 0 and 1")
    observed = _pmf(successes, trials, baseline)
    total = 0.0
    for k in range(trials + 1):
        probability = _pmf(k, trials, baseline)
        if probability <= observed + 1e-15:
            total += probability
    return min(1.0, total)


def summarize(successes: int, trials: int, baseline: float = 0.5) -> dict:
    low, high = wilson_interval(successes, trials)
    accuracy = (successes / trials) if trials else 0.0
    return {
        "successes": successes,
        "trials": trials,
        "accuracy": accuracy,
        "interval_low": low,
        "interval_high": high,
        "baseline": baseline,
        "p_value": binomial_p_value(successes, trials, baseline),
    }
