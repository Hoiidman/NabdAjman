"""Month-by-month replay of the alert engine, seeing only data up to each month."""
import sys, json
sys.path.insert(0, ".")
import pandas as pd
import core.alerts as A
from core.store import load_table
full = load_table()
real_read = A.read_json
A.read_json = lambda p, d: {} if "status" in str(p) or "acknowledged" in str(p) else real_read(p, d)
rows = []
for cut in [str(p) for p in pd.period_range("2025-01", "2026-06", freq="M")]:
    A.load_table = lambda c=cut: full[full["period"] <= c]
    for a in A.get_alerts():
        if a["period"] != cut or a["rule"] == "data_quality":
            continue
        rows.append({"seen": cut, "group_type": a["group_type"], "group": a["group"], "indicator": a["indicator"],
                     "rule": a["rule"], "also": [o["rule"] for o in a["also"]], "severity": a["severity"],
                     "expected": a["expected"], "actual": a["actual"], "msg": a["what_happened"]})
pd.DataFrame(rows).to_json(sys.argv[1], orient="records", indent=1, force_ascii=False)
for r in rows: print(r["seen"], r["severity"], r["group_type"], r["group"], r["rule"], r["also"], "| exp", r["expected"], "| act", r["actual"])
