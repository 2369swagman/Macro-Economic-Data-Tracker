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
- ISM Manufacturing, ISM Services and Chicago PMI aren't free on FRED, so you type them in. Those values and the consensus estimates are saved in your browser (localStorage) and sent with each dashboard request, so the server keeps no state.
- **Sync Expected** pulls this week's consensus forecasts from the ForexFactory calendar.

### API

| Endpoint | What it does |
| --- | --- |
| `GET /api/dashboard` | Evaluated dashboard with no manual inputs |
| `POST /api/dashboard` | Same, with `{pmi, previous_pmi, expected_values}` in the body |
| `GET /api/raw-data` | Latest raw FRED series and VIX |
| `GET /api/fetch-consensus` | This week's consensus forecasts |
| `GET /api/health` | Health check |
