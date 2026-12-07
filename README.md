# Macro Economic Data Tracker

A personal macro dashboard that pulls live data from FRED and Yahoo Finance and turns it into:

- **Predicted Fed action** (cut / hold / hike), from ten job-market, inflation and activity indicators each scored -1, 0 or +1
- **Market regime quadrant** (A–D), from the fed funds rate and the Fed balance sheet trend, with a suggested equity allocation
- **Market health checks**: VIX fear gauge, high-yield credit spreads, and an inflation barrier to rate cuts

Thresholds and quadrant rules are rough estimates for visualization, not investment advice.

## Run it locally

You need a free FRED API key: https://fredaccount.stlouisfed.org/apikeys

```bash
cp .env.example .env   # then put your key in .env
```

**With Docker** (nothing else to install):

```bash
docker compose up --build
```

**Without Docker** (needs Python 3.10+ and Node 20+):

```bash
./run.sh
```

Either way, open http://localhost:8000. The API docs are at http://localhost:8000/docs.

### Frontend development

Run the API and the Vite dev server side by side. Vite forwards `/api` to port 8000.

```bash
.venv/bin/uvicorn main:app --reload        # terminal 1
cd frontend && npm run dev                 # terminal 2, open http://localhost:5173
```

## Host it online (Render, free)

The repo includes a `render.yaml` Blueprint that deploys the same Docker image as a free Render web service.

1. Sign in at https://render.com with GitHub and allow access to this repo.
2. **New > Blueprint**, pick this repo, and click **Apply**.
3. When Render asks for `FRED_API_KEY`, paste your key there. It is stored as a Render secret, never in git or the browser. To change it later: service > **Environment**.
4. Open the `https://macro-economic-tracker-xxxx.onrender.com` URL Render gives you. `/api/health` should show `"fred_key_configured": true`.

Every push to `main` redeploys automatically. Free services sleep after 15 minutes without visits, so the first load after a quiet spell takes about a minute.

## How it works

- `main.py`: FastAPI app. Fetches FRED series (cached in memory for `CACHE_TTL_SECONDS`, default 1 hour), scores the indicators, and serves the built frontend from `frontend/dist`.
- `frontend/`: React + Vite + Tailwind single-page app.
- `data_sources.py`: free, automatic sources for consensus forecasts and PMIs (no keys needed).

### Where consensus and PMI numbers come from

| Data | Source | Notes |
| --- | --- | --- |
| Consensus forecasts | ForexFactory weekly feed (`ff_calendar_thisweek.json`) | Only covers the current week, so every pull is saved to `data/ff_history.json`. The dashboard shows the forecast for the next upcoming release, else the latest one seen. |
| ISM Manufacturing / Services PMI | ISM Report On Business pages on ismworld.org | Headline and prior month parsed from the public monthly release. The site sometimes shows anonymous visitors a bot check; we don't try to get past it, we fall back to the last stored value or the ForexFactory print and try again on the next refresh. |
| Chicago PMI | ForexFactory feed "previous" value | The publisher (MNI) has no free feed, so the latest print shows up in the feed during release week and is kept in history. It can lag about a month; type the number in to override. |
| Regional Fed manufacturing composite | FRED: Philadelphia, Empire State and Dallas Fed surveys | Context only (not scored). Average of the three general-activity diffusion indexes; above 0 means expanding. |

Each source fails independently: the dashboard still renders, shows what it used, and lists any source that failed.
Manual entries are optional overrides saved in your browser (localStorage); clear a box to go back to the automatic value.
Automatic sources are cached in memory for `AUTO_CACHE_TTL_SECONDS` (default: `CACHE_TTL_SECONDS`, 1 hour). **Refresh data** re-downloads them.

Tests for the parsers: `.venv/bin/python tests/test_data_sources.py`

### API

| Endpoint | What it does |
| --- | --- |
| `GET /api/dashboard` | Evaluated dashboard with no manual inputs |
| `POST /api/dashboard` | Same, with `{pmi, previous_pmi, expected_values}` in the body |
| `GET /api/raw-data` | Latest raw FRED series and VIX |
| `GET /api/auto-data?refresh=true` | Automatic PMI readings, consensus forecasts and source errors |
| `GET /api/fetch-consensus` | Consensus forecasts only (kept for compatibility) |
| `GET /api/health` | Health check |
