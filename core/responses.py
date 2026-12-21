"""Response ledger: what DED did about an alert, and whether it worked.

record() stores an action and freezes its baseline on the day it is recorded:
- a sector, area or licence type is compared with a weighted mix of similar groups that got no action
  (a synthetic control fitted on the 24 months before the action; weights are non-negative and sum to 1);
- the Ajman total has no comparable groups, so its baseline is last year's same month times the growth rate
  of the six months before the action.
evaluate() then compares actual registrations with that frozen baseline as new months arrive:
fewer than 3 months -> "too early"; otherwise the cumulative effect with a 95% range from the pre-period fit.
A range that includes zero is "no clear effect", never a success.

Only aggregate counts are used. Records live in data/cache/responses.json; every change is in the audit log.
"""
from __future__ import annotations

from hashlib import sha256

import numpy as np
import pandas as pd
from scipy.optimize import nnls

from core.security import LOCK, audit
from core.settings import DataUnavailable, data_dir, now, read_json, write_json
from core.store import get_series

ACTIONS = {
    "renewal_reminders": ("Targeted renewal reminders", "رسائل تذكير موجهة بالتجديد"),
    "fee_instalments": ("Fee instalments", "تقسيط الرسوم"),
    "fee_waiver": ("Fee or fine waiver", "إعفاء من الرسوم أو الغرامات"),
    "sector_outreach": ("Sector outreach", "تواصل مع القطاع"),
    "fast_track": ("Fast-track licensing", "تسريع إصدار الرخص"),
    "promotion": ("Promotion campaign", "حملة ترويجية"),
    "other": ("Other", "أخرى"),
}
VERDICTS = {
    "too_early": ("Too early to judge", "من المبكر الحكم"),
    "worked": ("Worked", "نجح"),
    "no_clear": ("No clear effect", "لا أثر واضح"),
    "worse": ("Made things worse", "أثر سلبي"),
}
PRE_MONTHS = 24
MIN_POST = 3
MAX_POST = 12
GROUP_TYPES = ("total", "licence_type", "activity", "area")


def _path():
    return data_dir() / "cache" / "responses.json"


def _wide(group_type: str) -> pd.DataFrame:
    """Complete monthly registrations, one column per group, every month present (missing = NaN)."""
    rows = get_series(["new_reg_total"], None if group_type == "total" else group_type)
    rows = rows.loc[~rows["is_partial"].astype(bool)]
    if rows.empty:
        raise DataUnavailable("No complete monthly registrations for this group type")
    wide = rows.pivot_table(index="period", columns="group", values="value", aggfunc="sum").sort_index()
    return wide.reindex(pd.period_range(wide.index[0], wide.index[-1], freq="M").astype(str))


def _months_before(start: str, k: int) -> list[str]:
    p = pd.Period(start, "M")
    return [str(p - n) for n in range(k, 0, -1)]


def _baseline(group_type: str, group: str, start: str, exclude: set[str]) -> dict:
    wide = _wide(group_type)
    if group not in wide.columns:
        raise ValueError("This group has no monthly data")
    if group_type == "total":
        pre6 = _months_before(start, 6)
        last_year = [str(pd.Period(p, "M") - 12) for p in pre6]
        a = wide[group].reindex(pre6).to_numpy()
        b = wide[group].reindex(last_year).to_numpy()
        both = ~np.isnan(a) & ~np.isnan(b)  # months present in both years only
        if both.sum() < 3:
            raise DataUnavailable("Need at least three of the six months before the action, and the same months a year earlier")
        growth = float(a[both].sum() / b[both].sum())
        # pre-period fit of the same rule (used for the uncertainty range): 12 months before the action
        fit = []
        for p in _months_before(start, 12):
            q = pd.Period(p, "M")
            w6 = [str(q - n) for n in range(6, 0, -1)]
            ly = [str(pd.Period(x, "M") - 12) for x in w6]
            base = wide[group].get(str(q - 12))
            if base is None or np.isnan(base) or np.isnan(wide[group].get(p, np.nan)):
                continue
            g = wide[group].reindex(w6).sum() / max(wide[group].reindex(ly).sum(), 1)
            fit.append((wide[group][p] - base * g) / max(wide[group].reindex(w6).mean(), 1))
        rmse = float(np.sqrt(np.mean(np.square(fit)))) if fit else 0.3
        return {"method": "trend", "growth": round(growth, 4), "pre_rmse": round(rmse, 4),
                "pre_mean": float(np.nanmean(a))}
    pre = _months_before(start, PRE_MONTHS)
    window = wide.reindex(pre)
    target = window[group]
    # gaps and partial months in the source (e.g. Oct-Dec 2024) are allowed, up to a quarter of the window
    if target.notna().sum() < max(12, PRE_MONTHS * 3 // 4):
        raise DataUnavailable("This group needs at least 18 of the 24 months before the action")
    donors = [c for c in window.columns if c != group and c not in exclude and c not in ("Other", "Unknown")
              and window[c][target.notna()].notna().sum() >= target.notna().sum() - 2 and window[c].mean() >= 5]
    if len(donors) < 2:
        raise DataUnavailable("Fewer than two comparable groups without an action")
    ok = target.notna() & window[donors].notna().all(axis=1)
    y = (target / target.mean())[ok].to_numpy()
    means = window[donors].mean()
    x = (window[donors] / means)[ok].to_numpy()
    # non-negative weights that sum to 1: the sum constraint as a heavily weighted extra row
    lam = 100.0
    w, _ = nnls(np.vstack([x, lam * np.ones(len(donors))]), np.append(y, lam))
    w = w / w.sum() if w.sum() else np.full(len(donors), 1 / len(donors))
    rmse = float(np.sqrt(np.mean((x @ w - y) ** 2)))
    weights = {d: round(float(v), 4) for d, v in zip(donors, w) if v >= 0.005}
    total = sum(weights.values())
    weights = {d: round(v / total, 4) for d, v in weights.items()}
    return {"method": "synthetic", "weights": weights, "donor_pre_means": {d: float(means[d]) for d in weights},
            "pre_mean": float(target.mean()), "pre_rmse": round(rmse, 4), "pre_start": pre[0], "pre_end": pre[-1]}


def records() -> list[dict]:
    return read_json(_path(), [])


def record(action: str, group_type: str, group: str, start: str, owner: str, user: str,
           alert_id: str | None = None, end: str | None = None, note: str = "") -> dict:
    if action not in ACTIONS:
        raise ValueError("Unknown action")
    if group_type not in GROUP_TYPES:
        raise ValueError("Unknown group type")
    if not owner.strip() or not user.strip():
        raise ValueError("An owner and a user are required")
    try:
        s = pd.Period(start, "M")
        e = pd.Period(end, "M") if end else None
    except (ValueError, TypeError):
        raise ValueError("Months must be YYYY-MM")
    today = pd.Timestamp.now(tz="Asia/Dubai").tz_localize(None).to_period("M")
    if s > today + 12 or (e is not None and e < s):
        raise ValueError("Invalid start or end month")
    with LOCK:
        items = records()
        # groups that already have an action are not used as comparisons for this one
        exclude = {r["group"] for r in items if r["group_type"] == group_type and r["group"] != group}
        baseline = _baseline(group_type, group, str(s), exclude)
        stamp = now()
        rid = "R-" + sha256(f"{group_type}|{group}|{s}|{action}|{stamp}".encode()).hexdigest()[:8]
        last_data = _wide(group_type).index[-1]
        item = {"id": rid, "action": action, "group_type": group_type, "group": group, "start": str(s),
                "end": str(e) if e else None, "owner": owner.strip()[:80], "note": note.strip()[:300],
                "alert_id": alert_id, "recorded": stamp, "recorded_by": user,
                # recorded after its start month already had data: shown openly, never hidden
                "backdated": str(s) <= last_data, "baseline": baseline}
        items.append(item)
        write_json(_path(), items)
        audit("response_recorded", user=user, response_id=rid, response_action=action, group_type=group_type,
              group=group, start=str(s), alert_id=alert_id)
    return item


def withdraw(rid: str, user: str, reason: str) -> None:
    """Marks a record as withdrawn (kept in the file and the audit log, left out of results)."""
    if not reason.strip():
        raise ValueError("A reason is required")
    with LOCK:
        items = records()
        for r in items:
            if r["id"] == rid:
                r["withdrawn"] = {"by": user, "time": now(), "reason": reason.strip()[:200]}
                write_json(_path(), items)
                audit("response_withdrawn", user=user, response_id=rid, reason=reason.strip()[:200])
                return
    raise ValueError("Unknown response id")


def evaluate(item: dict) -> dict:
    """Actual vs the frozen baseline, from 12 months before the action to the latest complete month."""
    b = item["baseline"]
    wide = _wide(item["group_type"])
    start = item["start"]
    first = str(pd.Period(start, "M") - 12)
    periods = [p for p in wide.index if p >= first]
    actual = wide.reindex(periods)[item["group"]]
    if b["method"] == "trend":
        expected = pd.Series([wide[item["group"]].get(str(pd.Period(p, "M") - 12), np.nan) * b["growth"]
                              for p in periods], index=periods)
        scale = b["pre_mean"]
    else:
        donors = list(b["weights"])
        idx = wide.reindex(periods)[donors].div(pd.Series(b["donor_pre_means"]))
        w = pd.Series(b["weights"])
        # a donor missing in a month: re-weight the others for that month
        num = idx.mul(w).sum(axis=1, min_count=1)
        den = idx.notna().mul(w).sum(axis=1)
        expected = num / den.replace(0, np.nan) * b["pre_mean"]
        scale = b["pre_mean"]
    series = pd.DataFrame({"period": periods, "actual": actual.to_numpy(), "expected": expected.to_numpy()})
    last_end = item.get("end") or periods[-1]
    cap = str(pd.Period(start, "M") + MAX_POST - 1)
    post = series[(series["period"] >= start) & (series["period"] <= min(last_end, cap))].dropna()
    n = len(post)
    effect = float((post["actual"] - post["expected"]).sum()) if n else 0.0
    base = float(post["expected"].sum()) if n else 0.0
    half = 1.96 * b["pre_rmse"] * scale * np.sqrt(max(n, 1))
    if n < MIN_POST:
        verdict = "too_early"
    elif effect - half > 0:
        verdict = "worked"
    elif effect + half < 0:
        verdict = "worse"
    else:
        verdict = "no_clear"
    return {"series": series, "months": n, "effect": round(effect), "effect_pct": round(effect / base * 100, 1) if base else None,
            "range": [round(effect - half), round(effect + half)], "verdict": verdict,
            "weak_fit": b["pre_rmse"] > 0.35, "measured_to": post["period"].max() if n else None}


def overlaps(item: dict, items: list[dict]) -> list[str]:
    """Other active records on the same group whose periods overlap: their effects cannot be told apart."""
    end = item.get("end") or "9999-12"
    return [r["id"] for r in items if r["id"] != item["id"] and not r.get("withdrawn")
            and r["group_type"] == item["group_type"] and r["group"] == item["group"]
            and r["start"] <= end and (r.get("end") or "9999-12") >= item["start"]]


def ledger() -> list[dict]:
    """Every active record with its current result."""
    items = [r for r in records() if not r.get("withdrawn")]
    out = []
    for r in items:
        try:
            res = evaluate(r)
        except (DataUnavailable, KeyError, ValueError) as e:
            res = {"verdict": "too_early", "months": 0, "effect": None, "effect_pct": None, "range": None,
                   "series": None, "weak_fit": False, "error": type(e).__name__, "measured_to": None}
        out.append({**r, "result": res, "overlaps": overlaps(r, items)})
    return sorted(out, key=lambda r: r["recorded"], reverse=True)


def summary() -> pd.DataFrame:
    """What has worked in Ajman so far, by action type (judged records only)."""
    rows = []
    for r in ledger():
        res = r["result"]
        if res["verdict"] == "too_early":
            continue
        rows.append({"action": r["action"], "worked": res["verdict"] == "worked", "effect_pct": res["effect_pct"]})
    if not rows:
        return pd.DataFrame(columns=["action", "uses", "worked", "avg_effect_pct"])
    d = pd.DataFrame(rows)
    g = d.groupby("action").agg(uses=("worked", "size"), worked=("worked", "sum"), avg_effect_pct=("effect_pct", "mean"))
    return g.reset_index().sort_values(["worked", "avg_effect_pct"], ascending=False).reset_index(drop=True)
