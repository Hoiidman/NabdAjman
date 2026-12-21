import sys, json, re
sys.path.insert(0, ".")
import pandas as pd, numpy as np
from core.store import load_table
from core.security import suppress
f = suppress(load_table()); f = f[~f.is_partial.astype(bool) & (f.indicator == "new_reg_total")]
al = pd.read_json(sys.argv[1])
def series(gt, g):
    s = f[(f.group_type == gt) & (f.group == g)].set_index("period")["value"]
    s.index = pd.PeriodIndex(s.index, freq="M")
    return s.reindex(pd.period_range("2010-01", "2026-06", freq="M"))
out = []
for _, a in al.iterrows():
    s = series(a.group_type, a.group)
    p = pd.Period(a.seen, "M")
    nums = [float(x.replace(",", "")) for x in re.findall(r"[-+]?[\d,]+\.?\d*", str(a.expected))[:2]]
    act = float(re.findall(r"[-+]?[\d,]+\.?\d*", str(a.actual))[0].replace(",", ""))
    down = act < (nums[0] + nums[1]) / 2
    nxt = [p + k for k in (1, 2, 3)]
    nxt = [x for x in nxt if x <= pd.Period("2026-06", "M")]
    if len(nxt) < 2:
        verdict = "too early"
    else:
        now, before = s.loc[nxt], s.loc[[x - 12 for x in nxt]]
        if now.isna().any() or before.isna().any():
            verdict = "can't score"
        else:
            chg = now.sum() / before.sum() - 1
            verdict = "held" if (chg < 0) == down else "false alarm"
    out.append({**a.to_dict(), "direction": "down" if down else "up", "verdict": verdict})
o = pd.DataFrame(out)
o.to_json(sys.argv[2], orient="records", indent=1, force_ascii=False)
o["yr"] = o.seen.str[:4]
print(pd.crosstab([o.yr, o.direction], o.verdict, margins=True))
print(o[o.yr == "2026"][["seen", "group_type", "group", "direction", "verdict"]].to_string())
