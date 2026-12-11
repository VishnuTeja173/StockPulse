"""Replay a day's agent calls through a fresh ₹1,00,000 practice account, minute by minute, on real 1-minute bars.

    curl -H "Authorization: Bearer $TOKEN" $API/api/agent/today > today.json
    python scripts/practice_replay.py today.json            # the ideas the agent sent
    python scripts/practice_replay.py today.json --shadow   # plus the ones its lessons held back

Each idea goes through "Practice trade this" (order_from_idea) at the minute it was published, then the
practice engine matches its orders every minute until the 15:20 square-off. Uses a throwaway SQLite database.
Yahoo keeps about 7 days of 1-minute bars, so run it within a week.
"""
import json
import os
import sys
import tempfile
from datetime import datetime, time, timedelta, timezone

os.environ["DATABASE_URL"] = "sqlite:///" + os.path.join(tempfile.mkdtemp(), "replay.db").replace("\\", "/")
os.environ.update(APP_ENV="test", SCHEDULER_ENABLED="false", BOOTSTRAP_IPO_DATA="false", GEMINI_API_KEY="")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pandas as pd  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import models  # noqa: E402
from app.core.timeutil import IST  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.domains.practice import service  # noqa: E402
from app.main import app  # noqa: E402
from app.market import calendar, data_provider  # noqa: E402

data = json.load(open(sys.argv[1], encoding="utf-8"))
with_shadow = "--shadow" in sys.argv
day = datetime.fromisoformat(data["session_date"]).date()
ideas = list(data["ideas"]) + (list(data["shadow_ideas"]) if with_shadow else [])
for i in ideas:
    i["t"] = datetime.fromisoformat(i["created_at"].replace("Z", "")).replace(tzinfo=timezone.utc).astimezone(IST)
ideas.sort(key=lambda i: i["t"])

BARS = {}
for s in {i["symbol"] for i in ideas}:
    b = data_provider.intraday(s, period="5d", interval="1m")
    BARS[s] = b[b.index.date == day]
CLOCK = {"now": None}


def done(symbol, now):
    b = BARS[symbol]
    return b[b.index + pd.Timedelta(minutes=1) <= now]


service.ltp = lambda s: round(float(done(s, CLOCK["now"])["Close"].iloc[-1]), 2)
service._bars_since = lambda s, since, now: (lambda b: b[b.index + pd.Timedelta(minutes=1) > since])(done(s, now))
calendar.now_ist = lambda: CLOCK["now"]
service.notify = lambda *a, **k: None


def utc_naive(t):
    return t.astimezone(timezone.utc).replace(tzinfo=None)


with TestClient(app):
    db = SessionLocal()
    user = models.User(email="replay.demo@example.com", hashed_password="x")
    db.add(user)
    db.commit()
    service.account(db, user)
    db.commit()
    placed = {}
    t = calendar.as_ist(datetime.combine(day, time(9, 16)))
    end = calendar.as_ist(datetime.combine(day, time(15, 20)))
    while t <= end:
        CLOCK["now"] = t
        for i in ideas:
            if i["id"] in placed or not (i["t"] <= t < i["t"] + timedelta(minutes=1)):
                continue
            idea = models.TradeIdea(session_date=data["session_date"], symbol=i["symbol"], name=i["name"],
                                    status="WATCHING", entry_type=i["entry_type"], setup=i["setup"],
                                    entry=i["entry"], stop=i["stop"], target1=i["target1"], target2=i["target2"],
                                    shadow=False, source="rules")
            db.add(idea)
            db.flush()
            try:
                service.order_from_idea(db, user, idea)
                placed[i["id"]] = True
            except Exception as exc:  # noqa: BLE001
                placed[i["id"]] = None
                print(f"{t:%H:%M} {i['symbol']}: NOT PLACED - {getattr(exc, 'message', exc)}")
        for o in db.query(models.PracticeOrder).all():  # orders are stamped with the real clock: use the replay's
            if o.created_at > utc_naive(t):
                o.created_at = utc_naive(t)
            if o.filled_at and o.filled_at > utc_naive(t):
                o.filled_at = utc_naive(t)
        db.commit()
        if t < end:
            service.match(db, t)
        t += timedelta(minutes=1)
    service.square_off(db, end)
    for o in db.query(models.PracticeOrder).all():
        if o.filled_at and o.filled_at > utc_naive(end):
            o.filled_at = utc_naive(end)
    db.commit()

    print(f"\nPractice replay for {day} ({'including held-back ideas' if with_shadow else 'ideas the agent sent'})")
    rows = []
    for i in ideas:
        if not placed.get(i["id"]):
            continue
        orders = db.query(models.PracticeOrder).filter(models.PracticeOrder.symbol == i["symbol"],
                                                       models.PracticeOrder.status == "FILLED").all()
        buys = [o for o in orders if o.side == "BUY"]
        sells = [o for o in orders if o.side == "SELL"]
        qty = sum(o.quantity for o in buys)
        exits = ", ".join(f"{o.quantity}@{o.fill_price} " + ("square-off" if o.source == "square_off" else
                          "target" if o.order_type == "LIMIT" else "stop") for o in sells)
        gross = sum(o.realized_pnl or 0 for o in sells)
        ch = sum(o.charges or 0 for o in orders)
        rows.append(dict(time=f"{i['t']:%H:%M}", symbol=i["symbol"], held_back=i["shadow"], qty=qty,
                         buy=round(sum(o.fill_price * o.quantity for o in buys) / qty, 2), exits=exits,
                         gross=round(gross, 2), charges=round(ch, 2), net=round(gross - ch, 2), agent_r=i["result_r"]))
    df = pd.DataFrame(rows)
    print(df.to_string(index=False))
    s = service.summary(db, user, with_prices=False)
    print(f"\nStart ₹1,00,000 -> cash ₹{s['cash']:,.2f}; net P&L ₹{s['cash'] - 100000:+,.2f}; "
          f"gross ₹{df.gross.sum():+,.2f}, charges ₹{df.charges.sum():,.2f}; "
          f"wins {int((df.net > 0).sum())}/{len(df)}")
