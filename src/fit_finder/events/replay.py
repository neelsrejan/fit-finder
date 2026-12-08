"""Replay held-out reviews as a three-arm warning design.

Group A sends no warning. Group B warns from the calibrated logistic model.
Group C warns from the calibrated LightGBM model. A warning fires when
P(small) + P(large) is at least the threshold. This is a design mock on
reviews that already happened. It is not live traffic.

The proxy return rate is the share of held-out rows that are bad-fit
(small or large) and were not warned. Group A warns nobody, so its rate is
the test-set bad-fit share.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from fit_finder.events.power import sample_size_per_arm

PROXY_LABEL = "proxy return rate (bad-fit reviews: small or large)"
BANNER = "Design mock, not live traffic"
Z_95 = 1.959963984540054


def wilson_interval(successes: int, n: int, z: float = Z_95) -> tuple[float, float, float]:
    """Point estimate and Wilson 95% interval for a binomial proportion."""
    if n <= 0:
        return 0.0, 0.0, 0.0
    p = successes / n
    z2 = z * z
    denom = 1.0 + z2 / n
    center = (p + z2 / (2.0 * n)) / denom
    margin = z * math.sqrt((p * (1.0 - p) / n) + z2 / (4.0 * n * n)) / denom
    low = max(0.0, center - margin)
    high = min(1.0, center + margin)
    return float(p), float(low), float(high)


def _arm(bad: np.ndarray, warned: np.ndarray) -> dict:
    n = int(len(bad))
    still_bad = bad & ~warned
    successes = int(still_bad.sum())
    rate, low, high = wilson_interval(successes, n)
    false_alarm = (~bad) & warned
    return {
        "proxy_return_rate": rate,
        "wilson_low": low,
        "wilson_high": high,
        "bad_fit_unwarned": successes,
        "n": n,
        "warning_rate": float(warned.mean()) if n else 0.0,
        "false_alarm_rate": float(false_alarm.mean()) if n else 0.0,
    }


def replay(scores: pd.DataFrame, threshold: float = 0.5) -> dict:
    """Score groups A, B, and C on one held-out table."""
    bad = scores["bad_fit"].astype(bool).to_numpy()
    warned_b = scores["p_bad_logistic"].to_numpy(dtype=float) >= float(threshold)
    warned_c = scores["p_bad_lightgbm"].to_numpy(dtype=float) >= float(threshold)
    none = np.zeros(len(bad), dtype=bool)
    arms = {"A": _arm(bad, none), "B": _arm(bad, warned_b), "C": _arm(bad, warned_c)}
    base = arms["A"]["proxy_return_rate"]
    planned = max(0.0, base - 0.02)
    return {
        "banner": BANNER,
        "label": PROXY_LABEL,
        "threshold": float(threshold),
        "n": int(len(scores)),
        "arms": arms,
        "shoppers_per_arm_for_2_points": sample_size_per_arm(base, planned) if base != planned else 0,
    }


def scores_from_test(test: pd.DataFrame, logistic: np.ndarray, lightgbm: np.ndarray, classes: tuple[str, ...] = ("small", "fit", "large")) -> pd.DataFrame:
    """Compact replay table: one row per held-out review."""
    small = classes.index("small")
    large = classes.index("large")
    bad = test["fit"].astype(str).isin(["small", "large"]).to_numpy()
    return pd.DataFrame(
        {
            "bad_fit": bad.astype(int),
            "p_bad_logistic": logistic[:, small] + logistic[:, large],
            "p_bad_lightgbm": lightgbm[:, small] + lightgbm[:, large],
        }
    )
