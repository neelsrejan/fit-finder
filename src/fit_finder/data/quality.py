"""Missingness by retailer, and the Rent the Runway rating gap.

Missing means a null measurement, or a category stored as unknown.
The rating gap uses Rent the Runway only. ModCloth's rating is a quality
score, so it is not mixed into the satisfaction number.
"""

from __future__ import annotations

import pandas as pd

QUALITY_FEATURES = (
    "height_in",
    "weight_lbs",
    "age",
    "bust_band",
    "cup",
    "size_index",
    "body_type",
    "rented_for",
    "category",
)

RETAILER_NAMES = {
    "renttherunway": "Rent the Runway",
    "modcloth": "ModCloth",
}


def _missing(series: pd.Series) -> pd.Series:
    if series.dtype == object or str(series.dtype).startswith("string"):
        text = series.astype(str).str.strip().str.lower()
        return series.isna() | text.isin(["", "unknown", "nan", "none"])
    return series.isna()


def missing_shares(frame: pd.DataFrame) -> dict:
    by_source = {}
    for source, label in RETAILER_NAMES.items():
        group = frame[frame["source"].astype(str).eq(source)]
        shares = {}
        for column in QUALITY_FEATURES:
            if column not in group.columns or len(group) == 0:
                shares[column] = None
            else:
                shares[column] = round(float(_missing(group[column]).mean()), 4)
        by_source[source] = {"retailer": label, "rows": int(len(group)), "missing_share": shares}
    return {"features": list(QUALITY_FEATURES), "by_source": by_source}


def explorer_tables(frame: pd.DataFrame) -> dict:
    """Fit mix and the largest categories, so the page can filter without the raw file."""
    fit_rows = []
    for source, label in RETAILER_NAMES.items():
        group = frame[frame["source"].astype(str).eq(source)]
        for fit in ("small", "fit", "large"):
            fit_rows.append({"retailer": label, "source": source, "fit": fit, "reviews": int(group["fit"].astype(str).eq(fit).sum())})
    counts = frame.groupby(["source", "category"], observed=True).size().reset_index(name="reviews")
    categories = []
    for source, label in RETAILER_NAMES.items():
        group = counts[counts["source"].astype(str).eq(source)].sort_values("reviews", ascending=False).head(12)
        for row in group.itertuples(index=False):
            categories.append(
                {"retailer": label, "source": source, "category": str(row.category), "reviews": int(row.reviews)}
            )
    return {"fit_mix": fit_rows, "categories": categories}


def rating_gap(frame: pd.DataFrame) -> dict:
    """Mean rating for fit reviews minus mean rating for small or large, Rent the Runway only."""
    group = frame[frame["source"].astype(str).eq("renttherunway")]
    rated = group[group["rating"].notna()]
    fit = rated[rated["fit"].astype(str).eq("fit")]["rating"]
    bad = rated[rated["fit"].astype(str).isin(["small", "large"])]["rating"]
    fit_mean = float(fit.mean()) if len(fit) else None
    bad_mean = float(bad.mean()) if len(bad) else None
    gap = None if fit_mean is None or bad_mean is None else float(fit_mean - bad_mean)
    return {
        "retailer": "Rent the Runway",
        "fit_mean_rating": fit_mean,
        "bad_fit_mean_rating": bad_mean,
        "gap": gap,
        "fit_n": int(len(fit)),
        "bad_fit_n": int(len(bad)),
    }
