# StockPulse user guide

StockPulse is a personal workspace for the Indian stock market (NSE). It brings together the things you'd otherwise do across five tabs and a spreadsheet:

- tracking your portfolio;
- watching stocks and setting alerts;
- researching companies and IPOs;
- practising intraday trades with **paper money**.

**Open it:** https://stock-pulse-green.vercel.app

> **Important:** StockPulse is for research and practice. Trading is **paper only**: no real orders are ever placed. Prices come from Yahoo Finance and can be a few minutes late. Nothing in the app is investment advice; always confirm with your broker before you act.

The screenshots use a demo account with sample data. A printable version is in [StockPulse-User-Guide.pdf](StockPulse-User-Guide.pdf).

---

## Contents

1. [Getting started](#1-getting-started)
2. [Finding your way around](#2-finding-your-way-around)
3. [Home: the daily dashboard](#3-home-the-daily-dashboard)
4. [Invest: portfolio, watchlist and alerts](#4-invest-portfolio-watchlist-and-alerts)
5. [Trade: practise intraday trading with paper money](#5-trade-practise-intraday-trading-with-paper-money)
6. [Research: stocks, screener and IPOs](#6-research-stocks-screener-and-ipos)
7. [Notifications](#7-notifications)
8. [Settings](#8-settings)
9. [Admin (owner only)](#9-admin-owner-only)
10. [Using it on your phone](#10-using-it-on-your-phone)
11. [Glossary](#11-glossary)
12. [FAQ](#12-faq)

---

## 1. Getting started

![Login page](img/01-login.png)

1. Open the app and click **Create an account**. Enter your email and a password of at least 8 characters.
2. You're signed in straight away, and you stay signed in on that device for 7 days.
3. Make the app yours in about five minutes:
   - add your holdings in **Portfolio**;
   - add a few stocks you follow to **Watchlist**;
   - create one or two **Alerts**;
   - check the paper-trading **risk rules** in **Settings** before your first practice trade.

---

## 2. Finding your way around

The sidebar groups everything into four areas:

| Area | What's in it | Use it for |
|---|---|---|
| **Home** | Dashboard | A morning overview: market mood plus your holdings |
| **Invest** | Portfolio, Watchlist, Alerts | Your long-term money |
| **Trade** | Scanner, Planner, Time Machine, Journal | Practising intraday trades safely |
| **Research** | Stocks, Screener, IPOs, IPO Momentum | Looking into a company before you decide |

The top bar is always available:

- **Search** (top left): type a symbol or company name and jump straight to that stock's page.
- **Market status** (top right): open, closed, holiday or weekend, in Indian time.
- **Bell:** new notifications, with an unread count.

![Symbol search](img/02b-search.png)

---

## 3. Home: the daily dashboard

![Dashboard](img/02-dashboard.png)

**What you see**
- **NIFTY 50, NIFTY BANK and India VIX**, with today's change.
- **Market regime:** one word for the market's mood, worked out from NIFTY's trend and VIX:
  - **STRONG** and **POSITIVE**: a supportive market;
  - **NEUTRAL**: mixed;
  - **WEAK** and **STRESSED**: be careful.
- **Your portfolio totals:** value, invested, profit or loss, and return.
- **A card for each holding** showing:
  - live price and P&L;
  - a short AI read of the latest news;
  - an action tag (**HOLD**, **CONSIDER BOOKING PROFIT** or **REVIEW POSITION**), sentiment and a risk level;
  - the headlines behind it (click **8 headlines**).

**Why it helps:** in one minute each morning you know whether the market is calm or nervous, how your money is doing, and which holding has news worth reading.

> The AI summary uses Google Gemini. When Gemini is busy, the card says "AI analysis unavailable" and shows the plain numbers instead. Click **Refresh** later.

---

## 4. Invest: portfolio, watchlist and alerts

### Portfolio

![Portfolio](img/03-portfolio.png)

Every holding at live NSE prices:
- quantity, average buy price and last traded price (LTP);
- today's move, current value and profit or loss;
- **weight**: how much of your portfolio each stock is.

**How to use it**
- Click **Add holding**, search the stock, and enter the quantity and your average buy price.
- Use the **pencil** to edit a holding (for example after buying more) and the **bin** to remove it.

![Add a holding](img/03b-add-holding.png)

**Why it helps:**
- You see your real return without a spreadsheet.
- The weight column shows when one stock has quietly become too large a part of your money.

### Watchlist

![Watchlist](img/04-watchlist.png)

Stocks you're interested in but don't own yet. Each row shows the price, today's move and the 52-week range, plus **your own note** (for example "wait for a pullback to the 50-day average").

**How to use it**
- Add a stock with the search box. Click the note to edit it.
- **MOVING** marks a stock that's making an unusual move today.
- The **bell** icon creates an alert for that stock, and the **bin** removes it.

**Why it helps:** it keeps your ideas and the reason behind each one in one place, so you remember *why* you were watching a stock.

### Alerts

![Alerts](img/05-alerts.png)

Alerts are checked **on the server every 2 minutes during market hours, even when the app is closed**. When one fires, it appears in your notifications. If you've enabled push, it also arrives on your phone.

| Alert type | Fires when | Example |
|---|---|---|
| Price rises above | The price goes over your value | Breakout above a recent high |
| Price falls below | The price drops under your value | Support breaks |
| Day move beyond ±% | The stock moves more than X% today, up or down | A big move on the day |
| Holding P&L reaches % | Your profit or loss on a holding reaches X% | "Consider booking profit at +10%" |
| Reminder at a time (IST) | That time arrives | "Review open trades at 14:45" |
| Opening bell (09:15 IST) | The market opens | A daily start-of-day nudge |

**How to use it**
1. Under **New alert**, pick the type, the stock and the value, and add an optional note.
2. Turn on **Repeat** if it should fire again later; otherwise it fires once.
3. Use **Pause** or **Delete** on each row. **Check now** runs the check immediately.

When you approve a paper trade, StockPulse also creates **plan alerts** for its stop, target and 15:15 square-off.

---

## 5. Trade: practise intraday trading with paper money

The Trade area follows a disciplined routine borrowed from professional day traders:

**Scan → Plan → Test the odds → Size → Risk check → Paper order → Journal**

Everything uses the real NSE session:
- trading runs **09:15–15:30 IST**;
- new entries are allowed only **between 09:30 and 15:00**;
- open positions are **closed automatically at 15:15**;
- prices move in **₹0.05 ticks**.

The banner at the top of each Trade page tells you whether the entry window is open.

### Practice account: ₹1,00,000 to trade with

**Trade → Practice account** gives every user **₹1,00,000 of virtual money** to buy and sell NSE stocks at real prices. It works like a real broker account:
- **Orders:**
  - **Market** orders fill at the last price.
  - **Limit** orders fill when the price trades at your limit or better.
  - **Stop-loss** orders trigger when the price touches your trigger. A buy trigger must be above the current price and a sell trigger below it.
- **Stop-loss and target on a buy:** when the buy fills, both exit orders are placed for you. Whichever fills first cancels the other.
- **Products:**
  - **Delivery (CNC):** kept overnight as holdings.
  - **Intraday (MIS):** squared off automatically at **15:20**.
- **After hours:** orders placed while the market is closed become **after-market orders (AMO)** and fill at the next session's opening price. Unfilled day orders expire at the close.
- **Money:** you can't spend more cash than you have, because open buy orders hold back their money. You can't sell shares you don't own (no short selling).
- **Charges** are applied to every fill at discount-broker rates: brokerage (₹20 or 0.03% intraday, free for delivery), STT, exchange fees, SEBI fees, stamp duty, GST, and DP charges when delivery shares are sold. The order form shows the charges and the total before you place an order.

The top of the page shows:
- your **account value** and **overall P&L** (against ₹1,00,000, after charges);
- **today's P&L**;
- **cash** and **invested** amounts, with **unrealized P&L** on open positions;
- **booked P&L**, total charges and your win rate.

The tabs show **positions** (with an **Exit** button), **open orders** (cancel any of them), **all orders**, and **P&L history**: a daily account-value chart and booked profit by day. **Start over** resets the account to ₹1,00,000.

On the **AI Agent** page, **Practice trade this** trades an idea in your practice account the way the agent plans it: two intraday orders, each with the stop-loss attached. Half the shares sell at target 1 and the rest at target 2, and when target 1 fills, the stop on the rest moves up to your entry price. It is sized so that a stop-out costs about 1% of your account, and no single idea uses more than a quarter of the account, so you can follow several ideas on the same day.

Prices come from Yahoo Finance and can be a few minutes late. Leverage, partial fills and T+1 settlement are not simulated.

### AI agent: ideas all day, with entry and exit points

![AI trading agent](img/24-agent.png)

**Trade → AI Agent** watches the market for you through the whole session and tells you when there is something worth trading.
- **09:20, morning brief:** the market mood, what kind of day it looks like, and the stocks worth watching once the opening range completes.
- **09:30–14:45, every 15 minutes:** the agent takes the scanner's best candidates and reads each one like a trader would: trend on the 5-minute, 15-minute and daily charts, the opening range, VWAP, support and resistance, candle patterns, volume, and the news. Most of the time it decides to **wait**. When a setup is clean it posts an **idea**.
- **Each idea** gives you:
  - **Entry:** *Buy above* (a breakout), *Buy on dip to* (a pullback) or *Bought at* (enter now), and a time after which the idea expires if it has not triggered;
  - **Stop loss**, **Target 1** (book half there) and **Target 2** (for the rest), with the reward in multiples of the risk (**R**);
  - **Confidence:** the agent's estimate that target 1 comes before the stop;
  - **Past replays:** how often the same plan reached its target first in the Time Machine;
  - **Show analysis:** why, how to trade it step by step, what would cancel it, the risks, and what the news means.
- **Tracking:** every 2 minutes the agent checks each idea and notifies you when the entry triggers, target 1 is hit (book half, move the stop to your entry), target 2 or the stop is hit, the idea expires, or 15:15 arrives.
- **Practice trade this** places the idea in your practice account: half exits at target 1, the rest at target 2, with the stop moved to your entry after target 1. It is sized so a stop-out costs about 1% of the account (at most a quarter of the account per idea).
- **Agent activity** shows every review: which stocks it looked at, what it decided and why, and any idea it rejected because a level did not check out.
- **Track record** shows the agent's real results over the last 90 days, including whether higher confidence actually wins more often.

Use the **Notify me** switch to turn the agent's notifications on or off.

#### How the agent learns from its losses

The agent keeps a list of **lessons** (open the **Lessons learned** tab). Each lesson is a condition that has lost money in the past, such as *"NIFTY is below its VWAP"*, with the record behind it: how trades that broke it did, compared with trades that didn't.
- **Enforced** lessons are checked on every idea. An idea that breaks one is **not sent to you**.
- When a lesson applies to the whole desk (the market is weak, or it is after 13:00), the agent **stands aside**. It makes no AI calls, sends one notification, and the page shows a yellow *Standing aside* banner with the NIFTY numbers. It tells you again when conditions clear.
- After **3 losing trades in a day** it stops sending new ideas for that day, so a bad day stays small.
- It sends **at most 2 new ideas per review**.
- **After the close**, every losing trade gets a **What went wrong** note: which lesson it broke, whether the breakout failed straight away, and whether the market turned against it. Every lesson is then re-scored on the last 60 days of trades.
- Ideas held back by a lesson are still **tracked quietly**, as if you had taken them. The **Track record** tab shows what they would have made. If held-back trades start winning, the lesson is **retired**. If a *watching* lesson keeps losing, it becomes **enforced**.

The starting lessons came from replaying the agent on 60 days of real 5-minute data (Sep–Dec 2026). Before the lessons it won 39.8% of 452 trades at about 0R each. With them it won 50% of 260 trades at +0.17R each, and its worst day fell from −8R to −4.6R. On 10 Dec 2026, when all 8 of its ideas lost, it would have stood aside all day.

> Every price the agent gives is checked against the computed chart data before you see it, and every idea has a stop. It is decision support for paper trading, not advice: if you trade an idea for real, place the stop with your broker.

### Scanner: find today's candidates

**Live ranking** scores the whole NIFTY 200 on its position against the opening range, VWAP and moving averages, and on volume. While the market is open it refreshes every minute; use **Rescan** to force a fresh scan.
- **STRONG** names are above all three with good volume; **WEAK** names are below them;
- the **WHY** column says what triggered the signal.

![Scanner: live ranking](img/07-scanner-live.png)

**ORB breakouts** finds stocks whose first completed 5-minute close broke above the **opening range** (the high of the first 15 minutes). That's the classic "opening-range breakout" setup. Each row shows the planned entry, stop and target.

![Scanner: ORB breakouts](img/08-scanner-orb.png)

**Daily setups** scans daily charts for:
- a **20-day closing-high breakout**;
- a **bull flag**;
- a stock that **reclaimed its 20-day average**;
- **oversold** stocks (RSI under 30) and **oversold bounces**.

Very cheap or illiquid stocks are filtered out.

![Scanner: daily setups](img/08b-scanner-daily.png)

Click any row to open it in the Planner.

### Planner: turn an idea into a plan

![Planner](img/09-planner.png)

1. Pick a stock, then choose:
   - the **setup**: opening-range breakout, or a break of your own price level;
   - the **opening range**: 5 to 60 minutes;
   - the **target**: in multiples of your risk, for example 2R;
   - the **stop rule**: opening-range midpoint, opening-range low, percent under entry, ATR multiple, or your own price.
2. Click **Analyze**. You'll see:
   - **The chart:** entry, stop and target lines, the opening-range high and low, and VWAP.
   - **The status:** *TRIGGERED* (the setup happened today) or *WATCHING / FORMING*, and whether it's still **actionable** inside the entry window.
   - **The numbers:** trigger level, entry, stop, target, risk per share and reward-to-risk.
3. Check the **Size & risk gate** on the right. The share count is the **smallest of four limits**:
   - your maximum loss per trade;
   - the maximum position as a percentage of equity;
   - the maximum order value;
   - the cash you have free.

   The risk gate then checks every rule in Settings and shows **PASS**, or exactly which rule failed.
4. Optionally run **Replay 10,000 sessions** (the Time Machine, below).
5. Add a journal note ("why this trade?") and click **Create paper order**. Approving the order re-checks everything. After that, stops and targets are monitored every minute.

**Why it helps:** the plan, the size and the risk check are decided *before* you enter, so emotion doesn't size the trade. The headlines below the chart flag corporate actions and news.

### Time Machine: test the odds before you trade

![Time Machine](img/10-timemachine.png)

The Time Machine replays your exact plan (entry, stop and target) through **10,000 simulated sessions** built from the stock's last ~60 days of 5-minute bars. It then compares the result with the **break-even win rate** for your reward-to-risk. At 2R you need to win just over 33% of decided trades to break even.

- **The verdict:**
  - **STRONG TARGET** / **LEANS TARGET**: the target came first clearly / somewhat more often than break-even needs;
  - **COIN FLIP**: within 5 points of break-even, too close to call;
  - **LEANS STOP** / **STRONG STOP**: the stop came first more often than you can afford;
  - **UNDECIDED**: almost nothing reached the stop or the target before 15:15.
- **Target first / Stop first / Neither:** how often each happened before 15:15.
- **Price fan:** the likely price path after entry, with the median, the middle 50% and the 5–95% band.
- **Close at flat-by:** the spread of closing prices at 15:15.
- **The same rule on past sessions:** what actually happened each day the same ORB rule triggered.

**Why it helps:** it shows whether a setup has historically paid on *this* stock before you risk anything. It replays past behaviour; it isn't a forecast.

### Journal: learn from every trade

![Journal](img/11-journal.png)

Every closed paper trade, with the numbers that tell you whether your approach works:

| Number | What it tells you |
|---|---|
| Trades, win rate | How many trades you've taken and how many made money |
| Avg R, expectancy | Average result in units of risk. Above 0 means the approach makes money over time |
| Profit factor | Rupees won ÷ rupees lost. Above 1.5 is healthy |
| Net P&L, max drawdown | Total result and the worst losing streak |

- The **equity curve** shows your paper account trade by trade.
- **Breakdown** splits results by setup, stop rule, exit reason (TARGET, STOP, FLAT_BY or MANUAL) and entry hour. That's where you find what works for *you*.
- **Export CSV** downloads everything.

---

## 6. Research: stocks, screener and IPOs

### Stocks

![Stock research](img/12-research.png)

Search any NSE stock (22 indices are covered), or pick one from your watchlist or the most-traded list.

![Stock detail](img/13-stock-detail.png)

Each stock page has:
- **a price chart** (1 month to 2 years) with EMA 9/21 and 20/50/200-day averages;
- **technicals:**
  - RSI (Wilder) and MACD;
  - volume against the 20-day average;
  - moving-average alignment, golden or death cross, and Bollinger bands;
  - pivot levels (S3–R3) and a 0–100 setup score;
- **an AI technical read** and the **latest headlines**, tagged (results, corporate action and so on);
- **Watch**, **Alert** and **Plan a trade** buttons to act on what you see.

### Screener: moving-average convergence

![Screener](img/14-screener.png)

The screener finds stocks whose moving averages have **bunched together**. That's often a "coiled spring" before a trend move. The spread is the gap between the highest and the lowest of the chosen averages, as a percentage of the lowest.

1. Choose the averages and a universe. The defaults are MA20, MA50 and MA200 over **All stocks** (about 500 NSE stocks); you can narrow it to an index such as NIFTY 50.
2. Set the maximum spread between the averages (default 5%). If you also want the price sitting on the averages, fill in **Max price distance**; leave it empty to skip that check.
3. Click **Run screener**. The first run downloads history and takes up to a minute; results are cached for 15 minutes.

#### Confidence, verdict and exit level for every match

A convergence on its own is close to a coin flip. Across about 3,300 MA20/50/200 convergences in NSE stocks (Dec 2021 to Dec 2026):
- about half were higher three months later, with a median move of about +1%;
- the typical one **dipped about 8% on the way**, even among those that ended higher.

So every match is checked against a short **checklist** that, in that history, separated better setups from worse ones in both the early and the recent years:
- **+1 each:** the 50-day average is rising; the 200-day average is rising; the price is within 10% of its 52-week high.
- **−1 each:** the price is more than 25% below its 52-week high; RSI is under 45; the averages are squeezed within 2% (often a stalled stock).

The table shows each match's:
- **Verdict:**
  - **Consider:** one of the better setups (score 2 or more).
  - **Watch:** an average setup.
  - **Wait:** the price is already under its exit level.
  - **Avoid:** setups like this were more often lower three months later.
- **Confidence:** the share of past setups with the same score that were **higher three months later**, over the **last two years**. It moves with the market, so in a weak year every bucket is lower.
- **Exit below:** the price at which to sell.

Click **Why** to see the checklist, the odds from past setups and the exit plan.

**The exit rule:** sell on a **daily close more than 1% below the 50-day average**. In the study it kept losses smallest: the worst 5% of outcomes were about −7% instead of about −21% for simply holding three months. Check it after the close, not during the day.

> I tried fitted models as well (nearest neighbours, logistic regression). Tested on later data, they did no better than the plain average, so the screener uses the simple checklist.

#### Already own a stock? Check when to exit

In **Already own one? Check when to exit**, pick the stock, enter your buy price and, optionally, the date you bought. You get:
- **Hold:** the price is above its 50-day average.
- **Caution:** the price is close to the exit level.
- **Exit:** the last close is below the exit level.

It also shows your profit or loss, the exact exit price and what you would make or lose at that price. For example, on 10 Dec 2026 DIXON closed at ₹12,550, just above its exit level of ₹12,503. A close below that is the signal to sell.

### IPOs

![IPO list](img/15-ipo-list.png)

Mainboard and SME IPOs from 2024 onwards, with live open and upcoming issues from NSE.

![IPO outlook](img/25-ipo-outlook.png)

**IPO outlook: should you apply?** sits at the top of the IPO page and updates at 08:45, 13:45 and 18:45 IST. For every IPO that is open, about to open, or listing today it shows:
- **Subscribed:** the live subscription from NSE, in total and by investor category. Demand from institutions (**QIB**) is the strongest single signal.
- **Similar IPOs listed higher:** of the past NSE IPOs most like this one (same segment, similar demand and size, similar market mood), the share that opened above the issue price. This is the confidence number, and it comes from what actually happened, not from a guess.
- **Median listing gain** with the middle half of outcomes, the share that gained **10% or more**, and the median **day-5** result for short holds.
- A **verdict**: *Apply*, *Apply for listing gain*, *Neutral*, *Avoid*, or *Wait for subscription data* (bidding has not started or is in its first hours). On listing day: *hold part* or *book at the open*.
- **Plan, risks and comparable IPOs** lists the actual past IPOs the odds came from.

The most informative moment is the **last bidding day around 13:45**, when the subscription is close to final and you can still apply before 5 pm.
- Filter by phase (**Open, Upcoming, Listing today, Listed**) or by segment, sort the list, or search by name or sector.
- **Score** is a fundamentals score; **Research** is the overall label (for example *WATCH* or *NEUTRAL*).
- **Buy %** is the app's estimated conviction, out of 100.

![IPO detail](img/16-ipo-detail.png)

Click an IPO for the full picture:
- **Buy % & sentiment:**
  - estimated buy conviction for **subscribing** and for **buying after listing**;
  - a suggested maximum allocation of your IPO budget;
  - news and social sentiment.
  - Click **Run live analysis** to refresh it with today's price and technicals.
- **Listing day:** the listing-day decision rules.
- **Scores:** the breakdown of the fundamentals score.
- **Financials:** revenue, profit and cash-flow history.
- **Issue & shareholding:** issue size, fresh issue and offer for sale, subscription, and promoter holding.
- **Backtest:** how similar past IPOs performed.

Lower-confidence data is flagged in red, and the suggested size is capped.

### IPO Momentum

![IPO momentum](img/17-ipo-momentum.png)

A short-term view of new listings. For IPOs about to list (and the last few that did), it estimates the chance of a **20% / 30% / 40% / 50% gain within 30 days**. The estimate uses subscription quality, issue structure, valuation, the market regime and similar past IPOs. Each card lists the reasons for (green) and against (red).

The **2024 benchmark** tab shows how the model would have scored the 2024 IPOs against what actually happened.

---

## 7. Notifications

![Notifications](img/06-notifications.png)

Fired alerts, paper-trade fills and exits, and triggered setups you're watching all land here, and the bell shows how many are unread. Click a notification to jump to the stock or trade.

---

## 8. Settings

![Settings](img/18-settings.png)

- **Profile:** the display name used on the dashboard.
- **Paper-trading risk rules:** the limits the risk gate enforces on every paper order:

  | Rule | Default | Meaning |
  |---|---|---|
  | Paper account equity | ₹1,00,000 | Your practice account size; sizing uses it |
  | Max loss per trade | ₹1,000 | The most one trade may lose if the stop is hit |
  | Max daily loss | ₹3,000 | Stops new entries for the day once reached |
  | Max entries per day / orders per day | 3 / 10 | Prevents over-trading |
  | Max position % / cash buffer % | 75% / 10% | Caps any single position and keeps cash free |
  | Min / max order | ₹500 / ₹75,000 | Order value limits |
  | Min reward:risk | 1 | Plans below this are refused |
  | Min trigger volume | 0 (off) | Requires the breakout bar to have above-average volume |
  | Entry window, flat-by | 09:30–15:00, 15:15 | When entries are allowed and when positions are closed |
  | Blocked symbols | none | Stocks you never want to trade |
  | Regime gate | off | Blocks entries when the market regime is STRESSED |

- **Push notifications:** get alerts on this device even when StockPulse is closed. On iPhone, add StockPulse to the home screen first (see section 10).
- **Password:** change it here.

---

## 9. Admin (owner only)

Visible only to admin accounts.

![Admin: system and jobs](img/19-admin-system.png)

- **System & jobs:**
  - environment, database, AI and push status;
  - whether the **NSE holiday calendar** for this year is *official*, *tentative* or *missing*;
  - every background job (alert checks, trade monitor, 15:15 square-off, IPO sync, calendar sync) with its next and last run. **Run now** runs any of them on demand.
- **IPO data:** sync the IPO universe and live issues, re-analyse the active slate, and inspect the training dataset and scoring configuration.
- **Users:** everyone who has registered. **Make admin / Make user** changes a person's role.

![Admin: users](img/20-admin-users.png)

![Admin: IPO data](img/21-admin-ipo.png)

---

## 10. Using it on your phone

StockPulse works in any mobile browser. Open the menu with the ☰ button.

<p>
  <img src="img/22-mobile-home.png" alt="Mobile dashboard" width="260">
  &nbsp;&nbsp;
  <img src="img/23-mobile-menu.png" alt="Mobile menu" width="260">
</p>

**Install it like an app:** it then opens full-screen and can receive push notifications.
- **Android (Chrome):** menu ⋮ → **Add to Home screen** (or **Install app**).
- **iPhone (Safari):** Share → **Add to Home Screen**, then open it from the home screen and enable push in **Settings**.

---

## 11. Glossary

| Term | Meaning |
|---|---|
| **ORB (opening-range breakout)** | Buying when the price closes above the high of the first N minutes of the day |
| **Opening range (OR)** | The high and low of the first 15 minutes (or the length you choose) |
| **R** | One unit of risk: entry minus stop. A 2R target is twice your risk; −1R means you hit your stop |
| **Expectancy** | Average result per trade in R. Above 0 means a winning approach over time |
| **VWAP** | Volume-weighted average price for the day; a common intraday fair-value line |
| **EMA / MA** | Exponential and simple moving averages of the closing price |
| **RSI** | Relative Strength Index (0–100). Under 30 is oversold, over 70 overbought |
| **ATR** | Average True Range: how much a stock typically moves; used for volatility-based stops |
| **Flat-by / square-off** | Closing all intraday positions before the market closes (15:15 here) |
| **Market regime** | The overall market mood from NIFTY's trend and India VIX |
| **GMP** | Grey-market premium for an IPO before listing |
| **Paper trading** | Simulated trades with no real money |

---

## 12. FAQ

**Are any real orders placed?** No. All trading is paper trading. Use your broker for real orders.

**Why is a price different from my broker's?** Yahoo Finance data can be delayed by a few minutes. Always confirm the live price with your broker.

**The first page load is slow.** If nobody has used the app for a while, the free server sleeps and takes a minute or two to wake. After that it's fast.

**"AI analysis unavailable"?** The AI service is busy or rate-limited. The numbers and rule-based text are still correct; try **Refresh** later.

**Why didn't my ORB scan return anything?** It runs only during the entry window (from about 09:35 to 15:00 on trading days), after the opening range has finished.

**I forgot my password.** There's no self-service reset yet, so keep your password in a password manager. If you're locked out, ask the app owner.
