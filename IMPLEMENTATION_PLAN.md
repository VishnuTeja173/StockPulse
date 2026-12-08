# StockPulse — Implementation Plan

**Companion to:** [DESIGN.md](DESIGN.md) · **Date:** 2026-12-07

Nine phases. **Each phase leaves the app deployable and working.** Gap IDs (S1, A2, T13, …) refer to DESIGN.md §3. Effort: **S** ≤ ½ day, **M** 1–2 days, **L** 3–5 days.

```mermaid
flowchart LR
  P0[P0 Stabilize & secure] --> P1[P1 Backend foundation]
  P1 --> P2[P2 Backend restructure]
  P0 --> P3[P3 Frontend foundation]
  P2 --> P4[P4 Frontend migration]
  P3 --> P4
  P2 --> P5[P5 Trading parity]
  P4 --> P5
  P2 --> P6[P6 Alerts & notifications]
  P2 --> P7[P7 IPO consolidation]
  P5 --> P8[P8 Quality & deploy]
  P6 --> P8
  P7 --> P8
```

Suggested order for one developer: P0 → P1 → P3 → P2 → P4 → P5 → P6 → P7 → P8. P6 and P7 can be swapped.

## Status (2026-12-07): all phases implemented on `refactor/consolidation`

| Phase | Status | Notes and deviations |
|---|---|---|
| P0 | ✅ | DB untracked. Dataset moved to `backend/data/ipo_dataset/`. Old material archived to the gitignored `_archive/`. `fly.toml` removed. `scripts/make_admin.py <email>`. |
| P1 | ✅ | Config, Alembic (0001 baseline, 0002 removes sample IPOs), lifespan, APScheduler with `job_runs`, data provider in a threadpool, one Gemini client, one news fetcher, one universe, error shape `{detail, code, request_id}`, `/healthz` and `/readyz`. |
| P2 | ✅ | `app/domains/*`. Models stay in `models.py`/`models_ipo.py` and the IPO engines stay in `services/` (see DESIGN §4.1, as built). |
| P3 | ✅ | `lib/api.js`, TanStack Query, `ui/` kit, AppShell (grouped sidebar plus drawer; no bottom bar), PriceChart, SymbolSearch, PWA colours. |
| P4 | ✅ | Every page rewritten under `src/features/`. Old pages, contexts and components deleted. Legacy URLs redirect. |
| P5 | ✅ | Full rule set with 38 unit tests. The time machine runs about 0.6 s on 60 days of live data. Sessions need full bars only through flat-by; up to 3 interior gaps are filled, because Yahoo routinely drops late bars. |
| P6 | ✅ | Server-side alert evaluation every 2 min, notification inbox and bell, plan alerts on approve, optional Web Push (`push-sw.js`). |
| P7 | ✅ | One ingestion pipeline (`app/domains/ipo/ingest.py`) with curated JSON in `data/ipo_curated/`. Sample companies deleted by migration and kept only as a test fixture. Buy % cached. ML tooling is admin-only. |
| P8 | ✅ | 169 backend tests (as of 2026-12-08) and 20 frontend page tests. CI in `.github/workflows/ci.yml`. `render.yaml` at the repo root runs migrations in the start command (pre-deploy is paid-only). README rewritten. |

**Follow-ups closed (2026-12-08)**
- **NSE calendar:** the `nse_calendar_sync` job pulls the official list from NSE's holiday API at startup and daily at 07:00 IST, overriding the bundled dates per year (`data/nse_calendar_synced.json`, not committed). That sync also added the 15 Jan 2026 Maharashtra municipal-election holiday, which the bundled file lacked. 2027 is bundled as **tentative** from published estimates, because NSE's circular wasn't out yet; the API replaces it once NSE publishes. Each year is reported as `official`, `tentative` or `missing` in `/market/status` and on Admin.
- **ORB scan:** reuses the time machine's tolerance (`MAX_GAP_BARS` = 3). The opening range must be complete and the latest bar present; interior gaps become flat bars at the previous close, and results report `gaps_filled`.
- **Lint:** all of `backend/` passes ruff, and CI runs `ruff check .`.
- **Hosting safety:** on a cloud host with no `JWT_SECRET_KEY`, tokens are signed with a random per-process secret instead of the public development key. Startup warns about that and about SQLite on an ephemeral disk.
- **Free-tier sleep:** `.github/workflows/keepalive.yml` pings `/healthz` every 10 min during NSE hours once the `API_URL` repository variable is set.

**Still manual**
- **Muhurat timings** aren't in NSE's API. Set them in `data/nse_calendar.json` when NSE's Diwali circular comes out (2027: 29 Oct, `timings_confirmed: false` until then).
- **Render's free Postgres** expires after 30 days. To keep data, point `DATABASE_URL` at a non-expiring free Postgres such as Neon or Supabase, or upgrade.

---

## Phase 0 — Stabilize and secure (≈ 1–2 days)

Goal: nothing is lost, nothing is leaked, the repo is clean.

| # | Task | Files | Gap | Effort |
|---|---|---|---|---|
| 0.1 | Commit the current working tree as-is on a branch (`chore/snapshot-before-refactor`) so the untracked IPO, trading, scoring and momentum code is saved. Exclude the skill zip and folder and the dataset zip. | git | §2.3 | S |
| 0.2 | `git rm --cached backend/stockpulse.db`; confirm `*.db` is in `.gitignore`. Change the passwords of any real accounts in that DB. | `.gitignore` | S5 | S |
| 0.3 | Move `IPO_2024_2025_2026_MODEL_TRAINING_DATASET_v5/<inner>/` to `backend/data/ipo_dataset/` (flattening the double nesting); update `find_dataset_dir()`; make `dataset/train` write to `backend/data/ipo_dataset/derived/`. Delete the root zip. | `services/ipo_dataset_trainer.py` | D3 | S |
| 0.4 | Read `APP_ENV` (accepting `ENV` as an alias); fail at startup in production if `JWT_SECRET_KEY` is missing; update `.env.example`, `render.yaml`, `fly.toml`. Remove the Supabase keys. | `main.py:67`, `auth.py:11` | S1, A6 | S |
| 0.5 | Add `role` to `User` (default `user`) and a `require_admin` dependency. Put `get_current_user` on every `/api/ipo/*` read route and `require_admin` on the routes that change data or cost a lot (sync-universe, sync-live, dataset/train, recalculate-score, analyze-active). Put auth on `/stock/*`, `/news/*`, `/api/ta/*`, `/indexes`. Add a one-off CLI `python -m scripts.make_admin <email>`. | `auth.py`, `models.py`, all routes | S2, S3, S6 | M |
| 0.6 | Send the Gemini key in the `x-goog-api-key` header, not the query string (3 call sites). | `services/ai_service.py`, `services/ipo_sentiment_service.py` | S4 | S |
| 0.7 | Delete the dead code: `routes/watchlist_routes.py`, `huggingface_deployment/`, the `hf_*` folders, `day-trader-skill-main/` and its zip (after copying the fixtures we need into `backend/tests/fixtures/skill/`), `frontend/src/App.css`, unused assets, `PortfolioContext.apiBase`, unused `axios`. | various | D4 | S |
| 0.8 | Pin `requirements.txt`; move `pytest` to `requirements-dev.txt`; remove `passlib`. Make `scripts/fetch_indexes.py` verify SSL. | `backend/requirements*.txt` | A9, S8 | S |
| 0.9 | Frontend: send the auth header on the IPO, TA, `/stock/*` and `/indexes` calls, so it keeps working after 0.5 (a temporary patch until P3). | pages | S3 | S |

**Definition of done:**
- A fresh clone plus `.env` boots.
- The IPO routes return 401 without a token.
- `git ls-files | grep .db` is empty.
- The existing pytest suite is green.

---

## Phase 1 — Backend foundation (≈ 4–5 days)

Goal: shared infrastructure, no blocking calls, no import-time side effects.

| # | Task | Gap | Effort |
|---|---|---|---|
| 1.1 | `app/core/config.py` with pydantic-settings: `APP_ENV`, `DATABASE_URL`, `JWT_SECRET_KEY`, `JWT_TTL`, `GEMINI_API_KEY`, `GEMINI_MODEL`, `CORS_ALLOWED_ORIGINS`, `SCHEDULER_ENABLED`, `LOG_LEVEL`. Replace every `os.getenv`. | A6 | S |
| 1.2 | `db/session.py` reads `DATABASE_URL` (SQLite by default, path relative to `backend/`). Add **Alembic** with a baseline migration of the current schema (including `ipo_*`). Remove `create_all` and the hand-written `ALTER TABLE` from `main.py:21-41`. | A3 | M |
| 1.3 | `create_app()` with a `lifespan` hook. IPO seeding and syncs move out of import time into a `bootstrap_ipo_data()` that runs only when tables are empty, with each step in its own `try`. | A2 | M |
| 1.4 | `app/jobs/scheduler.py` (APScheduler `AsyncIOScheduler`, IST timezone). Move the paper-trade monitor loop (`main.py:88-108`) into it. Add a `job_runs` table (name, started, finished, status, message). | A4 | M |
| 1.5 | `app/core/cache.py`: a TTL cache with a maximum size (`cachetools.TTLCache` behind a small interface so Redis could replace it later). Replace `main._cache`, the screener cache and the live-scan cache. | A5 | S |
| 1.6 | `app/market/data_provider.py`: `quote()`, `quotes()` (concurrent, at most 8 at a time), `history()`, `intraday()`. Every call goes through `run_in_threadpool`, has a timeout and is cached. Wrap the existing `stock_service` functions and call them from `/stock/*`, `/digest`, `/api/ta/*` and the trading routes. | A1 | M |
| 1.7 | `app/ai/gemini_client.py`: one client (header auth, model from config, timeout, fallback text). `ai_service` and `ipo_sentiment_service` call it. | A7 | S |
| 1.8 | `app/news/service.py`: one Google News RSS fetcher; `ipo_sentiment_service.fetch_ipo_news` uses it. | A7 | S |
| 1.9 | `app/market/universe.py`: one source (`data/indexes.json`, refreshed by `scripts/fetch_indexes.py`). Remove the `nifty200.txt` dependency and the live NSE CSV fetch in the screener. | A7 | S |
| 1.10 | `app/core/errors.py`: exception handlers that return `{error, code, request_id}`, never `str(e)`. `app/core/logging.py` sets up JSON logs and a request-ID middleware. Replace the `print`s. Add `/healthz` and `/readyz`. | S7, A10 | M |
| 1.11 | Fix the screener to honour `tolerance_pct`, and `/digest` to read the saved holdings (keeping the body for compatibility). | §2.1 | S |

**Definition of done:**
- Importing `app.main` makes no network calls.
- 20 concurrent `/stock/info` calls do not block `/healthz` (check with `hey` or a small script).
- `alembic upgrade head` on an empty DB produces the full schema.
- Tests are green.

---

## Phase 2 — Backend restructure (≈ 4–6 days)

Goal: the modular monolith from DESIGN.md §4.1. **URLs stay the same.**

| # | Task | Gap | Effort |
|---|---|---|---|
| 2.1 | Create `app/domains/<d>/{router,service,schemas,models}.py`. Move domains one per PR: auth → portfolio/watchlist/alerts → digest → screener → research (stock + TA) → trading → ipo. Keep the old module paths importable until the last move. | A8 | L |
| 2.2 | Split `routes/ipo_routes.py` (883 lines): list/detail/financials, scores and backtest, dataset (admin), momentum, sync (admin). Move the 250-line list handler's logic into `ipo/service.py`. | A8 | M |
| 2.3 | `app/market/regime.py`: merge `momentum/market_regime.py`, `live_momentum.get_current_market_regime` and the regime logic in `ta_service`. `GET /api/v1/market/pulse` returns the indices, VIX, regime and market status. | A7, T23 | M |
| 2.4 | `app/market/indicators.py`: Wilder RSI, ATR14, EMA, VWAP, MAs; `ta_service`, `india_trading_service` and the screener use them. | T9, A7 | S |
| 2.5 | `app/market/calendar.py`: NSE holidays for 2026 and 2027 in `data/nse_calendar.json` (holidays plus special sessions); `is_trading_day`, `session_bounds`, `now_ist`, `minutes_to_close`. | T1 | S |
| 2.6 | `GET /api/v1/market/search?q=`: symbol and name search over the universe (NSE equity list in `data/`). | U6 | S |
| 2.7 | A `/api/v1` prefix for new routes; old routes stay as aliases with a deprecation log line. | — | S |

**Definition of done:**
- `backend/main.py` only re-exports `app.main:app`.
- No router file has more than about 200 lines.
- Existing frontend pages still work without changes.
- Tests are green.

---

## Phase 3 — Frontend foundation (≈ 4–5 days)

| # | Task | Gap | Effort |
|---|---|---|---|
| 3.1 | `src/lib/api.js`: `api.get/post/put/patch/delete` with the base URL from `VITE_API_URL` (one fallback), the auth header, JSON handling, `ApiError`, and **401 → logout and redirect**. Remove axios. | U2 | S |
| 3.2 | Add `@tanstack/react-query`; `queryClient` with sensible `staleTime` (quotes 30 s, research 5 min); `useQuery` hooks per feature. | U2 | S |
| 3.3 | Design tokens in `tailwind.config.js` and the `src/ui/` kit: Button, Card, Badge, Stat, Table (collapses to cards on mobile), Tabs, Modal, Drawer, PageHeader, EmptyState, ErrorState, Skeleton, Toast. Delete the `.card` and CSS-variable styles once nothing uses them. | U1 | L |
| 3.4 | `AppShell`: a grouped sidebar (Home / Invest / Trade / Research / Settings) on desktop and a drawer with a bottom bar on mobile. Header with `SymbolSearch` and a notification bell (placeholder until P6). Active-link matching by prefix. A `NotFound` route. A loading screen instead of the blank screen while auth loads. | U3, U4, U8 | M |
| 3.5 | `charts/PriceChart.jsx`: one lightweight-charts wrapper (candles, volume, MA/EMA/VWAP overlays, `priceLines` prop for OR/entry/stop/target, responsive height). Replace `StockChart`, `IntradaySignalChart` and the lightweight part of `TradingViewWidget`. | §2.2, T22 | M |
| 3.6 | `ui/SymbolSearch.jsx` backed by `/api/v1/market/search`, with keyboard navigation; Enter opens `/stock/:symbol`. | U6 | S |
| 3.7 | `lib/format.js`: INR (lakh/crore), %, IST time. Fix the PWA `theme_color` and manifest colours. | U9, U10 | S |

**Definition of done:** the shell works at 375 px and 1440 px, and existing pages render inside it unchanged.

---

## Phase 4 — Frontend migration (≈ 6–8 days)

Move one page per PR onto the kit and React Query; delete the old page in the same PR.

| # | Page | Notes | Gap | Effort |
|---|---|---|---|---|
| 4.1 | Login/Register | One `AuthForm`; password confirmation. | U1 | S |
| 4.2 | Dashboard | Market pulse (`/market/pulse`), IST status, digest without the empty first load, Today panel. | U8, U9 | M |
| 4.3 | Portfolio, Watchlist | SymbolSearch instead of the `POPULAR` list; await mutations and show toasts on error; rows link to Stock Detail. Remove `PortfolioContext`. | U2, U8 | M |
| 4.4 | Alerts | Any symbol; the new types arrive in P6. | U8 | S |
| 4.5 | Stock Detail `/stock/:symbol` | Merge TradingViewHub with the desk's TA/AI/news panel. The TradingView embed becomes an optional tab. Remove the CDP status (it goes to Admin) and the US suggestions. Redirect `/tradingview/*` here. | U5, U7 | L |
| 4.6 | Screener | Kit Table; rows link to Stock Detail; add a "Daily setups" tab (uses `/api/trading/scan?strategy=daily`). | U5 | S |
| 4.7 | Trade: split TradingDesk | `features/trade/`: `ScannerPage`, `PlannerPage` (setup → plan → size → risk → approve), `PaperTradesPanel`, `RiskSettings` (moves to Settings). No line over 120 characters. | U11 | L |
| 4.8 | IPO: split IpoResearch | `features/ipo/`: `IpoListPage`, `IpoDetailPage` (tab components), `MomentumPage`, and `admin/DatasetPage` (training, JSON). Shared pills and badges go into `ui/`. Fix `fetchMomentumBenchmark` calling the wrong endpoint. | U11, U7 | L |
| 4.9 | Settings and Admin | Profile, change password (`POST /auth/change-password`), risk settings, Admin (job status, IPO sync buttons, dataset, scoring config, CDP). | U4, U7 | M |

**Definition of done:**
- `grep -r "import.meta.env.VITE_API_URL" src` matches only `lib/api.js`.
- No page has more than about 300 lines.
- No inline `style={{` outside charts.
- Every page has loading, empty and error states.

---

## Phase 5 — Trading parity with the day-trader skill (≈ 8–10 days)

All rules live in `app/domains/trading/` as **pure functions** with unit tests. Test fixtures are adapted from `day-trader-skill-main/tests/fixtures` (copied in 0.7) and re-cut for IST and NSE.

| # | Task | Gap | Effort |
|---|---|---|---|
| 5.1 | Extend `TradingSettings` (Alembic migration) with the fields in DESIGN.md §4.4 and their defaults; update `GET/PUT /settings` and the Settings UI. | T16 | S |
| 5.2 | `rules/session.py`: entry window (`no_entries_before/after`), holiday and special-session handling through `market/calendar`, `flat_by`. `opening_range_setup` returns `EXPIRED` after the window and `NOT_OPEN` on holidays. | T1, T2 | M |
| 5.3 | `rules/plan.py`: stop rules `or_mid` (new default), `or_low`, `pct`, `atr:K` (ATR14 of the session up to the entry bar), `price:X`; tick rounding to ₹0.05 with the stop rounded down; R target; refusals (stop ≥ entry, target ≤ entry, risk < 0.05% of price, entry after flat_by). | T4, T5, T6 | M |
| 5.4 | Level setup (`setup=level&level=…`), the `min_volume_x` gate on the trigger, and the `WAITING` state with the distance in ₹ and %. | T7, T8 | M |
| 5.5 | Scanner: liquidity filter; `bull_flag`, `oversold_bounce`; Wilder RSI; strict `<` for `reclaim_ma20`. ORB scan becomes two stages, with a completeness check and `partial: true` in the response; it refuses to run outside the window. | T9–T12 | M |
| 5.6 | `rules/size.py` and `POST /api/v1/trading/size`: the minimum of the 4 limits, using the higher of the plan entry and a fresh quote (< 15 min old), with reasons. The Planner UI calls it; the client-side sizing in TradingDesk is removed. | T15 | S |
| 5.7 | `rules/risk_gate.py`: every check in DESIGN.md §5.3, returning `{verdict, reasons[], fingerprint}`. Run it on create and on approve (the fingerprint must match). New daily-loss formula. Exits are never blocked. Optional regime gate. | T16, T17, T23 | M |
| 5.8 | `timemachine.py` and `POST /api/v1/trading/timemachine`. **Monte Carlo:** a pool of full sessions (75 five-minute bars) over 60 days, bars normalised to the previous close, same time of day ±2 bars, 10,000 replays with seed 19, the stop counted before the target. It returns the percentages, the median close and its 5–95 range, average R, the fan quantiles per bar and the histogram bins. **History:** the existing `replay_opening_range` with the flat_by exit and partial sessions excluded. **Verdict:** compared with 1/(1+R), with the "neither" > 40% note. Vectorise with numpy; target under 2 s. | T13, T14 | L |
| 5.9 | Square-off job at `flat_by` (15:15 IST) on trading days: close OPEN trades at the last price with `exit_reason=FLAT_BY`; catch up at startup if the run was missed. | T3 | S |
| 5.10 | Approve a trade → create the `plan_stop`/`plan_target`/`plan_flat_by` alert rules (depends on P6.2; until then the monitor job covers stop and target). | T18 | S |
| 5.11 | "Watch setup": a `watched_setups` table and a 1-min job during the session that creates a notification on `TRIGGERED`. | T21 | M |
| 5.12 | News tags and dedupe, plus the MOVING ≥ 3% badge on the Planner (keyword tagger in `news/service.py`). | T19 | S |
| 5.13 | UI: Planner shows the plan lines on `PriceChart`; a Time Machine panel with `FanChart` and `Histogram` and the verdict badge; a Journal page (`GET /api/v1/trading/journal/stats`: win rate, average R, expectancy, profit factor, max drawdown, equity curve, breakdowns by setup, stop rule and hour; CSV export). | T20, T22 | L |
| 5.14 | Paper-trade schema additions (setup, atr_k, risk_inr, max_loss_inr, r_multiple, tm_verdict, notes, tags), with notes and tags editable in the Journal. | T20 | S |

**Definition of done:**
- Each rule in DESIGN.md §5.3 has at least one passing unit test (including the edge cases: equal close does not trigger, a wick does not trigger, a bar touching both counts as the stop, risk exactly 0.05%, a holiday).
- Time Machine with seed 19 is deterministic in tests.
- Square-off closes every open trade in an integration test with a frozen clock (`freezegun`).

---

## Phase 6 — Alerts and notifications (≈ 3–4 days)

| # | Task | Gap | Effort |
|---|---|---|---|
| 6.1 | `notifications` table, `GET /api/v1/notifications`, `POST /api/v1/notifications/read`, and an unread count. Header bell with a badge, plus an inbox page. | U4 | M |
| 6.2 | Migrate `price_alerts` to `alert_rules` with the new types (`pct_move`, `time`, `opening_bell`, `plan_*`), `rearm`, `source`. | T18 | M |
| 6.3 | `evaluate_alerts` job (every 2 min in the session, one batched quote call per unique symbol) writes notifications. `POST /user/alerts/check` stays for manual checks. Remove page polling from Alerts. | A4 | M |
| 6.4 | Optional: Web Push (VAPID keys in config, `pywebpush`, a service-worker handler, a preferences toggle). | — | M |

**Definition of done:** with the frontend closed, a `price_above` alert that fires creates a notification, and it appears with a badge on the next login.

---

## Phase 7 — IPO consolidation (≈ 4–5 days)

| # | Task | Gap | Effort |
|---|---|---|---|
| 7.1 | Move `SME_IPOS_DATA`, `UPCOMING_AND_NEW_IPOS` and the RHP facts from `populate_actual_rhp_data.py` into `data/ipo_curated/*.json` (a one-time extraction script). | D1 | S |
| 7.2 | `domains/ipo/ingest.py`: one upsert pipeline (dataset CSV → curated JSON → live collector), with a single `generate_ticker`. Delete `ipo_universe_loader.py`, `sme_ipo_universe_loader.py` and `upcoming_ipos_sync.py`; `live_ipo_collector.py` becomes a fetcher only. | D1, A7 | L |
| 7.3 | Alembic migration: add `ipo_companies.source`, `is_sample`, `buy_analysis_cached_at`; mark and delete the 10 fictional companies from `sample_data/seed_companies.py`; remove the seed call from startup (keep the file as a test fixture). | D1 | S |
| 7.4 | Buy % caching: `ipo_live_sync` and `ipo_sentiment_refresh` jobs write the analysis; the list endpoint only reads it. Batch analysis runs in a threadpool with concurrency 4. | A8 | M |
| 7.5 | Admin dataset endpoints: training writes to `derived/`; document that the dataset's `scoring_config.yaml` is historical (only `config/scoring.yaml` is used). | D2, D3 | S |
| 7.6 | Point `momentum/` at `market/regime`; keep `benchmark_data.py` as a fixture; the momentum benchmark route reuses the script function instead of duplicating it. | A7 | S |

**Definition of done:**
- On a fresh DB, ingestion creates the 211 Mainboard rows, the SME rows and the upcoming rows, with no sample companies.
- The `/api/ipo/companies` p95 is under 500 ms with no network calls.
- The existing IPO engine tests are green.

---

## Phase 8 — Quality and deployment (≈ 3–4 days)

| # | Task | Gap | Effort |
|---|---|---|---|
| 8.1 | API tests (`tests/api/`) with TestClient and an SQLite in-memory DB, with yfinance, RSS and Gemini mocked by fixtures. Cover auth, portfolio/watchlist/alerts, notifications, trading (size, risk gate, create/approve/cancel/close, timemachine), IPO list/detail, and the admin 403. | Q1 | L |
| 8.2 | Turn `backend/test_screener.py` and `scripts/test_actual_data.py` into `scripts/smoke_*.py` (network smoke checks, not part of CI). | Q2 | S |
| 8.3 | Frontend: Vitest and Testing Library smoke tests for `api.js` (401 → logout), AppShell nav, and each page rendering with mocked queries. | Q1 | M |
| 8.4 | GitHub Actions: backend lint (ruff) and pytest; frontend lint and build and Vitest. | Q3 | S |
| 8.5 | Render: Postgres instance and `DATABASE_URL`; `render.yaml` with every env var (`APP_ENV=production`, `JWT_SECRET_KEY`, `GEMINI_API_KEY`, `CORS_ALLOWED_ORIGINS`, `SCHEDULER_ENABLED=true`); `alembic upgrade head` as the pre-deploy command; one worker (the scheduler runs in-process). Keep-alive ping in market hours if on the free tier. Remove `fly.toml`/`Dockerfile` or fix the port mismatch, and keep one deploy target. | Q4 | M |
| 8.6 | Rewrite the README: features by area, architecture diagram, local setup, env vars, deploy, disclaimer, future ideas (Kite, WhatsApp, Hindi). | §2.3 | S |

**Definition of done:** CI is green on `main`; the production deploy runs migrations, jobs show in Admin → Job status, and the README matches the app.

---

## Traceability (every gap mapped to a task)

| Gap | Task(s) | Gap | Task(s) | Gap | Task(s) |
|---|---|---|---|---|---|
| S1 | 0.4 | A7 | 1.7–1.9, 2.3, 2.4, 7.2, 7.6 | T5 | 5.3 |
| S2 | 0.5 | A8 | 2.1, 2.2, 7.4 | T6 | 5.3 |
| S3 | 0.5, 0.9 | A9 | 0.8 | T7 | 5.4 |
| S4 | 0.6 | A10 | 1.10 | T8 | 5.4 |
| S5 | 0.2 | D1 | 7.1–7.3 | T9 | 2.4, 5.5 |
| S6 | 0.5 | D2 | 7.5 | T10–T12 | 5.5 |
| S7 | 1.10 | D3 | 0.3, 7.5 | T13, T14 | 5.8 |
| S8 | 0.8 | D4 | 0.7 | T15 | 5.6 |
| A1 | 1.6 | U1 | 3.3, 4.1 | T16, T17 | 5.1, 5.7 |
| A2 | 1.3 | U2 | 3.1, 3.2, 4.3 | T18 | 5.10, 6.2 |
| A3 | 1.2 | U3 | 3.4 | T19 | 5.12 |
| A4 | 1.4, 6.3 | U4 | 3.4, 4.9, 6.1 | T20 | 5.13, 5.14 |
| A5 | 1.5 | U5 | 4.5, 4.6 | T21 | 5.11 |
| A6 | 0.4, 1.1 | U6 | 2.6, 3.6 | T22 | 3.5, 5.13 |
| | | U7 | 4.5, 4.8, 4.9 | T23 | 2.3, 5.7 |
| | | U8 | 3.4, 4.2–4.4 | Q1 | 8.1, 8.3 |
| | | U9, U10 | 3.7, 4.2 | Q2 | 8.2 |
| | | U11 | 4.7, 4.8 | Q3, Q4 | 8.4, 8.5 |
| T1 | 2.5, 5.2 | T2 | 5.2 | T3 | 5.9 |
| T4 | 5.3 | | | | |

**Total estimate:** about 37–49 working days for one developer. P0 should be done before anything else. It takes a day or two and closes the security holes.

## Working agreements

- One branch and PR per task, or per small group of tasks; `main` always deploys.
- Each backend PR runs `pytest`; each frontend PR runs `npm run build` and Vitest (once P8.3 lands; until then, a manual smoke test of the touched pages).
- Never change a public URL and its caller in separate deploys; add the new path, switch the frontend, then remove the alias.
- Trading rules change only with a test that shows the rule.
