"""Trading agent and IPO outlook: level checks, the idea state machine, a full review with Claude stubbed,
comparable-IPO odds, verdicts and the API."""
import uuid
from datetime import date, datetime, time

import pandas as pd
import pytest
from fastapi.testclient import TestClient

import models
from app.ai import claude_client
from app.core.timeutil import IST
from app.db.session import SessionLocal
from app.domains.agent import engine, lessons
from app.domains.agent.prompts import IdeaOut, ReviewOut
from app.domains.ipo import outlook
from app.main import app

REAL_MARKET_CONTEXT = lessons.market_context
DAY = date(2026, 11, 3)  # a Tuesday, a trading day
NOW = datetime(2026, 11, 3, 10, 30, tzinfo=IST)


def _dossier(price=100.0, day_low=98.0):
    return {"symbol": "ABC", "name": "ABC Ltd", "intraday": {
        "price": price, "day_low": day_low, "vwap": 99.5, "trend_5m": "up", "trend_15m": "up", "rsi14_5m": 60,
        "opening_range_15m": {"high": 99.8, "low": 98.4, "mid": 99.1}, "last_bar_iso": NOW.isoformat(),
        "swing_levels_5m": {"resistance": [101.5, 103.0], "support": [99.0]}}, "daily": {}, "news": []}


def _idea(**kw):
    base = dict(symbol="ABC", decision="TAKE", setup="ORB", entry_type="BREAKOUT", entry=100.3, stop=99.1,
                target1=101.9, target2=103.0, valid_until="11:30", confidence=62, headline="h", rationale="r")
    base.update(kw)
    return IdeaOut(**base)


# ---------------------------------------------------------------- validation

def test_valid_breakout_is_rounded_to_ticks():
    out = engine.validate_idea(_idea(entry=100.33, stop=99.12, target1=101.93), _dossier(), NOW)
    assert out["entry"] == 100.35 and out["stop"] == 99.10 and out["target1"] == 101.95
    assert out["reward_risk"] >= 1.0 and out["valid_until"] == "11:30"


@pytest.mark.parametrize("change, reason", [
    ({"entry": 104.0}, "not just above"),            # an invented level far from the price
    ({"stop": 100.5}, "not below the entry"),
    ({"stop": 95.0}, "outside 0.25-3%"),
    ({"target1": 100.8}, "below 1.0R"),
    ({"valid_until": "10:00"}, "already passed"),
    ({"entry_type": "PULLBACK", "entry": 100.5}, "not just below"),
])
def test_bad_levels_are_rejected(change, reason):
    with pytest.raises(engine.Rejected, match=reason):
        engine.validate_idea(_idea(**change), _dossier(), NOW)


def test_no_new_ideas_late_in_the_day():
    with pytest.raises(engine.Rejected, match="entry window"):
        engine.validate_idea(_idea(valid_until="15:00"), _dossier(), datetime(2026, 11, 3, 14, 50, tzinfo=IST))


# ---------------------------------------------------------------- tracking

def _bars(rows, start="10:30"):
    idx = pd.date_range(f"2026-11-03 {start}", periods=len(rows), freq="5min", tz=IST)
    return pd.DataFrame(rows, columns=["Open", "High", "Low", "Close"], index=idx).assign(Volume=1000)


def _row(**kw):
    base = dict(symbol="ABC", session_date=DAY.isoformat(), status="WATCHING", entry_type="BREAKOUT", entry=100.0,
                stop=99.0, target1=101.5, target2=102.5, valid_until="11:30", confidence=60, updates=[])
    base.update(kw)
    return models.TradeIdea(**base)


def test_breakout_runs_to_target2():
    idea = _row()
    events = engine.track_idea(idea, _bars([(99.8, 100.2, 99.7, 100.1),    # closes above 100: entry
                                            (100.1, 101.6, 100.0, 101.4),   # target 1
                                            (101.4, 102.6, 101.2, 102.4)]), NOW)  # target 2
    assert idea.status == "TARGET2"
    assert idea.result_r == pytest.approx((1.5 + 2.5) / 2)
    assert [e[0].split(": ")[1].split(" ")[0] for e in events] == ["entry", "target", "target"]


def test_stop_before_entry_cancels_and_stop_after_entry_loses_one_r():
    idea = _row()
    engine.track_idea(idea, _bars([(99.5, 99.6, 98.9, 99.2)]), NOW)
    assert idea.status == "INVALIDATED" and idea.result_r is None
    idea = _row()
    engine.track_idea(idea, _bars([(99.8, 100.2, 99.7, 100.1), (100.0, 100.1, 98.8, 99.0)]), NOW)
    assert idea.status == "STOPPED" and idea.result_r == -1.0


def test_after_target1_the_rest_exits_at_entry():
    idea = _row()
    engine.track_idea(idea, _bars([(99.8, 100.2, 99.7, 100.1), (100.1, 101.6, 100.0, 101.4),
                                   (101.0, 101.1, 99.9, 100.0)]), NOW)
    assert idea.status == "BREAKEVEN" and idea.result_r == pytest.approx(0.75)


def test_untriggered_idea_expires():
    idea = _row(valid_until="10:40")
    engine.track_idea(idea, _bars([(99.5, 99.9, 99.4, 99.8)] * 3), NOW)
    assert idea.status == "EXPIRED"


def test_pullback_stopped_in_entry_bar_is_conservative():
    idea = _row(entry_type="PULLBACK", entry=99.5, stop=99.0)
    engine.track_idea(idea, _bars([(100.0, 100.1, 98.9, 99.3)]), NOW)
    assert idea.status == "STOPPED" and idea.result_r == -1.0


# ---------------------------------------------------------------- a full review (Claude stubbed)

@pytest.fixture(scope="module", autouse=True)
def migrated():
    with TestClient(app):  # startup migrates the test database
        yield


UP_MARKET = {"as_of": "10:25", "price": 26000.0, "vwap": 25950.0, "above_vwap": True, "vs_vwap_pct": 0.19,
             "slope_30m_pct": 0.12, "change_from_open_pct": 0.3, "off_high_pct": -0.05,
             "opening_range": {"high": 25990.0, "low": 25900.0}}
DOWN_MARKET = {**UP_MARKET, "price": 25900.0, "above_vwap": False, "vs_vwap_pct": -0.19, "slope_30m_pct": -0.2,
               "change_from_open_pct": -0.3}


@pytest.fixture(autouse=True)
def up_market(monkeypatch):
    """Tests never touch the network for NIFTY; each test can swap in DOWN_MARKET."""
    monkeypatch.setattr(lessons, "market_context", lambda now, frame=None: UP_MARKET)


@pytest.fixture
def db():
    session = SessionLocal()
    session.query(models.TradeIdea).delete()
    session.query(models.AgentRun).delete()
    session.query(models.AgentLesson).delete()
    session.commit()
    yield session
    session.close()


def _user(db):
    user = models.User(email=f"agent-{uuid.uuid4().hex[:8]}@example.com", hashed_password="x")
    db.add(user)
    db.commit()
    return user


def test_review_creates_checked_ideas_and_notifies(db, monkeypatch):
    user = _user(db)
    candidates = [{"symbol": "ABC", "signal": "STRONG", "score": 80, "reasons": []},
                  {"symbol": "XYZ", "signal": "WATCH", "score": 60, "reasons": []}]
    monkeypatch.setattr(engine, "pick_candidates", lambda *a, **k: (candidates, {}))
    monkeypatch.setattr(engine.dossier_mod, "build", lambda symbol, now, scan_row=None: {**_dossier(), "symbol": symbol})
    monkeypatch.setattr(engine, "_time_machine", lambda *a: {"p_target": 48.0, "p_stop": 40.0})
    monkeypatch.setattr("app.market.regime.current_market_regime", lambda: {"market_regime": "BULLISH"})
    monkeypatch.setattr(claude_client, "is_configured", lambda: True)
    reply = ReviewOut(market_read="Broad strength.", ideas=[
        _idea(symbol="ABC"), _idea(symbol="XYZ", entry=110.0)])  # XYZ's entry is invented: rejected

    def fake_structured(system, prompt, schema, **kw):
        assert "ABC" in prompt and "XYZ" in prompt and schema is ReviewOut
        return claude_client.ClaudeResult(reply, "claude-opus-5-5", 3000, 800, 0, 0)

    monkeypatch.setattr(claude_client, "structured", fake_structured)
    out = engine.review(db, now=NOW, force=True)
    assert out["created"] == ["ABC"] and out["source"] == "claude"
    assert out["rejected"][0]["symbol"] == "XYZ"
    idea = db.query(models.TradeIdea).filter_by(symbol="ABC").one()
    assert idea.status == "WATCHING" and idea.evidence["time_machine"]["p_target"] == 48.0
    run = db.get(models.AgentRun, out["run_id"])
    assert run.source == "claude" and run.cost_usd == pytest.approx((3000 * 4 + 800 * 20) / 1e6)
    note = db.query(models.Notification).filter_by(user_id=user.id, kind="agent").one()
    assert "ABC" in note.title and "buy above" in note.title


def test_review_falls_back_to_rules_without_claude(db, monkeypatch):
    monkeypatch.setattr(engine, "pick_candidates",
                        lambda *a, **k: ([{"symbol": "ABC", "signal": "STRONG", "score": 80, "reasons": []}], {}))
    monkeypatch.setattr(engine.dossier_mod, "build", lambda symbol, now, scan_row=None: _dossier())
    monkeypatch.setattr(engine, "_time_machine", lambda *a: None)
    monkeypatch.setattr("app.market.regime.current_market_regime", lambda: {"market_regime": "NEUTRAL"})
    monkeypatch.setattr(claude_client, "is_configured", lambda: False)
    out = engine.review(db, now=NOW, force=True)
    assert out["source"] == "rules" and out["created"] == ["ABC"]
    idea = db.query(models.TradeIdea).one()
    assert idea.source == "rules" and idea.status == "ACTIVE"  # NOW entry: active immediately


def test_daily_cap_stops_claude_calls(db, monkeypatch):
    monkeypatch.setattr(claude_client, "is_configured", lambda: True)
    monkeypatch.setattr(engine, "get_settings", lambda: type("S", (), {"agent_daily_call_cap": 1})())
    db.add(models.AgentRun(kind="review", session_date=DAY.isoformat(), status="OK", source="claude"))
    db.commit()
    allowed, why = engine.can_call_claude(db, DAY.isoformat())
    assert not allowed and "cap" in why


def test_wrap_closes_everything_and_track_record_counts_it(db):
    db.add(_row(status="ACTIVE", last_price=100.5))
    db.add(_row(symbol="DEF", status="WATCHING"))
    db.commit()
    engine.wrap(db, now=datetime(2026, 11, 3, 15, 35, tzinfo=IST))
    rows = {r.symbol: r for r in db.query(models.TradeIdea)}
    assert rows["ABC"].status == "CLOSED_EOD" and rows["ABC"].result_r == 0.5
    assert rows["DEF"].status == "EXPIRED"
    record = engine.track_record(db, days=3650)
    assert record["triggered"] == 1 and record["overall"]["avg_r"] == 0.5


# ---------------------------------------------------------------- learning from losses

def _rules_setup(monkeypatch, dossier=None, symbols=("ABC",)):
    monkeypatch.setattr(engine, "pick_candidates", lambda *a, **k: (
        [{"symbol": s, "signal": "STRONG", "score": 80, "reasons": []} for s in symbols], {}))
    monkeypatch.setattr(engine.dossier_mod, "build",
                        lambda symbol, now, scan_row=None: {**(dossier or _dossier()), "symbol": symbol})
    monkeypatch.setattr(engine, "_time_machine", lambda *a: None)
    monkeypatch.setattr("app.market.regime.current_market_regime", lambda: {"market_regime": "NEUTRAL"})
    monkeypatch.setattr(claude_client, "is_configured", lambda: False)


def test_lessons_start_from_the_replay_evidence():
    status = lessons.default_statuses()
    assert status["market_below_vwap"] == "ACTIVE" and status["market_falling"] == "ACTIVE"
    assert status["late_entry"] == "ACTIVE" and status["gap_up_chase"] == "ACTIVE"
    assert status["extended_vwap"] == "WATCHING" and status["tight_stop"] == "WATCHING"


def test_a_lesson_activates_from_new_losses_and_retires_when_it_blocks_winners():
    chase = {"vs_vwap_pct": 2.0}
    fine = {"vs_vwap_pct": 0.3}
    losing = [{"context": chase, "r": -1.0}] * 12 + [{"context": fine, "r": 0.4}] * 20
    assert lessons.evaluate(losing)["extended_vwap"]["status"] == "ACTIVE"
    gap = {"gap_pct": 2.0}
    winners = [{"context": gap, "r": 1.0, "shadow": True}] * 60 + [{"context": {}, "r": 0.0}] * 20
    result = lessons.evaluate(winners)["gap_up_chase"]
    assert result["status"] == "RETIRED" and result["stats"]["blocked_shadow"]["n"] == 60


def test_market_below_vwap_means_standing_aside_without_ai(db, monkeypatch):
    """10 Dec 2026: every idea came while NIFTY was under its VWAP. That must not repeat."""
    user = _user(db)
    _rules_setup(monkeypatch, symbols=("BDL", "HAL"))
    monkeypatch.setattr(lessons, "market_context", lambda now, frame=None: DOWN_MARKET)
    called = []
    monkeypatch.setattr(claude_client, "is_configured", lambda: True)
    monkeypatch.setattr(claude_client, "structured", lambda *a, **k: called.append(1))
    out = engine.review(db, now=NOW, force=True)
    assert out["standing_aside"] and out["created"] == [] and sorted(out["shadows"]) == ["BDL", "HAL"]
    assert not called  # no AI spend while the market rule blocks everything
    assert all(i.shadow for i in db.query(models.TradeIdea))
    notes = db.query(models.Notification).filter_by(user_id=user.id, kind="agent").all()
    assert [n.title for n in notes] == ["Agent standing aside"]
    engine.review(db, now=NOW, force=True)  # still aside: no second notification
    assert db.query(models.Notification).filter_by(user_id=user.id, kind="agent").count() == 1
    today = engine.today(db, now=NOW)
    assert today["desk"]["state"] == "standing_aside" and today["ideas"] == []
    assert len(today["shadow_ideas"]) == 2


def test_a_stock_that_breaks_a_lesson_is_tracked_silently(db, monkeypatch):
    user = _user(db)
    gapped = _dossier()
    gapped["intraday"] = {**gapped["intraday"], "gap_pct": 2.4}
    _rules_setup(monkeypatch, dossier=gapped)
    out = engine.review(db, now=NOW, force=True)
    assert out["created"] == [] and out["shadows"] == ["ABC"]
    assert "gapped up" in out["rejected"][0]["reason"]
    idea = db.query(models.TradeIdea).one()
    assert idea.shadow and idea.evidence["blocked_by"] == ["gap_up_chase"]
    assert db.query(models.Notification).filter_by(user_id=user.id, kind="agent").count() == 0
    # shadows are tracked like real ideas, but quietly
    engine.track_idea(idea, _bars([(100.0, 100.1, 98.0, 98.5)], start="10:30"), NOW)
    assert idea.status == "STOPPED"


def test_at_most_two_new_ideas_per_review(db, monkeypatch):
    _rules_setup(monkeypatch, symbols=("AAA", "BBB", "CCC"))
    out = engine.review(db, now=NOW, force=True)
    assert len(out["created"]) == lessons.MAX_NEW_PER_REVIEW


def test_three_losses_stop_the_agent_for_the_day(db, monkeypatch):
    user = _user(db)
    for sym in ("L1", "L2", "L3"):
        db.add(_row(symbol=sym, status="STOPPED", result_r=-1.0))
    db.commit()
    _rules_setup(monkeypatch)
    assert engine.review(db, now=NOW, force=True) == {"skipped": "daily loss limit"}
    assert engine.review(db, now=NOW, force=True) == {"skipped": "daily loss limit"}
    notes = db.query(models.Notification).filter_by(user_id=user.id, kind="agent").all()
    assert [n.title for n in notes] == ["Agent stopped for today"]
    assert engine.today(db, now=NOW)["desk"]["state"] == "stopped"


def test_wrap_writes_post_mortems_and_reports_what_lessons_saved(db, monkeypatch):
    monkeypatch.setattr(lessons, "market_context", lambda now, frame=None: DOWN_MARKET)
    ctx = {"market_above_vwap": False, "market_slope_30m_pct": -0.1, "market_change_pct": 0.1, "time": "09:45"}
    db.add(_row(symbol="LOSS", status="STOPPED", result_r=-1.0, high_since_entry=100.1, evidence={"context": ctx}))
    db.add(_row(symbol="SHAD", status="STOPPED", result_r=-1.0, shadow=True, evidence={"context": ctx}))
    db.commit()
    out = engine.wrap(db, now=datetime(2026, 11, 3, 15, 35, tzinfo=IST))
    loss = db.query(models.TradeIdea).filter_by(symbol="LOSS").one()
    pm = loss.evidence["post_mortem"]
    assert any("NIFTY is below its VWAP" in r for r in pm)
    assert any("No follow-through" in r for r in pm)
    assert any("market turned against it" in r for r in pm)
    assert "held back 1 trade that would have made -1.00R" in out["summary"]
    record = engine.track_record(db, days=3650)
    assert record["triggered"] == 1 and record["held_back"]["trades"] == 1


def test_market_context_uses_completed_bars_only():
    idx = pd.date_range("2026-11-03 09:15", periods=30, freq="5min", tz=IST)
    close = [100 + (i * 0.1 if i < 12 else 1.1 - (i - 12) * 0.3) for i in range(30)]  # rises, then falls
    frame = pd.DataFrame({"Open": close, "High": [c + 0.05 for c in close], "Low": [c - 0.05 for c in close],
                          "Close": close, "Volume": 0}, index=idx)  # index volume is zero on Yahoo
    early = REAL_MARKET_CONTEXT(datetime(2026, 11, 3, 10, 0, tzinfo=IST), frame)
    assert early["as_of"] == "09:55" and early["above_vwap"] and early["slope_30m_pct"] > 0
    late = REAL_MARKET_CONTEXT(datetime(2026, 11, 3, 11, 30, tzinfo=IST), frame)
    assert not late["above_vwap"] and late["slope_30m_pct"] < 0
    assert REAL_MARKET_CONTEXT(datetime(2026, 11, 3, 9, 20, tzinfo=IST), frame) is None


# ---------------------------------------------------------------- IPO outlook

def _history():
    rows = []
    for i in range(40):
        strong = i % 2 == 0
        rows.append({"symbol": f"S{i}", "company": f"Co {i}", "segment": "Mainboard",
                     "listing_date": date(2025, 1, 1), "issue_price": 100.0, "offered_cr": 500.0,
                     "sub_total": 80.0 if strong else 1.5, "sub_qib": 150.0 if strong else 1.0,
                     "nifty_20d_pct": 1.0, "listing_gain_pct": 30.0 if strong else -6.0,
                     "day5_close_pct": 35.0 if strong else -10.0})
    return pd.DataFrame(rows)


def test_comparables_match_demand():
    frame = _history()
    hot = outlook.odds(outlook.comparables(frame, "Mainboard", 90.0, 160.0, 450.0, 1.0, k=10))
    cold = outlook.odds(outlook.comparables(frame, "Mainboard", 1.2, 0.8, 450.0, 1.0, k=10))
    assert hot["prob_listing_gain"] == 100.0 and hot["median_gain_pct"] == 30.0
    assert cold["prob_listing_gain"] == 0.0
    assert outlook.comparables(frame, "Mainboard", None, None, 450.0, 1.0).empty  # no demand data, no odds


def test_rules_verdicts():
    assert outlook._rules_verdict("APPLY", {"n": 25, "prob_listing_gain": 88.0, "median_gain_pct": 22.0},
                                  True)[0] == "APPLY"
    assert outlook._rules_verdict("APPLY", {"n": 25, "prob_listing_gain": 30.0, "median_gain_pct": -4.0},
                                  True)[0] == "AVOID"
    assert outlook._rules_verdict("APPLY", {"n": 0}, False)[0] == "WAIT_FOR_DATA"
    assert outlook._rules_verdict("LISTING", {"n": 25, "day5_better_than_open_pct": 70.0}, True)[0] == "HOLD_ON_LISTING"


def test_outlook_run_stores_and_resolves(db, monkeypatch):
    from models_ipo import IpoCompany
    company = IpoCompany(company_name="Hot Ltd", ticker=f"HOT{uuid.uuid4().hex[:4]}".upper(), sector="Tech",
                         industry="Software", listing_date=date(2026, 11, 10))
    db.add(company)
    db.commit()
    frame = _history()
    item = {"company_id": company.id, "company": "Hot Ltd", "symbol": "HOTX", "stage": "APPLY",
            "subscription": {"total": 90.0}, "comparable_odds": outlook.odds(
                outlook.comparables(frame, "Mainboard", 90.0, 160.0, 450.0, 1.0))}
    real_resolve = outlook.resolve_actuals
    monkeypatch.setattr(outlook, "build_inputs", lambda db, today: [item])
    monkeypatch.setattr(outlook, "resolve_actuals", lambda db: 0)
    out = outlook.run(db, now=NOW, use_ai=False)
    assert out["ipos"] == 1 and out["source"] == "rules"
    row = db.query(models.IpoOutlook).filter_by(company_id=company.id).one()
    assert row.verdict == "APPLY" and row.prob_listing_gain == 80.0  # k=25: 20 hot + 5 nearest cold
    # Once the IPO lists, its actual result is filled in from the history file.
    monkeypatch.setattr(outlook.history, "load", lambda: pd.DataFrame([{"symbol": "HOTX", "listing_gain_pct": 41.0}]))
    assert real_resolve(db) == 1
    record = outlook.track_record(db)
    assert record["by_verdict"][0] == {"verdict": "APPLY", "ipos": 1, "listed_higher_pct": 100.0,
                                       "avg_listing_gain_pct": 41.0}
    db.query(models.IpoOutlook).filter_by(company_id=company.id).delete()
    db.delete(company)
    db.commit()


# ---------------------------------------------------------------- API

def test_agent_and_outlook_api(monkeypatch):
    with TestClient(app) as client:
        email = f"api-{uuid.uuid4().hex[:8]}@example.com"
        client.post("/auth/register", json={"email": email, "password": "password123"})
        token = client.post("/auth/login", data={"username": email, "password": "password123"}).json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        today = client.get("/api/agent/today", headers=headers)
        assert today.status_code == 200 and "ideas" in today.json() and "ai" in today.json()
        assert client.get("/api/agent/track-record", headers=headers).status_code == 200
        assert client.put("/api/agent/alerts", json={"enabled": False}, headers=headers).json() == {"enabled": False}
        assert client.get("/api/agent/alerts", headers=headers).json() == {"enabled": False}
        assert client.post("/api/agent/run", headers=headers).status_code == 403  # admin only
        monkeypatch.setattr(outlook, "calibration", lambda: {"n": 0})
        assert client.get("/api/ipo/outlook", headers=headers).status_code == 200
        assert client.get("/api/agent/today").status_code == 401


def test_opted_out_users_get_no_agent_alerts(db):
    on, off = _user(db), _user(db)
    db.add(models.TradingSettings(user_id=off.id, agent_alerts=False))
    db.commit()
    recipients = engine._recipients(db)
    assert on.id in recipients and off.id not in recipients


def test_time_is_compared_in_ist():
    assert engine._hhmm("11:30") == time(11, 30)


def test_after_13_the_desk_stands_aside_without_calling_ai(db, monkeypatch):
    _rules_setup(monkeypatch)
    called = []
    monkeypatch.setattr(claude_client, "is_configured", lambda: True)
    monkeypatch.setattr(claude_client, "structured", lambda *a, **k: called.append(1))
    out = engine.review(db, now=datetime(2026, 11, 3, 13, 15, tzinfo=IST), force=True)
    assert out["standing_aside"] and out["created"] == [] and not called
