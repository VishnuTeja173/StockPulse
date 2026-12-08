"""API tests through the real app (isolated SQLite, network calls stubbed)."""
import uuid
from datetime import date, datetime, time, timedelta

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from freezegun import freeze_time

import models
from app.core.timeutil import IST
from app.db.session import SessionLocal
from app.main import app
from app.market import data_provider

TRADING_DAY = date(2026, 11, 3)


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def register(client, admin=False):
    email = f"user-{uuid.uuid4().hex[:8]}@example.com"
    r = client.post("/auth/register", json={"email": email, "password": "password123"})
    assert r.status_code in (200, 201), r.text
    if admin:
        db = SessionLocal()
        db.query(models.User).filter_by(email=email).update({"role": "admin"})
        db.commit()
        db.close()
    r = client.post("/auth/login", data={"username": email.upper(), "password": "password123"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def user(client):
    return register(client)


@pytest.fixture
def admin(client):
    return register(client, admin=True)


@pytest.fixture
def fake_quotes(monkeypatch):
    prices = {}

    def quote(symbol, *a, **k):
        p = prices.get(symbol.upper().replace(".NS", ""), 100.0)
        return {"symbol": symbol, "current_price": p, "prev_close": p, "change": 0, "change_percent": 0}

    monkeypatch.setattr(data_provider, "quote", quote)
    monkeypatch.setattr(data_provider, "quotes", lambda symbols, *a, **k: {s: quote(s) for s in symbols})
    return prices


# ---------------------------------------------------------------- meta + auth

def test_health_and_ready(client):
    assert client.get("/healthz").json() == {"status": "ok"}
    assert client.get("/readyz").status_code == 200


def test_auth_rules(client):
    assert client.post("/auth/register", json={"email": "short@example.com", "password": "123"}).status_code == 422
    headers = register(client)
    me = client.get("/auth/me", headers=headers).json()
    assert me["role"] == "user"
    r = client.patch("/auth/me", json={"display_name": "Tester"}, headers=headers)
    assert r.status_code == 200 and r.json()["display_name"] == "Tester"
    bad = client.post("/auth/change-password", json={"current_password": "nope", "new_password": "newpassword1"},
                      headers=headers)
    assert bad.status_code == 400


def test_protected_routes_need_a_token(client):
    for path in ("/user/portfolio", "/api/ipo/companies", "/stock/info/TCS", "/api/trading/settings",
                 "/api/v1/notifications", "/api/ta/analysis/TCS"):
        assert client.get(path).status_code == 401, path


def test_error_shape_has_request_id(client, user):
    body = client.get("/api/ipo/companies/987654", headers=user).json()
    assert body["code"] == "not_found" and body["request_id"]


# ---------------------------------------------------------------- portfolio + watchlist

def test_portfolio_and_watchlist_crud(client, user):
    r = client.put("/user/portfolio/tcs", json={"symbol": "tcs", "buy_price": 3000, "quantity": 5}, headers=user)
    assert r.status_code == 200
    holdings = client.get("/user/portfolio", headers=user).json()
    rows = holdings.get("holdings", holdings) if isinstance(holdings, dict) else holdings
    assert any(h["symbol"] == "TCS" for h in rows)
    assert client.delete("/user/portfolio/TCS", headers=user).status_code in (200, 204)

    assert client.post("/user/watchlist/", json={"symbol": "INFY"}, headers=user).status_code in (200, 201)
    listed = client.get("/user/watchlist/", headers=user).json()
    items = listed.get("items", listed) if isinstance(listed, dict) else listed
    assert any(i["symbol"] == "INFY" for i in items)
    assert client.delete("/user/watchlist/INFY", headers=user).status_code in (200, 204)


def test_users_cannot_see_each_others_data(client):
    a, b = register(client), register(client)
    client.put("/user/portfolio/HDFCBANK", json={"symbol": "HDFCBANK", "buy_price": 1500, "quantity": 2}, headers=a)
    other = client.get("/user/portfolio", headers=b).json()
    rows = other.get("holdings", other) if isinstance(other, dict) else other
    assert not rows


# ---------------------------------------------------------------- alerts + notifications

def test_price_alert_fires_into_notification_inbox(client, user, fake_quotes):
    fake_quotes["RELIANCE"] = 1500.0
    r = client.post("/user/alerts", json={"symbol": "RELIANCE", "alert_type": "price_above", "target_value": 1400},
                    headers=user)
    assert r.status_code in (200, 201), r.text
    assert client.post("/user/alerts", json={"symbol": "", "alert_type": "price_above", "target_value": 1},
                       headers=user).status_code == 422
    checked = client.post("/user/alerts/check", headers=user).json()
    assert checked["triggered"]
    inbox = client.get("/api/v1/notifications", headers=user).json()
    assert inbox["unread"] >= 1 and "RELIANCE" in inbox["notifications"][0]["title"]
    client.post("/api/v1/notifications/read", json={}, headers=user)
    assert client.get("/api/v1/notifications/unread-count", headers=user).json()["unread"] == 0


# ---------------------------------------------------------------- IPO + admin gating

def test_ipo_admin_routes_are_forbidden_for_users(client, user, admin):
    for method, path in (("post", "/api/ipo/sync-universe"), ("post", "/api/ipo/sync-live"),
                         ("post", "/api/ipo/dataset/train"), ("get", "/api/ipo/scoring/config"),
                         ("post", "/api/ipo/analyze-active"), ("get", "/api/v1/admin/jobs"),
                         ("get", "/api/v1/admin/users")):
        assert getattr(client, method)(path, headers=user).status_code == 403, path
    assert client.get("/api/v1/admin/jobs", headers=admin).status_code == 200
    assert client.get("/api/ipo/companies", headers=user).status_code == 200


def test_admin_cannot_demote_self(client, admin):
    me = client.get("/auth/me", headers=admin).json()
    r = client.patch(f"/api/v1/admin/users/{me['id']}/role", json={"role": "user"}, headers=admin)
    assert r.status_code == 400


# ---------------------------------------------------------------- trading lifecycle

def _session_frame(day: date) -> pd.DataFrame:
    rows = [(100, 101, 99, 100.5, 1000)] * 3 + [(100.5, 100.9, 100.2, 100.5, 800)] * 11 + \
           [(100.6, 101.8, 100.5, 101.6, 2500)]
    idx = [datetime.combine(day, time(9, 15), tzinfo=IST) + timedelta(minutes=5 * i) for i in range(len(rows))]
    return pd.DataFrame(rows, columns=["Open", "High", "Low", "Close", "Volume"], index=pd.DatetimeIndex(idx))


def test_trading_settings_validation(client, user):
    s = client.get("/api/trading/settings", headers=user).json()
    s = s.get("settings", s)
    s["no_entries_after"] = "15:20"     # after flat-by
    assert client.put("/api/trading/settings", json=s, headers=user).status_code in (400, 422)


def test_paper_trade_lifecycle_with_square_off(client, user, fake_quotes, monkeypatch):
    from app.domains.trading import service
    monkeypatch.setattr(data_provider, "intraday", lambda *a, **k: _session_frame(TRADING_DAY))
    monkeypatch.setattr(service, "_regime_label", lambda: None)
    fake_quotes["SBIN"] = 101.6
    plan = {"symbol": "SBIN", "entry_price": 101.6, "stop_price": 100.0, "target_price": 104.8}

    with freeze_time(datetime(2026, 11, 3, 10, 31, tzinfo=IST), tick=True):
        sized = client.post("/api/trading/size", json=plan, headers=user).json()
        assert sized["shares"] == 625 and sized["binding"] == "max_loss"
        gate = client.post("/api/trading/risk-check", json={**plan, "quantity": 600}, headers=user).json()
        assert gate["verdict"] == "PASS", gate

        created = client.post("/api/trading/paper-trades", json={**plan, "quantity": 600}, headers=user)
        assert created.status_code == 201, created.text
        trade_id = created.json()["trade"]["id"]
        dup = client.post("/api/trading/paper-trades", json={**plan, "quantity": 600}, headers=user)
        assert dup.status_code == 422 and "pending" in dup.json()["detail"]

        approved = client.post(f"/api/trading/paper-trades/{trade_id}/approve", headers=user)
        assert approved.status_code == 200, approved.text
        assert approved.json()["trade"]["status"] == "OPEN"
        alerts = client.get("/user/alerts", headers=user).json()
        rows = alerts.get("alerts", alerts) if isinstance(alerts, dict) else alerts
        assert {a["type"] for a in rows} >= {"plan_stop", "plan_target", "plan_flat_by"}

    fake_quotes["SBIN"] = 102.4
    with freeze_time(datetime(2026, 11, 3, 15, 16, tzinfo=IST), tick=True):
        from app.jobs.scheduler import run_job
        assert run_job("square_off")["status"] == "OK"

    trades = client.get("/api/trading/paper-trades", headers=user).json()["trades"]
    closed = next(t for t in trades if t["id"] == trade_id)
    assert closed["status"] == "CLOSED" and closed["exit_reason"] == "FLAT_BY"
    assert closed["realized_pnl_inr"] == pytest.approx((102.4 - 101.6) * 600, abs=0.01)
    assert closed["r_multiple"] == pytest.approx(0.5, abs=0.001)
    journal = client.get("/api/trading/journal", headers=user).json()
    assert journal["stats"]["overall"]["trades"] >= 1 if "stats" in journal else journal["overall"]["trades"] >= 1
    csv = client.get("/api/trading/journal.csv", headers=user)
    assert csv.status_code == 200 and "SBIN" in csv.text


def test_entries_refused_outside_window(client, user, fake_quotes, monkeypatch):
    from app.domains.trading import service
    monkeypatch.setattr(data_provider, "intraday", lambda *a, **k: _session_frame(TRADING_DAY))
    monkeypatch.setattr(service, "_regime_label", lambda: None)
    plan = {"symbol": "ITC", "entry_price": 101.6, "stop_price": 100.0, "target_price": 104.8, "quantity": 100}
    with freeze_time(datetime(2026, 11, 3, 15, 10, tzinfo=IST), tick=True):
        r = client.post("/api/trading/paper-trades", json=plan, headers=user)
        assert r.status_code == 409 and r.json()["code"] == "setup_not_actionable"


def test_sample_ipo_fixture_is_hidden_from_the_app(client, user):
    from tests.fixtures.sample_ipo_companies import seed_sample_data
    db = SessionLocal()
    try:
        seed_sample_data(db)
    finally:
        db.close()
    from app.domains.ipo import service
    service.invalidate()
    listed = client.get("/api/ipo/companies?search=NexaTech", headers=user).json()
    assert listed["total"] == 0
    assert client.get("/api/ipo/stats", headers=user).json()["total_companies"] == 0


def test_ipo_bootstrap_runs_in_background_and_is_recorded(monkeypatch):
    """Startup must not wait for the IPO load; a completed load is recorded and not repeated."""
    import threading

    import app.main as main_module
    import models
    from app.db.session import SessionLocal
    from app.domains.ipo import ingest

    started = threading.Event()
    release = threading.Event()

    def slow_load(db):
        started.set()
        release.wait(5)
        return {"companies": 0}

    monkeypatch.setattr(ingest, "bootstrap_ipo_data", slow_load)
    db = SessionLocal()
    db.query(models.JobRun).filter_by(name=ingest.BOOTSTRAP_JOB).delete()
    db.commit()

    main_module._start_ipo_bootstrap()          # returns immediately
    assert started.wait(5)
    assert not ingest.bootstrap_done(db)
    release.set()
    for _ in range(50):
        db.expire_all()
        if ingest.bootstrap_done(db):
            break
        threading.Event().wait(0.1)
    assert ingest.bootstrap_done(db)
    started.clear()
    main_module._start_ipo_bootstrap()          # already done: no new run
    assert not started.wait(0.3)
    db.close()
