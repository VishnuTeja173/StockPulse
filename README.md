# StockPulse

A personal workspace for investing and paper-trading on the NSE, for one person and a few friends.

| Area | What it does |
|---|---|
| **Home** | Market pulse, regime, and an AI portfolio digest |
| **Invest** | Portfolio with live P&L, watchlist with notes, and alerts (price, percent move, time, plan stop/target/flat-by), evaluated on the server every 2 minutes |
| **Trade** (paper only) | Practice account (₹1,00,000 virtual money: market/limit/stop-loss orders, brackets, AMO, real charges, P&L), AI trading agent, Scanner (live, ORB, daily), Planner, Monte Carlo Time Machine, and Journal |
| **Research** | Stock detail (chart, technicals, news, AI take), MA-convergence screener, IPO research with a daily outlook (odds from comparable past IPOs), and listing momentum |
| **Inbox** | Notifications, plus optional Web Push through the installable PWA |
| **Admin** | Background jobs, IPO data pipeline and model tooling, users |

**AI trading agent:** a morning brief at 09:20, then every 15 minutes (09:30–14:45) it takes the scanner's best candidates, builds a dossier per stock (5-minute and 15-minute trend, opening range, VWAP, swing levels, pivots, candles, volume, daily structure, news) and asks Claude for long ideas with entry, stop, two targets, the reasoning and an order plan. Every price is checked against the dossier and replayed in the Time Machine before it is posted. Each idea is then tracked every 2 minutes (entry, target 1, target 2, stop, expiry, 15:15) with a notification at each step, and the track record shows whether the stated confidence holds up. Without an Anthropic key it posts rule-based opening-range ideas instead. It learns from its losses: every trade stores its entry context, each loss gets a post-mortem after the close, and lessons (such as "no longs while NIFTY is below its VWAP") are re-scored on 60 days of trades. Enforced lessons block ideas or make the desk stand aside; blocked ideas are tracked as shadows so a lesson that starts costing winners is retired. `python backend/scripts/agent_backtest.py [--no-lessons]` replays the desk on the last 60 days of real 5-minute bars.

**IPO outlook:** for every open, upcoming and listing IPO, the odds from the most similar past NSE IPOs (segment, subscription by category, size, market mood) from `backend/data/ipo_history/nse_ipo_outcomes.csv`, plus a verdict, a confidence and a plan. Rebuild or extend the history with `python scripts/build_ipo_history.py`; a weekly job adds new listings.

**Planner:** stop and target rules, 4-limit sizing and a risk gate.

**Time Machine:** replays a plan 10,000 times, seeded.

**Journal:** win rate, expectancy and an equity curve.

The trading engine is an Indian adaptation of the *day-trader* skill:
- NSE calendar, 09:15–15:30 IST session, entry window from 09:30 to 15:00
- 0.05 tick size, square-off at 15:15
- Wilder RSI and an ATR stop

New here? Read the illustrated user guide: **[PDF](docs/user-guide/StockPulse-User-Guide.pdf)** or [on GitHub](docs/user-guide/README.md). Rebuild the PDF after editing the guide with `python docs/user-guide/build/build_pdf.py` (run `npm install` in that folder once).

See [DESIGN.md](DESIGN.md) for the architecture and rules, and [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md) for how it got here.

> Research and paper trading only. Market data comes from Yahoo Finance and may be delayed. Nothing here is investment advice.

## Layout

```
backend/   FastAPI app (Python 3.12)
  app/core       config, logging, errors, cache, security
  app/db         SQLAlchemy session + Alembic migrations (python -m app.db.migrate)
  app/market     data provider, NSE calendar, universe, indicators, regime
  app/ai         one Gemini client
  app/jobs       APScheduler jobs (alerts, paper-trade monitor, 15:15 square-off, IPO sync)
  app/domains    auth, market, portfolio, alerts, notifications, digest, screener,
                 research, trading, ipo, admin   (router + service per domain)
  services/      IPO scoring/buy/momentum engines
  data/          IPO dataset and curated data files
  tests/         pytest (trading rules, API, IPO engines)
frontend/  React 19 + Vite + Tailwind + TanStack Query (PWA)
  src/lib        API client, auth, formatters, hooks
  src/ui         design-system components
  src/components app shell, charts, search, notification bell
  src/features   one folder per area (home, invest, trade, research, ipo, settings, admin)
  src/test       Vitest page smoke tests on captured API payloads
```

## Run locally

Prerequisites: Python 3.12 and Node 20 or later.

```bash
# backend
cd backend
python -m venv .venv && source .venv/bin/activate    # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env                                  # optional: add GEMINI_API_KEY
python -m app.db.migrate                              # creates/updates backend/stockpulse.db
uvicorn main:app --reload --port 8000

# frontend (new terminal)
cd frontend
npm install
npm run dev                                            # http://localhost:5173
```

On Windows, `start-stockpulse.bat` starts both servers.

**Make yourself admin.** Register in the UI, then run:

```bash
cd backend && python scripts/make_admin.py you@example.com     # --revoke to undo
```

**NSE holiday calendar.** The bundled `backend/data/nse_calendar.json` is a fallback. At startup and daily at 07:00 IST, the app pulls the official list from NSE's holiday API, which overrides the bundled dates. Admin shows each year as `official`, `tentative` (published estimates, such as 2027 until NSE's circular) or `missing`. Muhurat-session timings aren't in the API: set them in the JSON when NSE announces them.

On the first start, the IPO universe loads automatically if its table is empty (`BOOTSTRAP_IPO_DATA`). After that it refreshes at 08:30 and 18:30 IST. You can also refresh it from Admin → IPO data.

## Configuration (`backend/.env`)

| Variable | Default | Notes |
|---|---|---|
| `APP_ENV` | `development` | `production` makes `JWT_SECRET_KEY` required and turns off dev tools |
| `JWT_SECRET_KEY` | dev key | Generate one with `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `JWT_TTL_MINUTES` | `10080` | 7 days |
| `DATABASE_URL` | SQLite file | Postgres URL in production |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | empty, `gemini-flash-latest` | AI digests and IPO sentiment. Without a key, the app falls back to rule-based text |
| `ANTHROPIC_API_KEY` | empty | The trading agent and IPO outlook (Claude). Without it they fall back to rule-based ideas and verdicts |
| `AGENT_MODEL` | `claude-opus-5-5` | `claude-sonnet-5-5` costs about half |
| `AGENT_DAILY_CALL_CAP` | `30` | Maximum Claude calls per day (reviews + brief + IPO outlook); the cost guard |
| `AGENT_REVIEW_MINUTES` | `15` | How often the agent reviews new candidates during market hours |
| `AGENT_ENABLED` | `true` | `false` turns the AI off without removing the key |
| `CORS_ALLOWED_ORIGINS` | localhost:5173 | Comma-separated frontend origins |
| `SCHEDULER_ENABLED` | `true` | Background jobs |
| `BOOTSTRAP_IPO_DATA` | `true` | Loads the IPO universe on first start |
| `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`, `VAPID_SUBJECT` | empty | Web Push. Generate a key pair with `npx web-push generate-vapid-keys` |
| `LOG_LEVEL` | `INFO` | |

Frontend: `VITE_API_URL` is the backend URL. It defaults to `http://127.0.0.1:8000`.

## Tests

```bash
cd backend  && ruff check . && python -m pytest -q
cd frontend && npx eslint src && npm test && npm run build
```

GitHub Actions runs the same checks on every push and pull request (`.github/workflows/ci.yml`).

## Deploy (free tier)

**Backend on Render.** Create a new **Blueprint** from this repo. [`render.yaml`](render.yaml) provisions:
- a free Postgres database;
- the API service, which runs migrations on start and has a health check on `/healthz`;
- a generated `JWT_SECRET_KEY`.

Then set these values in the dashboard:
- `CORS_ALLOWED_ORIGINS`: your Vercel URL.
- `GEMINI_API_KEY`: optional.
- The VAPID keys: optional.

The repo also includes a `backend/Dockerfile` for any container host.

**Backend on a Hugging Face Space (current production).** `.github/workflows/deploy-hf.yml` pushes `backend/` to the Space on every push to `main` that touches `backend/`. The Space builds `backend/Dockerfile` on port 8000. One-time setup in GitHub (Settings → Secrets and variables → Actions):
- the secret `HF_TOKEN`: a Hugging Face token with write access;
- the variable `HF_SPACE`: for example `vishnu0423/stockpulse-api`.

In the Space's **Settings → Variables and secrets**, set:
- `APP_ENV=production`;
- `JWT_SECRET_KEY`;
- `CORS_ALLOWED_ORIGINS`: the Vercel URL;
- `DATABASE_URL`: a Postgres URL such as Neon. A Space's disk is wiped on restart, so SQLite loses users and trades.
- optionally `GEMINI_API_KEY` and the VAPID keys;
- `ANTHROPIC_API_KEY` for the trading agent and IPO outlook (create one at console.anthropic.com → API keys), and optionally `AGENT_MODEL`, `AGENT_DAILY_CALL_CAP`.

**Frontend on Vercel.** Import the repo with the root directory set to `frontend`, and set `VITE_API_URL` to the Render URL. `vercel.json` handles the SPA rewrites.

**Keep it awake.** Render's free instance sleeps after 15 minutes without traffic, and the scheduler sleeps with it. Set the repository variable `API_URL` (GitHub → Settings → Secrets and variables → Actions → Variables) to the Render URL. `.github/workflows/keepalive.yml` then pings `/healthz` every 10 minutes during NSE hours, Monday to Friday. If the instance does sleep, the app squares off any paper positions left open past 15:15 when it wakes up.

**Keep your data.** Render's free Postgres expires after 30 days. For a database that lasts, create a free Postgres on Neon or Supabase and set `DATABASE_URL` to its connection string (with `?sslmode=require`) instead of the Blueprint's database.

**Secrets.** Always set `JWT_SECRET_KEY` (the Blueprint generates one). If it's missing on a cloud host, the API signs logins with a random key that changes on every restart, so everyone gets logged out, and it logs a warning. The same goes for a SQLite `DATABASE_URL` on a host: data is lost on restart.
