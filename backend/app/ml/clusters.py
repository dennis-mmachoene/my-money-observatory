"""Groups your months into types, like "tight months" and "big lifestyle months".

Method (machine learning: K-Means clustering):
- Each complete month is described by how much was spent overall (on a log
  scale), spending compared with income, and what share went to each kind of
  spending (essentials, obligations, lifestyle, unclear, fees).
- These are put on the same scale, then K-Means tries 2, 3 and 4 groups.
- The silhouette score (from -1 to 1) measures how well separated the groups
  are. The best number of groups is kept only if its score is at least 0.25.
  Below that, the honest answer is that your months do not fall into clear types.
- Each group is named from what makes it different from your average month.
"""

from __future__ import annotations

import warnings

import numpy as np
from sklearn.cluster import KMeans
from sklearn.exceptions import ConvergenceWarning
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import StandardScaler

from app.analytics.categories import GROUPS
from app.analytics.metrics import complete_months
from app.ml.common import MIN, rands, unavailable

METHOD = "Machine learning: K-Means clustering of monthly spending profiles, checked with the silhouette score"
SHARE_GROUPS = ("essential", "obligation", "discretionary", "unclear", "fees")
MIN_SILHOUETTE = 0.25
SEED = 42
SHORT = {
    "essential": "essentials",
    "obligation": "family support and debt",
    "discretionary": "lifestyle",
    "unclear": "cash and payments to people",
    "fees": "bank fees",
}


def _profile(m: dict) -> list[float]:
    spend = max(m["spending"], 1)
    by = m["spending_by_group"]
    ratio = min(m["spending"] / m["income"], 3.0) if m["income"] > 0 else 3.0
    return [np.log1p(spend / 100), ratio, *[max(by.get(g, 0), 0) / spend for g in SHARE_GROUPS]]


def cluster_months(monthly: list[dict]) -> dict:
    window = [m for m in complete_months(monthly) if m["spending"] > 0]
    if len(window) < MIN.cluster_months:
        return unavailable(
            METHOD,
            f"You have {len(window)} complete months with spending.",
            f"Grouping months needs at least {MIN.cluster_months}.",
        )
    raw = np.array([_profile(m) for m in window])
    x = StandardScaler().fit_transform(raw)
    tried = {}
    best = None
    for k in range(2, min(4, len(window) - 1) + 1):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", ConvergenceWarning)  # identical months; handled just below
            km = KMeans(n_clusters=k, n_init=10, random_state=SEED).fit(x)
        if len(set(km.labels_)) < k:
            continue
        score = float(silhouette_score(x, km.labels_))
        tried[k] = round(score, 3)
        if best is None or score > best[1]:
            best = (km, score)
    if best is None or best[1] < MIN_SILHOUETTE:
        top = round(best[1], 2) if best else None
        return {
            "available": True,
            "found_clear_types": False,
            "method": METHOD,
            "silhouette_scores": tried,
            "explanation": "Your months do not fall into clear types: they are more alike than different "
            f"(best separation score {top}, needed {MIN_SILHOUETTE}). That usually means steady habits.",
        }
    km, score = best
    typical_spend = float(np.median([m["spending"] for m in window]))
    avg_shares = raw[:, 2:].mean(axis=0)
    clusters = []
    for c in range(km.n_clusters):
        members = [m for m, label in zip(window, km.labels_, strict=True) if label == c]
        idx = km.labels_ == c
        spend = float(np.mean([m["spending"] for m in members]))
        shares = raw[idx, 2:].mean(axis=0)
        lift = shares - avg_shares
        top_group = SHARE_GROUPS[int(np.argmax(lift))]
        level = "Heavy" if spend > 1.15 * typical_spend else "Light" if spend < 0.85 * typical_spend else "Typical"
        name = f"{level} spending, more on {SHORT[top_group]}" if lift.max() > 0.03 else f"{level} spending"
        clusters.append(
            {
                "id": c,
                "name": name,
                "months": [m["month"] for m in members],
                "average_spending": int(round(spend)),
                "average_income": int(round(np.mean([m["income"] for m in members]))),
                "shares_pct": {g: round(100 * s, 1) for g, s in zip(SHARE_GROUPS, shares, strict=True)},
                "description": f"{len(members)} months. Average spending {rands(spend)}, of which "
                f"{round(100 * shares[SHARE_GROUPS.index(top_group)])}% on {GROUPS[top_group].lower()}.",
            }
        )
    clusters.sort(key=lambda c: c["average_spending"])
    seen: dict[str, int] = {}
    for c in clusters:  # keep names unique if two groups look alike
        seen[c["name"]] = seen.get(c["name"], 0) + 1
        if seen[c["name"]] > 1:
            c["name"] = f"{c['name']} ({seen[c['name']]})"
    latest = window[-1]["month"]
    latest_cluster = next(c for c in clusters if latest in c["months"])
    return {
        "available": True,
        "found_clear_types": True,
        "method": METHOD,
        "k": km.n_clusters,
        "silhouette": round(score, 3),
        "silhouette_scores": tried,
        "clusters": clusters,
        "latest_month": latest,
        "latest_cluster": latest_cluster["name"],
        "explanation": f"Your {len(window)} complete months fall into {km.n_clusters} types "
        f"(separation score {round(score, 2)}; 1 is perfect, below {MIN_SILHOUETTE} would mean no clear types). "
        f"Your latest complete month, {latest}, was a '{latest_cluster['name']}' month.",
    }
