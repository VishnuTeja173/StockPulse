"""Practice account: cash, fills, charges, brackets, AMO, square-off, end of day and the API."""
import uuid
from datetime import datetime

import pandas as pd
import pytest
from fastapi.testclient import TestClient

import models
from app.core.errors import AppError
from app.core.timeutil import IST
from app.db.session import SessionLocal
from app.domains.practice import service
from app.main import app

OPEN = datetime(2026, 11, 3, 10, 30, tzinfo=IST)     # a Tuesday, market open
EVENING = datetime(2026, 11, 3, 20, 0, tzinfo=IST)   # market closed
NEXT_OPEN = datetime(2026, 11, 4, 9, 20, tzinfo=IST)
PRICES = {}


@pytest.fixture(scope="module", autouse=True)
def migrated():
    with TestClient(app):
        yield


@pytest.fixture(autouse=True)
def prices(monkeypatch):
    PRICES.clear()
    PRICES.update({"EXIDEIND": 400.0, "DIXON": 15000.0, "TCS": 4000.0})
    monkeypatch.setattr(service, "ltp", lambda symbol: PRICES[symbol])
    monkeypatch.setattr(service, "_bars_since", lambda symbol, since, now: pd.DataFrame(columns=["Open", "High", "Low", "Close"]))


@pytest.fixture
def db():
    session = SessionLocal()
    yield session
    session.close()


def _user(db):
    user = models.User(email=f"practice-{uuid.uuid4().hex[:8]}@example.com", hashed_password="x")
    db.add(user)
    db.commit()
    return user


def _bars(rows, start="10:31"):
    idx = pd.date_range(f"2026-11-03 {start}", periods=len(rows), freq="1min", tz=IST)
    return pd.DataFrame(rows, columns=["Open", "High", "Low", "Close"], index=idx)


def test_charges_match_published_rates():
    c = service.charges("SELL", "INTRADAY", 1000.0, 100)  # ₹1,00,000 turnover
    assert c["brokerage"] == 20.0 and c["stt"] == 25.0 and c["exchange"] == 2.97 and c["stamp_duty"] == 0.0
    d = service.charges("BUY", "DELIVERY", 1000.0, 100)
    assert d["brokerage"] == 0.0 and d["stt"] == 100.0 and d["stamp_duty"] == 15.0 and d["dp"] == 0.0
    assert service.charges("SELL", "DELIVERY", 1000.0, 100)["dp"] == 15.93


def test_new_user_starts_with_one_lakh(db):
    s = service.summary(db, _user(db))
    assert s["cash"] == 100000.0 and s["equity"] == 100000.0 and s["net_pnl"] == 0.0 and s["positions"] == []


def test_buy_then_sell_moves_cash_and_books_profit(db):
    user = _user(db)
    buy = service.place_order(db, user, symbol="EXIDEIND", side="BUY", product="DELIVERY", order_type="MARKET",
                              quantity=100, now=OPEN)
    assert buy.status == "FILLED" and buy.fill_price == 400.0
    s = service.summary(db, user)
    assert s["cash"] == pytest.approx(100000 - 40000 - buy.charges)
    assert s["positions"][0]["quantity"] == 100 and s["positions"][0]["avg_price"] == 400.0
    PRICES["EXIDEIND"] = 420.0
    s = service.summary(db, user)
    assert s["unrealized_pnl"] == 2000.0 and s["equity"] == pytest.approx(s["cash"] + 42000)
    sell = service.place_order(db, user, symbol="EXIDEIND", side="SELL", product="DELIVERY", order_type="MARKET",
                               quantity=60, now=OPEN)
    assert sell.realized_pnl == 1200.0 and sell.charges > 15.93  # STT + DP on a delivery sale
    s = service.summary(db, user)
    assert s["realized_pnl"] == 1200.0 and s["positions"][0]["quantity"] == 40
    assert s["net_pnl"] == pytest.approx(2000 - buy.charges - sell.charges, abs=0.01)


def test_no_short_selling_and_no_spending_money_you_do_not_have(db):
    user = _user(db)
    with pytest.raises(AppError, match="short selling"):
        service.place_order(db, user, symbol="TCS", side="SELL", product="DELIVERY", order_type="MARKET",
                            quantity=1, now=OPEN)
    with pytest.raises(AppError, match="Not enough cash"):
        service.place_order(db, user, symbol="DIXON", side="BUY", product="DELIVERY", order_type="MARKET",
                            quantity=7, now=OPEN)  # ₹1,05,000


def test_limit_order_holds_cash_and_fills_when_price_trades_through(db, monkeypatch):
    user = _user(db)
    order = service.place_order(db, user, symbol="TCS", side="BUY", product="DELIVERY", order_type="LIMIT",
                                quantity=10, price=3950.0, now=OPEN)
    assert order.status == "OPEN"
    acct = service.account(db, user)
    assert service.available_cash(db, acct) < 100000 - 39500
    monkeypatch.setattr(service, "_bars_since", lambda *a: _bars([(3990, 3995, 3960, 3970), (3965, 3970, 3940, 3945)]))
    service.match(db, now=datetime(2026, 11, 3, 10, 40, tzinfo=IST))
    db.refresh(order)
    assert order.status == "FILLED" and order.fill_price == 3950.0
    assert service.available_cash(db, service.account(db, user)) == service.account(db, user).cash


def test_stop_buy_trigger_must_be_above_the_price(db):
    with pytest.raises(AppError, match="above the last price"):
        service.place_order(db, _user(db), symbol="TCS", side="BUY", product="INTRADAY", order_type="SL",
                            quantity=1, trigger_price=3990.0, now=OPEN)


def test_bracket_order_places_stop_and_target_and_one_cancels_the_other(db, monkeypatch):
    user = _user(db)
    buy = service.place_order(db, user, symbol="EXIDEIND", side="BUY", product="INTRADAY", order_type="MARKET",
                              quantity=50, stop_loss=396.0, target=408.0, now=OPEN)
    legs = db.query(models.PracticeOrder).filter_by(parent_id=buy.id).all()
    assert sorted(o.order_type for o in legs) == ["LIMIT", "SL"] and len({o.oco_group for o in legs}) == 1
    monkeypatch.setattr(service, "_bars_since", lambda *a: _bars([(401, 409, 400, 408)]))
    service.match(db, now=datetime(2026, 11, 3, 10, 45, tzinfo=IST))
    legs = {o.order_type: o for o in db.query(models.PracticeOrder).filter_by(parent_id=buy.id)}
    assert legs["LIMIT"].status == "FILLED" and legs["LIMIT"].fill_price == 408.0
    assert legs["SL"].status == "CANCELLED"
    s = service.summary(db, user)
    assert s["realized_pnl"] == 400.0 and s["positions"][0]["quantity"] == 0 and s["win_rate"] == 100.0


def test_after_market_order_fills_at_the_next_open(db, monkeypatch):
    user = _user(db)
    order = service.place_order(db, user, symbol="TCS", side="BUY", product="DELIVERY", order_type="MARKET",
                                quantity=5, now=EVENING)
    assert order.status == "OPEN" and order.is_amo and order.session_date == "2026-11-04"
    service.match(db, now=datetime(2026, 11, 3, 10, 50, tzinfo=IST))  # not its day yet
    db.refresh(order)
    assert order.status == "OPEN"
    opening = pd.DataFrame([(4012.0, 4020.0, 4005.0, 4010.0)], columns=["Open", "High", "Low", "Close"],
                           index=pd.date_range("2026-11-04 09:15", periods=1, freq="1min", tz=IST))
    monkeypatch.setattr(service, "_bars_since", lambda *a: opening)
    service.match(db, now=NEXT_OPEN)
    db.refresh(order)
    assert order.status == "FILLED" and order.fill_price == 4012.0


def test_intraday_positions_are_squared_off_and_day_orders_expire(db):
    user = _user(db)
    service.place_order(db, user, symbol="EXIDEIND", side="BUY", product="INTRADAY", order_type="MARKET",
                        quantity=10, now=OPEN)
    service.place_order(db, user, symbol="TCS", side="BUY", product="DELIVERY", order_type="LIMIT",
                        quantity=1, price=3900.0, now=OPEN)
    PRICES["EXIDEIND"] = 397.0
    service.square_off(db, now=datetime(2026, 11, 3, 15, 20, tzinfo=IST))
    pos = db.query(models.PracticePosition).filter_by(user_id=user.id, symbol="EXIDEIND").one()
    assert pos.quantity == 0 and pos.realized_pnl == -30.0
    service.end_of_day(db, now=datetime(2026, 11, 3, 15, 40, tzinfo=IST))
    limit = db.query(models.PracticeOrder).filter_by(user_id=user.id, symbol="TCS").one()
    assert limit.status == "EXPIRED"
    assert db.query(models.PracticeSnapshot).filter_by(user_id=user.id, date="2026-11-03").count() == 1


def test_reset_starts_over(db):
    user = _user(db)
    service.place_order(db, user, symbol="EXIDEIND", side="BUY", product="DELIVERY", order_type="MARKET",
                        quantity=10, now=OPEN)
    s = service.reset(db, user)
    assert s["cash"] == 100000.0 and s["positions"] == [] and s["reset_count"] == 1


def test_agent_idea_becomes_a_sized_bracket_order(db, monkeypatch):
    monkeypatch.setattr(service.calendar, "now_ist", lambda: OPEN)
    user = _user(db)
    idea = models.TradeIdea(session_date="2026-11-03", symbol="EXIDEIND", status="ACTIVE", entry_type="NOW",
                            entry=400.0, stop=380.0, target1=420.0, valid_until="11:30", confidence=60)
    db.add(idea)
    db.commit()
    [order] = service.order_from_idea(db, user, idea)  # no target 2: one order
    assert order.quantity == 50  # a stop-out loses 1% of ₹1,00,000: ₹1,000 / ₹20 per share
    assert order.status == "FILLED" and order.stop_loss == 380.0 and order.target == 420.0
    idea.stop = 399.0  # a ₹1 stop would size 1,000 shares: capped at a quarter of the account instead
    second = _user(db)

    def qty():
        return sum(o.quantity for o in service.order_from_idea(db, second, idea))
    assert qty() == 62
    assert qty() == 62  # so a second idea still gets a full position
    qty(), qty()
    assert qty() < 62  # the fifth is limited by the cash left


def test_agent_idea_books_half_at_target_1_and_moves_the_stop_to_entry(db, monkeypatch):
    monkeypatch.setattr(service.calendar, "now_ist", lambda: OPEN)
    user = _user(db)
    idea = models.TradeIdea(session_date="2026-11-03", symbol="EXIDEIND", status="ACTIVE", entry_type="NOW",
                            entry=400.0, stop=380.0, target1=420.0, target2=450.0, valid_until="11:30", confidence=60)
    db.add(idea)
    db.commit()
    first, rest = service.order_from_idea(db, user, idea)
    assert (first.quantity, first.target, rest.quantity, rest.target) == (25, 420.0, 25, 450.0)
    monkeypatch.setattr(service, "_bars_since", lambda *a: _bars([(401, 421, 401, 420)]))
    service.match(db, now=datetime(2026, 11, 3, 10, 45, tzinfo=IST))
    rest_stop = db.query(models.PracticeOrder).filter_by(parent_id=rest.id, order_type="SL").one()
    assert rest_stop.status == "OPEN" and rest_stop.trigger_price == 400.0  # moved up from 380
    monkeypatch.setattr(service, "_bars_since", lambda *a: _bars([(419, 419, 395, 396)]))
    service.match(db, now=datetime(2026, 11, 3, 11, 0, tzinfo=IST))
    assert rest_stop.status == "FILLED" and rest_stop.fill_price == 400.0
    s = service.summary(db, user)
    assert s["realized_pnl"] == 500.0 and s["positions"][0]["quantity"] == 0  # +₹20 x 25 on half, ₹0 on the rest


def test_register_creates_the_practice_account_and_api_trades(monkeypatch):
    email = f"newbie-{uuid.uuid4().hex[:6]}@example.com"
    monkeypatch.setattr(service.calendar, "now_ist", lambda: OPEN)
    with TestClient(app) as client:
        token = client.post("/auth/register", json={"email": email, "password": "password123",
                                                    "display_name": "New"}).json()["access_token"]
        h = {"Authorization": f"Bearer {token}"}
        acct = client.get("/api/practice/account", headers=h).json()
        assert acct["cash"] == 100000.0
        pv = client.post("/api/practice/orders/preview", headers=h,
                         json={"symbol": "TCS", "side": "BUY", "product": "DELIVERY", "quantity": 5}).json()
        assert pv["value"] == 20000.0 and pv["charges"]["total"] > 0
        r = client.post("/api/practice/orders", headers=h, json={"symbol": "TCS", "side": "BUY", "product": "DELIVERY",
                                                                  "order_type": "MARKET", "quantity": 5})
        assert r.status_code == 201 and r.json()["order"]["status"] == "FILLED"
        assert client.get("/api/practice/history", headers=h).json()["trades"][0]["symbol"] == "TCS"
        bad = client.post("/api/practice/orders", headers=h, json={"symbol": "TCS", "side": "SELL",
                                                                    "order_type": "MARKET", "quantity": 50})
        assert bad.status_code == 422
