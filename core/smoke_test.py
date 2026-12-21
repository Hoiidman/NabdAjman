"""Main-path checks against the supplied kit; run after python -m core.sync."""
import json
import os

import numpy as np

from core import analytics, alerts, episodes, exporter, responses, store, sync


def main():
    assert not store.get_catalog().empty
    kpis = analytics.get_kpis()
    assert kpis["active_licences"]["value"] == 41316
    assert kpis["new_businesses"]["value"] == 7662  # DED only, no free zone
    simulation = analytics.simulate_renewal(1)
    assert 360 <= simulation["businesses_retained"] <= 380
    print("KPIs and renewal simulation OK", flush=True)
    assert not {"new_reg_fz", "virtual_office_share", "new_reg_mainland"} & set(store.get_catalog()["id"])
    assert "zone" not in ",".join(store.get_catalog()["group_types"])
    frame = analytics.get_forecast("new_reg_total")
    assert set(frame["scenario"]) == {"A", "B", "C", "custom"}
    assert np.isfinite(frame[["mean", "lo", "hi"]]).all().all()
    assert (frame["lo"] <= frame["mean"]).all() and (frame["mean"] <= frame["hi"]).all()
    print("new_reg_total", len(frame), "forecast rows OK, no free zone data", flush=True)
    assert len(alerts.get_alerts()) >= 3
    ep = episodes.match()
    assert len(ep["matches"]) == 3 and len(ep["path"]) == 12 and np.isfinite(ep["path"]["mean"]).all()
    assert isinstance(responses.ledger(), list)
    print("Past-episode matching and response ledger OK", flush=True)
    payload = json.loads(exporter.export(["new_reg_total"]))
    assert payload["rows"]
    assert sync.run_sync()["changed"] == []
    print("Alerts, export and unchanged sync OK", flush=True)
    os.environ["API_KEYS"] = "smoke-read-key"
    os.environ["ADMIN_API_KEYS"] = "smoke-admin-key"
    from fastapi.testclient import TestClient
    from api.main import app
    with TestClient(app) as client:
        assert client.get("/docs").status_code == 200
        assert client.get("/v1/health").status_code == 401
        headers = {"X-API-Key": "smoke-read-key"}
        assert client.get("/v1/indicators/data?ids=active_licences", headers=headers).status_code == 200
        assert client.post("/v1/sync", headers=headers).status_code == 403
        assert client.post("/v1/simulate/renewal", headers=headers, json={"delta_pts": 1}).status_code == 200
        assert client.get("/v1/episodes", headers=headers).status_code == 200
        assert client.get("/v1/responses", headers=headers).status_code == 200
        assert client.post("/v1/responses", headers=headers, json={}).status_code == 403
    print("API docs, authentication and main endpoints OK", flush=True)


if __name__ == "__main__":
    main()
