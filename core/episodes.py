"""Past-episode matching: which earlier stretch of Ajman's own history looks most like the last six months,
and what happened in the twelve months after it.

Method (deterministic, no learned model):
1. For every month, take the year-on-year change in new registrations (3-month totals, in log points) and the
   change in the professional-licence share, over a 6-month window. That window is the month's fingerprint.
2. Compare the latest window with every earlier window whose next 12 months are already known, using the
   root-mean-square difference. Windows must not span the 2022/2023 change of source (register snapshot to
   issuance records), gaps or partial months.
3. Keep the three closest stretches that do not overlap. Their year-on-year path over the next 12 months is
   applied to the same months of last year, giving an evidence-based path next to scenarios A, B and C.

Event names (config/episodes.yaml) only label a stretch; they are context, never causes.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from core.settings import DataUnavailable, config
from core.store import get_series

WINDOW = 6       # months in a fingerprint
AHEAD = 12       # months of "what happened next"
MIX_WEIGHT = 0.5  # weight of the licence-mix change next to the volume change
TOP = 3


def _monthly():
    tot = get_series(["new_reg_total"])
    tot = tot.loc[~tot["is_partial"].astype(bool)]
    if tot.empty:
        raise DataUnavailable("No complete monthly registrations")
    idx = pd.period_range(tot["period"].min(), tot["period"].max(), freq="M").astype(str)
    level = tot.set_index("period")["value"].reindex(idx)
    source = tot.set_index("period")["source"].reindex(idx).fillna("")
    source = source.map(lambda s: "issuance" if "issuance" in s else "register" if "register" in s else "")
    types = get_series(["new_reg_total"], "licence_type")
    types = types.loc[~types["is_partial"].astype(bool)]
    prof = types.loc[types["group"] == "Professional"].set_index("period")["value"].reindex(idx)
    return level, source, prof


def _features(level, prof):
    # 3-month averages of the months present, so a single missing month (e.g. Nov-Dec 2024) does not end the series
    s3 = level.rolling(3, min_periods=1).mean()
    yoy = np.log(s3 / s3.shift(12))                        # log points, ~ % change / 100
    share = prof.rolling(3, min_periods=1).sum() / level.rolling(3, min_periods=1).sum()
    mix = share - share.shift(12)
    return s3, yoy, mix


def _label(start: str, end: str) -> tuple[str, str, str]:
    """Name of a documented event overlapping the stretch, else its dates."""
    for e in config("episodes") or []:
        e_end = e.get("end") or "9999-12"
        if e["start"] <= end and e_end >= start:
            return e["name"], e.get("name_ar", e["name"]), e.get("source", "")
    return "", "", ""


def match(top: int = TOP) -> dict:
    level, source, prof = _monthly()
    s3, yoy, mix = _features(level, prof)
    periods = list(level.index)
    last = periods[-1]
    n = len(periods)
    pos = {p: i for i, p in enumerate(periods)}

    def window(i):
        return slice(i - WINDOW + 1, i + 1)

    def clean(i, ahead=0):
        """One source, at most two missing months, from the start of the yoy base to the end of the outcome."""
        lo, hi = i - WINDOW + 1 - 14, i + ahead
        if lo < 0 or hi >= n:
            return False
        span = source.iloc[lo:hi + 1]
        span = span[span != ""]
        return (span.nunique() == 1 and level.iloc[lo:hi + 1].isna().sum() <= 2
                and np.isfinite(yoy.iloc[window(i)]).all() and np.isfinite(yoy.iloc[i + 1:i + ahead + 1]).all())

    cur = pos[last]
    if not clean(cur):
        raise DataUnavailable("The latest six months are incomplete; matching needs a clean window")
    now_y, now_m = yoy.iloc[window(cur)].to_numpy(), mix.iloc[window(cur)].fillna(0).to_numpy()

    candidates = []
    for i in range(WINDOW + 14, cur - AHEAD + 1):
        if not clean(i, AHEAD):
            continue
        y, m = yoy.iloc[window(i)].to_numpy(), mix.iloc[window(i)].fillna(0).to_numpy()
        if not np.isfinite(y).all():
            continue
        d = float(np.sqrt(np.mean((y - now_y) ** 2) + MIX_WEIGHT * np.mean((m - now_m) ** 2)))
        candidates.append((d, i))
    if len(candidates) < top:
        raise DataUnavailable("Not enough clean history to compare")
    candidates.sort()
    dists = np.array([d for d, _ in candidates])

    chosen = []
    for d, i in candidates:
        if all(abs(i - j) >= 9 for _, j in chosen):
            chosen.append((d, i))
        if len(chosen) == top:
            break

    # Base for paths: the same calendar months last year (keeps Ajman's own seasonality).
    future = pd.period_range(pd.Period(last, "M") + 1, periods=AHEAD, freq="M").astype(str)
    base = [level.get(str(pd.Period(p, "M") - 12), np.nan) for p in future]
    matches, paths = [], []
    for d, i in chosen:
        end, start = periods[i], periods[i - WINDOW + 1]
        after = periods[i + 1:i + AHEAD + 1]
        before12 = level.iloc[i - 11:i + 1].sum()
        after12 = level.iloc[i + 1:i + AHEAD + 1].sum()
        ratios = np.exp(yoy.iloc[i + 1:i + AHEAD + 1].to_numpy())
        path = np.array(base) * ratios
        paths.append(path)
        name, name_ar, src = _label(start, end)
        matches.append({
            "start": start, "end": end, "event": name, "event_ar": name_ar, "event_source": src,
            "distance": round(d, 4),
            # share of all comparable past stretches that are further away than this one
            "closer_than_pct": round(float((dists > d).mean() * 100), 1),
            "next12_change_pct": round(float((after12 / before12 - 1) * 100), 1) if before12 else None,
            "then_yoy_pct": [round(float(np.expm1(v) * 100), 1) for v in yoy.iloc[i - WINDOW + 1:i + AHEAD + 1]],
            "after_periods": after,
        })
    paths = np.array(paths)
    out_path = pd.DataFrame({"period": future, "mean": np.nanmedian(paths, axis=0),
                             "lo": np.nanmin(paths, axis=0), "hi": np.nanmax(paths, axis=0)})
    strength = "strong" if matches[0]["closer_than_pct"] >= 95 else "moderate" if matches[0]["closer_than_pct"] >= 80 else "weak"
    return {
        "window": [periods[cur - WINDOW + 1], last],
        "now_yoy_pct": [round(float(np.expm1(v) * 100), 1) for v in yoy.iloc[window(cur)]],
        "matches": matches,
        "path": out_path,
        "strength": strength,
        "compared": len(candidates),
        "method": (f"{WINDOW}-month fingerprint of year-on-year change in new registrations (3-month totals) and the "
                   f"professional-licence share; root-mean-square distance against {len(candidates)} earlier "
                   f"stretches with {AHEAD} known months after them. Paths apply each match's year-on-year changes "
                   "to the same months of last year."),
        "caveat": ("Before 2023 the monthly counts come from the register snapshot (licences still registered), "
                   "after that from issuance records. Stretches never mix the two, and only year-on-year changes "
                   "are compared, but older levels understate openings."),
    }


def closest_scenario(result: dict, forecast: pd.DataFrame) -> dict:
    """Which of scenarios A, B and C is nearest to the past-episode path over the same months."""
    path = result["path"].set_index("period")["mean"]
    totals = {}
    for s in ("A", "B", "C"):
        f = forecast.loc[forecast["scenario"] == s].set_index("period")["mean"]
        common = path.index.intersection(f.index)
        if len(common):
            totals[s] = float(f.loc[common].sum())
    common_total = float(path.loc[path.index.intersection(
        forecast.loc[forecast["scenario"] == "B", "period"])].sum())
    if not totals:
        return {"scenario": None, "path_total": common_total, "totals": totals}
    best = min(totals, key=lambda s: abs(totals[s] - common_total))
    return {"scenario": best, "path_total": round(common_total), "totals": {k: round(v) for k, v in totals.items()}}


if __name__ == "__main__":
    r = match()
    print("window", r["window"], "now", r["now_yoy_pct"], r["strength"], "compared", r["compared"])
    for m in r["matches"]:
        print(m["start"], m["end"], m["event"] or "-", m["closer_than_pct"], m["next12_change_pct"])
    print(r["path"].round(0).to_string(index=False))
