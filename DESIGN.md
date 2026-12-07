# StockPulse — Design Document

**Status:** v1, implemented (see the as-built notes in §4.1 and §4.3) · **Date:** 2026-12-07 · **Companion:** [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md)

StockPulse was built one feature at a time. This document takes stock of what exists, lists every gap found, and defines the target application that the implementation plan builds towards.

**Scope decisions (fixed for this design)**

| Topic | Decision |
|---|---|
| Audience | Owner plus a few friends. Multi-user accounts, no public SaaS hardening (billing, quotas). |
| Hosting | Free tier: backend on Render, frontend on Vercel. **Postgres** in production, SQLite for local development. |
| Market | India: NSE first, BSE as a quote fallback. Prices in INR, times in IST. |
| Trading | **Paper trading only**, with full rule parity with the imported day-trader skill, adapted to NSE. No broker orders. |
| IPO research | Kept. Consolidated into one data pipeline. Fictional seed data removed. ML and dataset tooling become admin-only. |

---

## 1. Product vision

> **An NSE-focused personal workspace to track what you own, find what to trade, plan trades with explicit risk, and research IPOs, with AI summaries as an aid rather than an oracle.**

The app is organized into four areas plus settings. Each area has a clear job:

| Area | Job to be done | Screens |
|---|---|---|
| **Home** | "What changed for me today?" | Dashboard (market pulse, portfolio summary, AI digest, today's alerts and open trades) |
| **Invest** | "Track my holdings and ideas" | Portfolio · Watchlist · Alerts & Notifications |
| **Trade** | "Find, plan, rehearse, and paper-execute intraday trades" | Scanner · Trade Planner (Desk) · Time Machine · Journal |
| **Research** | "Understand one stock or IPO deeply" | Stock Detail (chart, TA, AI, news) · Screener · IPO Research |
| **Settings** | "Configure me" | Profile · Risk settings · Notification preferences · Admin (admin role only) |

A **global symbol search** in the header opens Stock Detail from anywhere. Most cross-links go through it: Watchlist, Screener, Scanner and Portfolio rows all open Stock Detail.

---

## 2. Current-state inventory

### 2.1 Backend (FastAPI, SQLAlchemy, SQLite)

| Domain | Endpoints | Files | Notes |
|---|---|---|---|
| Auth | `POST /auth/register`, `POST /auth/login`, `GET /auth/me` | `routes/auth_routes.py`, `auth.py` | JWT HS256, 7-day tokens, no refresh or reset |
| Market data | `GET /stock/info/{s}`, `POST /stock/batch`, `GET /stock/chart/{s}`, `GET /news/{s}`, `GET /indexes` | `main.py` (inline), `services/stock_service.py`, `news_service.py` | Public; synchronous yfinance inside `async def` routes; `/stock/batch` fetches one symbol at a time |
| Portfolio / Watchlist / Alerts | 10 routes under `/user/*` | `routes/user_data_routes.py` | Alerts are only evaluated when `POST /user/alerts/check` is called |
| Digest | `POST /digest` | `main.py`, `services/ai_service.py` | Takes the portfolio from the request body instead of the saved holdings; processes holdings one after another |
| Screener | `GET /screener/ma-convergence` | `main.py`, `services/screener_service.py` | Downloads 200+ tickers in one blocking call; ignores its own `tolerance_pct` parameter |
| TA + AI | `GET /api/ta/analysis/{s}`, `GET /api/ta/cdp-status` | `routes/ta_routes.py`, `services/ta_service.py` | Public; `cdp-status` is a developer tool that only works locally |
| Trading (intraday, paper) | 13 routes under `/api/trading/*` | `routes/trading_routes.py` (299 lines), `services/india_trading_service.py` (393 lines) | Ported from the day-trader skill; see §3.5 |
| IPO research | 19 routes under `/api/ipo/*` | `routes/ipo_routes.py` (883 lines), `models_ipo.py`, 10+ services, `scoring/` (13 files), `momentum/` (8 files) | **No auth on any route**, including routes that sync data, train the dataset, or write files |
| Background | Paper-trade monitor every 300 s | `main.py:88-108` | The only background job |

In total: **56 live endpoints**, plus 3 dead ones in `routes/watchlist_routes.py`, which is never mounted.

### 2.2 Frontend (React 19, Vite 8, Tailwind 3)

| Page | Lines | Style | Notes |
|---|---|---|---|
| Dashboard | 177 | Original (CSS vars, `.card`) | The digest loads before the portfolio arrives, so the first load is often empty |
| Portfolio | 220 | Original | Calls to async add/update are not awaited, so errors are silent; hardcoded `POPULAR` list |
| Watchlist | 245 | Original | Errors only go to the console |
| Alerts | 205 | Original | Evaluates only while the page is open (5-min polling) |
| Screener | 266 | Original | Reasonable loading and error states |
| TradingViewHub | 497 | `slate-950` full-page | US tickers in the suggestions; shows CDP debug to users; no auth header |
| TradingDesk | 239 | Tailwind `white/[0.035]` | Lines up to 3,357 characters; the only local fetch wrapper; `setInterval` state shadows the global |
| IpoResearch | **2,381** | Purple/indigo | 34 `useState`s; dataset training and JSON view exposed to users |
| Login / Register | 90 / 90 | Original | Near copies; no password confirmation or reset |

Shared pieces:
- **Data access:** no API client. The base URL is redefined in 10 files with two different fallbacks; `axios` is installed but unused.
- **Charts:** three separate lightweight-charts implementations plus recharts plus TradingView embeds.
- **Navigation:** the Navbar is a flat row of 8 links with no mobile menu.

### 2.3 Repository

- About 30 backend files (IPO, trading, scoring, momentum, tests, config) are **untracked**, yet the committed state depends on them.
- `backend/stockpulse.db` is **tracked in git** and contains password hashes.
- The IPO dataset `IPO_2024_2025_2026_MODEL_TRAINING_DATASET_v5/` sits at the repo root, outside `backend/` and untracked, so deployments don't contain it.
- Stale folders: `huggingface_deployment/` (an old backend copy), 12 empty `hf_*` folders, `day-trader-skill-main/` and its `.zip`, `frontend/src/App.css`, unused assets.
- The README describes localStorage state and only 4 pages; it is out of date.

---

## 3. Gap analysis

Each gap has an ID. [IMPLEMENTATION_PLAN.md](IMPLEMENTATION_PLAN.md) maps every ID to a task.

### 3.1 Security (fix first)

| ID | Gap | Evidence |
|---|---|---|
| S1 | The production JWT-secret guard never fires: `main.py` checks `APP_ENV`, but `.env` and the deploy configs set `ENV`. Tokens are signed with `supersecret-dev-key`. | `main.py:67`, `auth.py:11` |
| S2 | All `/api/ipo/*` routes are unauthenticated, including `sync-universe`, `sync-live`, `dataset/train` (writes a CSV), `recalculate-score` and `analyze-active`. | `routes/ipo_routes.py` |
| S3 | `/stock/*`, `/news/*` and `/api/ta/*` are public, so anyone can use up the Gemini and yfinance quota. | `main.py`, `routes/ta_routes.py` |
| S4 | The Gemini API key is sent in the URL query string (`?key=`), so it can appear in logs. | `services/ai_service.py`, `ipo_sentiment_service.py` |
| S5 | `stockpulse.db` with user password hashes is committed. | git |
| S6 | No roles: anyone logged in can reach developer tooling. | `models.User` |
| S7 | Errors return `str(e)` to the client, leaking internals. | routes in general |
| S8 | `scripts/fetch_indexes.py` disables SSL verification. | script |

### 3.2 Architecture and reliability

| ID | Gap |
|---|---|
| A1 | Blocking yfinance, feedparser and screener calls inside `async def` routes stall the whole server (`/stock/*`, `/screener`, `/digest`, `/api/ta/analysis`, `/api/trading/analyze`). |
| A2 | Import-time side effects: `create_all`, hand-written `ALTER TABLE`, IPO seeding and **network syncs** run when `main.py` is imported, again on every reload and in every worker. One `try` wraps them all, so one failure skips the rest. |
| A3 | No migrations tool (hand-written `ALTER TABLE` at `main.py:21-41`); hardcoded relative SQLite path. |
| A4 | No scheduler. Alerts, IPO sync, sentiment refresh and square-off all depend on someone opening a page. |
| A5 | Caches are in-process dicts: `main._cache` has no size limit, and the screener and live-scan caches are lost on restart. |
| A6 | No config module: `os.getenv` calls are scattered; `.env.example` lists unused Supabase keys; the Dockerfile's port defaults disagree (8080 vs 7860). |
| A7 | Duplicated infrastructure: 3 Gemini REST clients, 2 Google News fetchers, 4 NIFTY-200 universe sources, 3 market-regime implementations, 2 ticker generators. |
| A8 | `ipo_routes.py` holds business logic: one 250-line list handler recomputes Buy % for every company on every request. |
| A9 | Unpinned requirements; `pytest` among production dependencies; `passlib` unused. |
| A10 | Mixed `logging` and `print`, no structured logs. |

### 3.3 Data

| ID | Gap |
|---|---|
| D1 | **Seven IPO data sources** with no single source of truth: the dataset CSV, a hardcoded SME list (`sme_ipo_universe_loader.py`, about 440 lines of data), a hardcoded upcoming list (`upcoming_ipos_sync.py`), the NSE/InvestorGain scrape, `scripts/populate_actual_rhp_data.py`, `momentum/benchmark_data.py`, and `sample_data/seed_companies.py` (**10 fictional companies seeded into the real table**). |
| D2 | Two scoring configs: `config/scoring.yaml` is used; the dataset's `scoring_config.yaml` is ignored and its key names have drifted. |
| D3 | The dataset lives outside `backend/`, so deploys don't have it, and `POST /dataset/train` overwrites source data in place. |
| D4 | Dead code: `routes/watchlist_routes.py`, `huggingface_deployment/`, `hf_*`, `App.css`, unused assets, `PortfolioContext.apiBase`. |

### 3.4 UX and frontend

| ID | Gap |
|---|---|
| U1 | Four visual styles; page widths vary from `max-w-3xl` to full-bleed; heavy inline styles. |
| U2 | No API client: auth headers built by hand, 401 does not log the user out, no caching or request deduplication, errors are inconsistent. |
| U3 | No mobile navigation; the Navbar crowds out below `md`; fixed chart heights. |
| U4 | Missing screens: Stock Detail, Settings/Profile, Notifications inbox, 404, forgot/reset password. |
| U5 | Overlapping screens: TradingViewHub, TradingDesk and Screener each have their own symbol search, chart and TA/AI. Two TA+AI endpoints exist. |
| U6 | No global symbol search; hardcoded symbol lists (some US tickers). |
| U7 | Developer tooling (CDP status, dataset train, JSON view) is visible to all users. |
| U8 | Silent failures: un-awaited async calls, console-only errors, a blank screen while auth loads. |
| U9 | Dashboard market-open check uses browser time, not IST; the "Live" pill is decorative. |
| U10 | PWA `theme_color` is white on a dark app. |
| U11 | Monolithic pages: `IpoResearch.jsx` (2,381 lines) and `TradingDesk.jsx` (very long lines). |

### 3.5 Trading compared with the day-trader skill

The skill is a US, long-only, 11-skill pipeline (scanner → news → entry → exit → timemachine → budget → risk → broker, plus alerts). StockPulse ported its core. The gaps:

| ID | Capability | Skill | StockPulse today | Status |
|---|---|---|---|---|
| T1 | Exchange calendar (holidays, special sessions) | NYSE 2026–27 | `weekday() < 5` only | **Missing** |
| T2 | Entry window (no entries before/after) | 09:45 / 15:30 ET | None; a breakout at 15:25 IST counts as actionable | **Missing** |
| T3 | Flat-by square-off | 15:55 ET, flatten ticket | Trades stay OPEN overnight; the backtest exits at the last close | **Missing** |
| T4 | Stop rules | or-mid (default), or-low, pct, **atr:K**, **price:X** | or_low (default), or_mid, percent | Partial |
| T5 | Minimum-risk guard (risk ≥ 0.05% of price) | Yes | Only `risk <= 0` | **Missing** |
| T6 | Stop rounded away from entry | Yes | Plain `round()`, which can round toward the entry | Partial |
| T7 | Level setup (user-given trigger price) | Yes | No | **Missing** |
| T8 | Volume confirmation gating the trigger | `--min-volume-x` | Reported at 1.0×, not gating | Partial |
| T9 | Wilder RSI | Yes | Simple rolling mean | Partial (wrong formula) |
| T10 | Bull-flag and oversold-bounce scans | Yes | No | **Missing** |
| T11 | Liquidity filter (minimum price and volume) | Yes | Sort only | **Missing** |
| T12 | ORB scan completeness (no missing bars, partial results labelled) | Yes | Error list only | Partial |
| T13 | **Monte Carlo time machine** (10k replays, time-of-day bootstrap, fan chart, close distribution) | Yes | No | **Missing** |
| T14 | Break-even verdict: win rate compared with 1/(1+R) | Yes | Raw win rate only | **Missing** |
| T15 | Position sizing: minimum of 4 limits, sized at a fresh price | Server | Frontend only, 2 limits | Partial |
| T16 | Risk gate: position %, cash buffer, blocked list, duplicates, minimum order, configurable minimum R:R, orders per day; exits never blocked | Yes | Per-trade, daily and count limits; R:R fixed at 1.0 | Partial |
| T17 | Daily loss defined as the sum of the full max loss of every entry today | Yes | Realized + open risk (different) | Partial |
| T18 | Alerts generated from a plan (stop, target, flat-by), % move, time, opening bell | Yes | No | **Missing** |
| T19 | News tags, de-duplication, MOVING ≥ 3%, filings | RSS + 8-K | Plain headline list | Partial |
| T20 | Journal analytics | Fill log | DB rows, no analytics | Partial |
| T21 | Watch one setup until it triggers | `entry.py watch` | 60 s full rescan | Partial |
| T22 | Plan lines on the chart (OR, entry, stop, target) | ASCII fan | Candles + VWAP only | **Missing** |
| T23 | Market regime gating new entries | — | Exists for IPO momentum only, three copies | StockPulse extra, unused |

Not ported on purpose: broker execution (paper only), SEC XBRL analyst and House PTR (US-only).

### 3.6 Testing and operations

| ID | Gap |
|---|---|
| Q1 | About 110 tests cover the scoring, financial, momentum and IPO engines; there are **no tests** for auth, user data, trading, TA, the screener or any HTTP route. |
| Q2 | `backend/test_screener.py` and `scripts/test_actual_data.py` are network scripts, not tests. |
| Q3 | No CI. |
| Q4 | `render.yaml` sets only `GEMINI_API_KEY`; missing `JWT_SECRET_KEY`, `APP_ENV`, `CORS_ALLOWED_ORIGINS` and `DATABASE_URL`. SQLite on Render's free tier is lost on every deploy. |

---

## 4. Target architecture

```mermaid
flowchart LR
  subgraph Browser["Frontend (Vercel, React + Vite PWA)"]
    Shell[App shell + SymbolSearch]
    Features[features/*: home, invest, trade, research, settings, admin]
    UI[ui/ design kit]
    API[lib/api.js + TanStack Query]
    Shell --> Features --> UI
    Features --> API
  end
  subgraph Server["Backend (Render, FastAPI modular monolith)"]
    Routers[domains/*/router.py]
    Services[domains/*/service.py]
    Core[core: config, security, cache, http, logging, errors]
    Market[market: data_provider, universe, calendar, regime]
    AI[ai: gemini_client]
    Jobs[APScheduler jobs]
    Routers --> Services --> Market
    Services --> AI
    Jobs --> Services
  end
  DB[(Postgres / SQLite dev)]
  YF[yfinance]
  NSE[NSE APIs / InvestorGain]
  RSS[Google News RSS]
  GEM[Gemini]
  API -- JWT --> Routers
  Services --> DB
  Market --> YF
  Services --> NSE
  Services --> RSS
  AI --> GEM
```

### 4.1 Backend layout

```
backend/
  app/
    main.py                # create_app(), lifespan: migrations check, scheduler start/stop
    core/                  # config.py (pydantic-settings), security.py (JWT, roles),
                           # cache.py (TTL + max size), http.py (timeouts/retries),
                           # errors.py (exception handlers), logging.py
    db/                    # session.py (DATABASE_URL), base.py; alembic/ at backend root
    market/                # data_provider.py  (yfinance wrapper; every call goes through run_in_threadpool)
                           # universe.py       (one NIFTY-50/100/200 + indexes source: data/indexes.json)
                           # calendar.py       (NSE holidays, session/special sessions, IST helpers)
                           # regime.py         (one regime: NIFTY 20/60d + India VIX)
                           # indicators.py     (Wilder RSI, ATR, EMA, VWAP, MAs; shared by TA, trading, screener)
    ai/gemini_client.py    # one client: header auth, model from config, timeout, fallback text
    news/service.py        # one RSS fetcher + tagging + dedupe
    domains/
      auth/  portfolio/  watchlist/  alerts/  notifications/  digest/
      screener/  research/ (stock detail, TA+AI)  trading/  ipo/  admin/
        router.py  service.py  schemas.py  models.py
    jobs/                  # scheduler.py + one module per job
  data/
    indexes.json
    ipo_dataset/           # moved from repo root (read-only source)
    ipo_curated/           # sme.json, upcoming.json (were hardcoded Python lists)
  alembic/
  tests/                   # unit/ + api/ (TestClient)
```

**Rules**
1. Routers only parse input, check auth and call services. They contain no business logic.
2. Every network or yfinance call goes through `market/data_provider` or `core/http`, with a timeout, a cache key and a threadpool.
3. Nothing runs at import time. Startup work goes in `lifespan`, and recurring work goes in `jobs/`.
4. The URL paths of existing endpoints are kept during migration. New endpoints go under `/api/v1/...`, and old paths stay as aliases until the frontend switches.

**As built (where it differs from the layout above):**
- **Models:** SQLAlchemy models stay in `backend/models.py` and `backend/models_ipo.py`. They aren't split per domain, because Alembic and the IPO engines import them from there.
- **IPO engines:** the scoring, buy, listing-day, sentiment and momentum engines and the dataset trainer stay in `backend/services/`. `app/domains/ipo/` holds the router, the read service and `ingest.py`, the single pipeline.
- **Domains:** trading is `rules.py` (pure rules), `setups.py`, `scanner.py`, `timemachine.py`, `journal.py`, `service.py` and `router.py`. Watchlist lives in `portfolio/`. Stock detail is `research/`, and the market pulse and search are in `market/`.
- **URLs:** existing families keep their paths: `/auth`, `/user/*`, `/api/trading/*`, `/api/ipo/*`, `/screener/*`, `/stock/*`. The new families are under `/api/v1/` (market, notifications, digest, research, admin).
- **Migrations** run with `python -m app.db.migrate`. On a fresh database it runs Alembic `upgrade head`; on a database created before Alembic it stamps the baseline. Render runs it in the start command, because pre-deploy is paid-only.
- **Tests:** `tests/test_trading_rules.py` holds the rule unit tests, `tests/test_api.py` the TestClient flows with frozen clocks, plus the existing IPO engine tests.

### 4.2 Scheduled jobs (APScheduler, in-process, single worker)

| Job | Schedule (IST) | Purpose |
|---|---|---|
| `evaluate_alerts` | Every 2 min, 09:15–15:30 on trading days | Evaluate all active alerts server-side and write `notifications` |
| `monitor_paper_trades` | Every 1 min during the session | Stop and target fills |
| `square_off` | 15:15 on trading days | Close all OPEN paper trades at market (flat-by, T3) |
| `ipo_live_sync` | 08:30 and 18:30 daily | NSE current/upcoming plus GMP; re-run Buy % for active IPOs |
| `ipo_sentiment_refresh` | Every 6 h | Refresh sentiment for active and upcoming IPOs |
| `warm_universe_cache` | 09:00 trading days | Prefetch daily bars for the scanner universe |

Free-tier note: Render free instances sleep. Either use a paid starter instance, or add an external cron ping (for example GitHub Actions `schedule` hitting `/healthz`) during market hours. Jobs must tolerate missed runs: square-off runs when the app next wakes if it was missed.

### 4.3 Frontend layout

```
frontend/src/
  lib/        api.js (base URL, auth, 401 → logout, ApiError), queryClient.js, format.js (INR, %, IST time)
  ui/         Button, Card, Badge, Stat, Table, Tabs, Modal, Drawer, PageHeader,
              EmptyState, ErrorState, Skeleton, Toast, SymbolSearch
  charts/     PriceChart.jsx (lightweight-charts: candles, volume, MA/EMA/VWAP, price lines for OR/entry/stop/target),
              FanChart.jsx, Histogram.jsx, AllocationPie.jsx (recharts)
  app/        AppShell.jsx (sidebar on desktop, drawer on mobile, header with search + notification bell), routes.jsx
  features/
    auth/ home/ portfolio/ watchlist/ alerts/ notifications/
    research/ (StockDetail, Screener) trade/ (Scanner, Planner, TimeMachine, Journal)
    ipo/ (List, Detail tabs, Momentum) settings/ admin/
```

- **Server state:** TanStack Query. **Client state:** `AuthContext` only (the user and the token). Remove `PortfolioContext`; its data becomes queries.
- **Design tokens** in `tailwind.config.js`: one dark theme with surface, card, border, accent, success (green), danger (red) and warn; fonts DM Sans for UI and JetBrains Mono for numbers. Pages use only `ui/` components, with no inline style objects.
- **Layout:** pages use one container width (`max-w-7xl`) and one `PageHeader`.

**As built:**
- **Charts:** they live in `src/components/`: `PriceChart.jsx`, and `SimCharts.jsx` with FanChart, Histogram and EquityCurve.
- **App shell:** the shell, `SymbolSearch`, `NotificationBell` and `MarketStatusPill` are also in `src/components/`. The routes are in `src/App.jsx`, lazy-loaded.
- **Auth:** auth state is in `lib/auth.jsx` and `lib/authContext.js`. Shared queries are in `lib/hooks.js`.
- **Kit:** the `ui/` kit is a single `ui/index.jsx`. It has no Toast: mutation results are shown inline next to the action.
- **Tests:** `src/test/pages.test.jsx` renders every route against real API responses captured in `src/test/fixtures.json`.

### 4.4 Data model changes

| Table | Change |
|---|---|
| `users` | `role` (`user` / `admin`), `display_name`, `created_at`, `last_login_at` |
| `price_alerts` → `alert_rules` | `alert_type` ∈ {price_above, price_below, pct_move, pnl_percent, time, opening_bell, plan_stop, plan_target, plan_flat_by}; `rearm`, `source` (`manual` / `plan:<trade_id>`), `note` |
| `notifications` (new) | `user_id`, `kind`, `title`, `body`, `symbol`, `link`, `read_at`, `created_at` |
| `trading_settings` | Add `max_position_pct` (75), `cash_buffer_pct` (10), `min_order_inr`, `max_order_inr`, `min_reward_risk` (1.0), `max_orders_per_day` (10), `no_entries_before` ("09:30"), `no_entries_after` ("15:00"), `flat_by` ("15:15"), `blocked_symbols` (JSON), `regime_gate` (bool), `min_volume_x` (1.0) |
| `paper_trades` | Add `setup` (orb / level / daily), `stop_rule` (adds atr, price), `atr_k`, `risk_inr`, `max_loss_inr`, `r_multiple`, `tm_verdict` (JSON snapshot), `notes`, `tags` |
| `market_holidays` (or a JSON file) | NSE holiday and special-session calendar per year |
| `ipo_*` | Unchanged schema. Add `source` and `is_sample` to `ipo_companies` so seed rows can be removed; add `buy_analysis_cached_at` |

---

## 5. Target feature specification

Acceptance criteria are written so they can be tested.

### 5.1 Home — Dashboard
- **Market pulse strip:** NIFTY 50, BANK NIFTY and India VIX, the market regime badge, and a market-status chip (open, closed or holiday) computed in **IST** from `market/calendar`.
- **Portfolio summary:** value, day P&L, total P&L, allocation pie.
- **AI digest:** the server reads the saved holdings (`GET /api/v1/digest`, no request body). The result is cached per user for 30 min and fetched concurrently. *AC:* the first load after login shows the digest without a manual refresh.
- **Today panel:** triggered alerts (unread notifications), open paper trades with live R, and upcoming IPO dates.

### 5.2 Invest
- **Portfolio:** CRUD with symbol search (no hardcoded list); per-holding P&L; click a row to open Stock Detail. *AC:* failed saves show a toast and keep the form open.
- **Watchlist:** CRUD, a note per item, live prices from one batched request, sortable.
- **Alerts and Notifications:** create alerts for any symbol (not only holdings). The server evaluates them (job `evaluate_alerts`). A bell icon in the header shows the unread count, and an inbox page lets you mark items read. Optional Web Push through the PWA service worker. *AC:* an alert fires and appears in the inbox while no browser tab is open.

### 5.3 Trade (NSE intraday, paper)

Pipeline (Indian adaptation of the skill):

```mermaid
flowchart LR
  A[Scanner] --> B[Setup: ORB / Level / Daily]
  B --> C[Plan: stop rule + R target]
  C --> D[Time Machine: MC + history + verdict]
  D --> E[Size: min of 4 limits]
  E --> F[Risk gate: PASS/BLOCK]
  F --> G[Approve → paper fill]
  G --> H[Monitor + plan alerts]
  H --> I[Square-off 15:15]
  I --> J[Journal + analytics]
```

**Session constants (IST).** NSE runs 09:15–15:30.
- Default opening range (OR): 15 min, ending 09:30.
- `no_entries_before` 09:30 and `no_entries_after` 15:00. The skill blocks entries in the last 30 minutes, and this mirrors that.
- `flat_by` 15:15: square off before brokers' automatic intraday (MIS) square-off at about 15:20.
- Special sessions (for example Muhurat trading) and holidays come from `market/calendar`.

**Scanner.** Universe from `market/universe` (NIFTY 200 by default, selectable index). Liquidity filter: price ≥ ₹50 and 20-day average traded value ≥ ₹5 cr (configurable).
- **Daily setups:** `breakout_20d`, `bull_flag` (≥10% rise over the 10 sessions before the last 5, with the last 5 closes inside a 5% range), `reclaim_ma20` (strict `<` on the previous close), `oversold` (**Wilder** RSI14 < 30), `oversold_bounce`.
- **Intraday:** ORB, two stages (screen on latest closes, then confirm on full bars, most liquid first). A chart is used only if every bar is present; otherwise the result is marked **PARTIAL**. The scanner refuses to run before 09:35 or after `no_entries_after`, and on holidays.
- The existing VWAP/EMA9 live score is kept as a ranking signal.

**Setup.**
- ORB trigger: the first *completed* bar that *closes* above the OR high, inside the entry window. Only one trigger per day.
- Level setup: the user enters the trigger price.
- Optional volume gate: trigger-bar volume ≥ `min_volume_x` × the average volume of the OR bars.
- States: `NOT_OPEN`, `OR_FORMING`, `WAITING` (with the distance to the level in ₹ and %), `TRIGGERED`, `EXPIRED`, `CLOSED`.
- "Watch" mode polls a single setup every minute and creates a notification when it triggers.

**Plan.**
- Stop rules: `or_mid` (new default, matching the skill), `or_low`, `pct:X`, `atr:K` (ATR14 of the session up to the entry bar), `price:X`. The stop is rounded **down** to the ₹0.05 tick.
- Target = entry + R × risk, 2R by default, rounded to the tick.
- The plan is refused when:
  - the stop is ≥ the entry;
  - the target is ≤ the entry;
  - the risk is < 0.05% of the price;
  - it is a short;
  - the entry is after `flat_by`.

**Time Machine** (new screen, also embedded in the Planner).
- **Monte Carlo:**
  - The pool is full sessions only (75 five-minute bars for NSE) from the last 60 days.
  - Each bar is stored as O/H/L/C relative to the previous close.
  - Each replay samples the same time of day ±2 bars and scales it to the current price.
  - 10,000 replays with seed 19. When a bar touches both the stop and the target, the stop counts.
- **Output:**
  - target-first, stop-first, neither and green-close percentages;
  - the median close and its 5–95 range;
  - average R;
  - a fan chart and a histogram.
- **History:** the same rule replayed on every past session (this replaces the current `/backtest`, now with the flat-by exit and partial sessions excluded).
- **Verdict:** the break-even win rate is 1/(1+R).
  - Win rate within ±5 points of break-even: "coin flip".
  - 5–15 points away: "leans" (for or against).
  - ≥ 15 points away: "strongly".
  - If more than 40% of replays hit neither stop nor target, the verdict adds a "mostly neither" note.

**Size** (server, `POST /api/v1/trading/size`). Shares = floor of the minimum of:
1. max loss per trade ÷ risk per share;
2. equity × `max_position_pct` ÷ entry;
3. `max_order_inr` ÷ entry;
4. (equity − cash buffer − open notional) ÷ entry.

Sizing uses the **higher** of the plan entry and a fresh quote less than 15 minutes old. Zero shares, an order below the minimum, or an R:R below the minimum is refused with a reason.

**Risk gate** (server, run on create and again on approve). It returns PASS or BLOCK with a list of reasons and a fingerprint. Checks:
- format, long only, blocked list, min/max order, position %, cash buffer;
- stop required, max loss per trade, minimum R:R;
- **daily loss** = the sum of max-at-stop for every entry today plus this one, compared with `max_daily_loss_inr`;
- trades per day, orders per day, entry window and holiday, duplicate open position in the same symbol;
- optional regime gate (block new entries when the regime is STRESSED).

Exits and square-offs are never blocked. Approving checks the stored fingerprint again, so a stale plan cannot be filled.

**Monitor and alerts.** Approving a trade automatically creates `plan_stop`, `plan_target` and `plan_flat_by` alert rules. The monitor job fills at the stop (or worse, on a gap) or at the target. Square-off at `flat_by` closes everything still open, with exit reason `FLAT_BY`.

**Journal** (new screen).
- Trade list with setup, R multiple, exit reason, notes and tags.
- Analytics: win rate, average R, expectancy, profit factor, max drawdown, an equity curve, and breakdowns by setup, by stop rule and by hour.
- CSV export.

**News on the Planner.** Headlines are de-duplicated and tagged (results, order win, block deal, SEBI/legal, rating, M&A). A **MOVING** badge appears when |change| ≥ 3%. NSE/BSE corporate-announcement feeds are a stretch goal.

### 5.4 Research
- **Stock Detail** `/stock/:symbol` replaces TradingViewHub and the analysis panel of the desk.
  - Header: quote and 52-week range.
  - `PriceChart` with indicator toggles. The TradingView embed stays as an optional tab.
  - TA panel: RSI (Wilder), MACD, Bollinger, pivots, confluence, regime.
  - AI technical digest (cached).
  - News.
  - "Add to watchlist / portfolio / alert / plan trade" actions.
- **Screener:** MA convergence (with the `tolerance_pct` parameter honoured) plus the daily setups from the scanner. The job runs in a threadpool and its result is cached for 15 min per parameter set. Rows link to Stock Detail.
- **IPO Research:**
  - List with filters (segment, phase, sector, status, sort) and the cached Buy %.
  - Detail page with tabs: Overview & listing-day decision, Buy sentiment, Scores, Financials, IPO details, Backtest.
  - A **Momentum** tab (Engine B, active cohort).
  - Dataset browser, training and JSON views move to **Admin**.

### 5.5 Settings and Admin
- **Profile:** display name, change password.
- **Risk settings:** every `trading_settings` field, with the defaults shown and an explanation for each.
- **Notification preferences:** in-app, and web push on or off.
- **Admin** (role `admin`):
  - IPO sync (universe and live), analyze-active, recalculate scores;
  - dataset summary and training, with output written to `data/ipo_dataset/derived/` and never over the source files;
  - scoring config viewer;
  - job status (last run and result for each job);
  - CDP status (development only).

---

## 6. IPO module design

```mermaid
flowchart TB
  CSV["data/ipo_dataset (Mainboard 211, read-only)"] --> ING[ipo/ingest.py]
  CUR[data/ipo_curated/sme.json, upcoming.json] --> ING
  LIVE[NSE current/upcoming + InvestorGain GMP] --> ING
  ING --> DB[(ipo_* tables)]
  DB --> A[Engine A: scoring/ + financial_engine]
  DB --> B[Engine B: momentum/]
  A --> BUY[ipo_buy_engine → cached Buy %]
  SENT["ipo_sentiment (uses news/service + ai/gemini_client)"] --> BUY
  BUY --> DB
```

- **One ingestion service** (`domains/ipo/ingest.py`) upserts all sources by a single `generate_ticker` rule. It replaces `ipo_universe_loader`, `sme_ipo_universe_loader`, `upcoming_ipos_sync` and the merge logic in `live_ipo_collector`; the collector stays as a fetcher only.
- The hardcoded Python lists move to `data/ipo_curated/*.json`, which can be updated without a code change.
- `sample_data/seed_companies.py` is removed from startup. A migration deletes those rows: they are identified by their names in the seed file and marked `is_sample` first.
- `scripts/populate_actual_rhp_data.py` becomes a one-time data import into `data/ipo_curated/rhp_facts.json`.
- `momentum/benchmark_data.py` stays as a fixture for tests and the benchmark only.
- There is one scoring config, `config/scoring.yaml`. The dataset's `scoring_config.yaml` is documented as historical.
- Buy % is computed in jobs and on demand and stored with `buy_analysis_cached_at`. The list endpoint reads it and never recomputes.
- Market regime comes from `market/regime` (one implementation for IPO momentum, trading and the dashboard).

---

## 7. Non-functional requirements

| Area | Requirement |
|---|---|
| Security | Production refuses to start without `JWT_SECRET_KEY`; every non-auth endpoint requires a logged-in user and admin endpoints require the admin role; Gemini key in the `x-goog-api-key` header; generic error messages to clients; CORS from config; simple rate limits per user on AI and screener endpoints. |
| Performance | No blocking I/O on the event loop; quote fan-out runs concurrently with at most 8 at a time; p95 < 1.5 s for cached pages; the screener runs in the background with progress. |
| Reliability | Network calls have timeouts (5–15 s) and one retry; jobs log their outcome and keep running after failures; the app starts with no network access. |
| Observability | Structured logging (JSON in production), a request-ID middleware, `/healthz` and `/readyz`, and a job status table. |
| Data | Alembic migrations; `DATABASE_URL` from env; Postgres on Render; no `.db` in git; source datasets read-only. |
| Testing | Unit tests for every trading rule (fixtures adapted from the skill), API tests with TestClient for every domain, frontend smoke tests (Vitest + Testing Library); CI on every push. |
| Accessibility and mobile | Every screen usable at 375 px; tables collapse to cards; focus states; red/green always paired with ▲/▼ or text. |
| Disclaimers | Trading and IPO screens state that this is paper trading and educational analysis, not investment advice. |

---

## 8. Out of scope (this version)

Real broker orders (Zerodha Kite and others), options and F&O, short selling, WhatsApp/SMS digests, Hindi localization, multi-currency, and SEC/US-specific analysis. These are recorded as future ideas in the README.
