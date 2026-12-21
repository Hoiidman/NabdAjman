# Engine and API quick start

```sh
python -m pip install -r requirements.txt
python -m core.sync
python -m core.smoke_test
uvicorn api.main:app
```

Set `RASED_USE_MOCKS=0` for Streamlit. Set comma-separated `API_KEYS` and separate
`ADMIN_API_KEYS` in `.env`. Missing keys deny access; `/docs` remains public.
The scheduler is opt-in (`RASED_ENABLE_SCHEDULER=1`); run one API worker when enabled.
Default interval is 30 minutes; `RASED_DEMO_SYNC=1` changes it to one minute.
Only configured sources are read. Ajman portal ingestion is disabled until an
official endpoint, aggregate mapping and permission are confirmed.

`GET /v1/indicators/data?ids=new_reg_total&from=2025-01&to=2026-06`
requires `X-API-Key`. `group` selects the group type (licence_type, area, activity).
`POST /v1/sync` requires an admin key. Context reads are offline; optional network
refresh is explicit via `core.context.refresh_context(period, include_news=True)`.

Response ledger and past episodes:

- `GET /v1/responses` lists recorded DED responses with their measured effect,
  verdict and likely range, plus a summary by action type.
- `POST /v1/responses` (admin key) records a response: `action`, `group_type`
  (total, licence_type, activity, area), `group`, `start`, optional `end`, `owner`,
  `note` and `alert_id`. The comparison baseline is frozen when it is recorded.
- `GET /v1/episodes` returns the three closest past six-month stretches and the
  12-month path that followed them.

## Coverage and interpretation

- Scope is DED-licensed businesses only (outside free zones). No free zone data is
  loaded, shown or forecast.
- Monthly observations end June 2026. Forecasts begin July 2026.
- Annual KPI issuance counts use the organiser annual file, which has different
  coverage from the monthly open-data register. Never present modelled values
  as actuals.
- The activity signal reuses the kit's log-log estimation, labelled as a licence
  signal, never as measured GDP or FDI. Renewal exposure is derived from the annual
  stock-flow balance; +1 point retains about 367 businesses.
- Forecasts reuse the supplied SARIMAX functions. Scenarios are not validated
  causal estimates.
- Alerts use historical year-on-year percentiles, seasonal-naive residual bands,
  six-month share shifts, and three-year renewal means. No invented news or events.
- Cells with counts below five are excluded. Comparisons require complete matched
  half-years after suppression; missing data is never silently replaced with zero.

The portal connector, webhook delivery, verified event studies and external-source
live verification remain roadmap items. `core/ai.py` and the UI remain Agent B-owned.
