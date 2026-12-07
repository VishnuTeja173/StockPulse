import { useCallback, useEffect, useMemo, useState } from "react"
import { Activity, BellRing, RefreshCw, Search, ShieldCheck, TrendingUp } from "lucide-react"
import { useAuth } from "../context/AuthContext"
import IntradaySignalChart from "../components/IntradaySignalChart"

const apiBase = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000"
const card = "rounded-2xl border border-white/10 bg-white/[0.035] p-5"

export default function TradingDesk() {
  const { token } = useAuth()
  const [symbol, setSymbol] = useState("RELIANCE")
  const [universe, setUniverse] = useState([])
  const [setup, setSetup] = useState(null)
  const [news, setNews] = useState([])
  const [taData, setTaData] = useState(null)
  const [aiAnalysis, setAiAnalysis] = useState(null)
  const [backtest, setBacktest] = useState(null)
  const [settings, setSettings] = useState({ account_equity_inr: 100000, max_loss_per_trade_inr: 1000, max_daily_loss_inr: 3000, max_trades_per_day: 3 })
  const [trades, setTrades] = useState([])
  const [scan, setScan] = useState(null)
  const [liveScan, setLiveScan] = useState(null)
  const [liveScanBusy, setLiveScanBusy] = useState(false)
  const [liveScanError, setLiveScanError] = useState("")
  const [selectedSignalSymbol, setSelectedSignalSymbol] = useState("")
  const [scanStrategy, setScanStrategy] = useState("opening_range")
  const [rangeMinutes, setRangeMinutes] = useState(15)
  const [interval, setInterval] = useState("5m")
  const [stopRule, setStopRule] = useState("or_low")
  const [targetR, setTargetR] = useState(2)
  const [stopPct, setStopPct] = useState(1)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState("")
  const [notice, setNotice] = useState("")
  const [quantity, setQuantity] = useState("")
  const [levels, setLevels] = useState({ entry: "", stop: "", target: "" })

  const headers = useMemo(() => ({ Authorization: `Bearer ${token}`, "Content-Type": "application/json" }), [token])
  const request = useCallback(async (path, options = {}) => {
    const res = await fetch(`${apiBase}${path}`, { ...options, headers: { ...headers, ...(options.headers || {}) } })
    const data = await res.json()
    if (!res.ok) throw new Error(data.detail || "Request failed")
    return data
  }, [headers])

  const loadAccount = useCallback(async () => {
    try {
      const [prefs, positions] = await Promise.all([request("/api/trading/settings"), request("/api/trading/paper-trades")])
      setSettings(prefs)
      setTrades(positions.trades || [])
    } catch (e) { setError(e.message) }
  }, [request])

  const refreshLiveScan = useCallback(async () => {
    if (document.hidden) return
    setLiveScanBusy(true)
    try {
      const result = await request("/api/trading/live-scan?limit=200&top=10")
      setLiveScan(result)
      setLiveScanError("")
      setSelectedSignalSymbol(current => current || result.top?.[0]?.symbol || "")
    } catch (e) { setLiveScanError(e.message) }
    finally { setLiveScanBusy(false) }
  }, [request])

  useEffect(() => {
    request("/api/trading/universe?limit=200").then(data => setUniverse(data.symbols || [])).catch(e => setError(e.message))
    loadAccount()
  }, [request, loadAccount])

  useEffect(() => {
    if (!token) return undefined
    refreshLiveScan()
    const timer = window.setInterval(refreshLiveScan, 60 * 1000)
    const onVisible = () => { if (!document.hidden) refreshLiveScan() }
    document.addEventListener("visibilitychange", onVisible)
    return () => {
      window.clearInterval(timer)
      document.removeEventListener("visibilitychange", onVisible)
    }
  }, [token, refreshLiveScan])

  const analyze = async (ticker = symbol) => {
    setBusy(true); setError(""); setNotice(""); setBacktest(null)
    try {
      const planQuery = new URLSearchParams({ range_minutes: rangeMinutes, interval, stop_rule: stopRule, target_r: targetR, stop_pct: stopPct })
      const data = await request(`/api/trading/analyze/${encodeURIComponent(ticker.trim().toUpperCase())}?${planQuery}`)
      setSymbol(ticker.trim().toUpperCase())
      setSetup(data.setup); setNews(data.news || [])
      setTaData(data.technical_analysis || null); setAiAnalysis(data.ai_analysis || null)
      if (data.setup.entry_price && data.setup.stop_price && data.setup.target_price) {
        setLevels({ entry: String(data.setup.entry_price), stop: String(data.setup.stop_price), target: String(data.setup.target_price) })
        const risk = data.setup.entry_price - data.setup.stop_price
        setQuantity(risk > 0 ? String(Math.floor(Math.min(settings.max_loss_per_trade_inr / risk, settings.account_equity_inr / data.setup.entry_price))) : "")
      }
    } catch (e) { setError(e.message); setSetup(null) }
    finally { setBusy(false) }
  }

  const scanMarket = async () => {
    setBusy(true); setError(""); setNotice("")
    try {
      const data = await request(`/api/trading/scan?strategy=${scanStrategy}&limit=${scanStrategy === "daily" ? 200 : 50}`)
      setScan(data)
      if (data.errors?.length) setNotice(`${data.errors.length} symbol(s) could not be fetched; see scan diagnostics.`)
    } catch (e) { setError(e.message) }
    finally { setBusy(false) }
  }

  const runBacktest = async () => {
    setBusy(true); setError("")
    try {
      const params = new URLSearchParams({ sessions: 60, range_minutes: rangeMinutes, target_r: targetR, stop_rule: stopRule, stop_pct: stopPct })
      setBacktest(await request(`/api/trading/backtest/${encodeURIComponent(symbol)}?${params}`))
    }
    catch (e) { setError(e.message) }
    finally { setBusy(false) }
  }

  const saveSettings = async () => {
    setBusy(true); setError(""); setNotice("")
    try { setSettings(await request("/api/trading/settings", { method: "PUT", body: JSON.stringify(settings) })); setNotice("Risk settings saved.") }
    catch (e) { setError(e.message) }
    finally { setBusy(false) }
  }

  const openPaperTrade = async () => {
    setBusy(true); setError(""); setNotice("")
    try {
      const data = await request("/api/trading/paper-trades", { method: "POST", body: JSON.stringify({
        symbol, quantity: Number(quantity), entry_price: Number(levels.entry), stop_price: Number(levels.stop), target_price: Number(levels.target),
        range_minutes: Number(rangeMinutes), interval, stop_rule: stopRule, stop_pct: Number(stopPct), target_r: Number(targetR),
      }) })
      setNotice(data.message); await loadAccount()
    } catch (e) { setError(e.message) }
    finally { setBusy(false) }
  }

  const monitorPositions = async () => {
    setBusy(true); setError(""); setNotice("")
    try { const data = await request("/api/trading/paper-trades/monitor", { method: "POST" }); setNotice(`Monitored ${data.monitored}; closed ${data.closed.length} paper position(s).`); await loadAccount() }
    catch (e) { setError(e.message) }
    finally { setBusy(false) }
  }

  const confirmPaperOrder = async (id) => {
    setBusy(true); setError(""); setNotice("")
    try { const data = await request(`/api/trading/paper-trades/${id}/approve`, { method: "POST" }); setNotice(data.message); await loadAccount() }
    catch (e) { setError(e.message) }
    finally { setBusy(false) }
  }

  const cancelPaperOrder = async (id) => {
    try { await request(`/api/trading/paper-trades/${id}/cancel`, { method: "POST" }); await loadAccount() }
    catch (e) { setError(e.message) }
  }

  const closePaperPosition = async (id) => {
    setBusy(true); setError(""); setNotice("")
    try { const data = await request(`/api/trading/paper-trades/${id}/close`, { method: "POST" }); setNotice(data.message); await loadAccount() }
    catch (e) { setError(e.message) }
    finally { setBusy(false) }
  }

  useEffect(() => {
    if (!token || !trades.some(trade => trade.status === "OPEN")) return undefined
    const timer = window.setInterval(async () => {
      if (document.hidden) return
      try {
        const res = await fetch(`${apiBase}/api/trading/paper-trades`, { headers })
        if (res.ok) setTrades((await res.json()).trades || [])
      } catch (e) { setError(e.message) }
    }, 5 * 60 * 1000)
    return () => window.clearInterval(timer)
  }, [token, trades, headers])

  const riskPerShare = Number(levels.entry) - Number(levels.stop)
  const plannedRisk = riskPerShare * Number(quantity || 0)
  const selectedSignal = liveScan?.top?.find(item => item.symbol === selectedSignalSymbol) || liveScan?.top?.[0] || null

  return (
    <div className="mx-auto max-w-7xl space-y-6 px-4 py-8 text-slate-100">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div><p className="text-xs font-bold uppercase tracking-[.25em] text-emerald-300">India • NSE • Paper only</p><h1 className="mt-2 text-3xl font-bold">Intraday Trading Desk</h1><p className="mt-1 text-sm text-slate-400">Rule-based opening-range workflow, historical replay and risk-controlled paper positions.</p></div>
        <div className="flex gap-2"><select value={scanStrategy} onChange={e => setScanStrategy(e.target.value)} className="rounded-xl border border-white/10 bg-slate-900 px-3 text-sm"><option value="opening_range">Intraday breakout scan</option><option value="daily">Daily setup scan</option></select><button onClick={scanMarket} disabled={busy} className="flex items-center gap-2 rounded-xl bg-emerald-300 px-4 py-3 font-bold text-slate-950 disabled:opacity-50"><Search size={16}/>{busy ? "Working…" : "Scan NSE"}</button></div>
      </header>

      {(error || notice) && <div role="status" className={`${card} ${error ? "border-rose-500/40 text-rose-200" : "text-emerald-200"}`}>{error || notice}</div>}
      <div className="rounded-xl border border-amber-400/30 bg-amber-400/5 p-4 text-sm text-amber-100">Market data comes from Yahoo Finance and may be delayed or incomplete. This desk is a paper-trading/research tool, not investment advice. It does not connect to a broker or send orders.</div>

      <section className={card}>
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div><div className="flex items-center gap-2"><Activity size={18} className="text-emerald-300"/><h2 className="text-lg font-bold">Live intraday signals</h2><span className="rounded-full bg-emerald-300/10 px-2 py-1 text-[10px] font-bold text-emerald-200">AUTO · 60 SEC</span></div><p className="mt-1 text-xs text-slate-400">Ranked scan of the configured NIFTY 200 universe · completed 5-minute candles · no profit guarantee.</p></div>
          <button onClick={refreshLiveScan} disabled={liveScanBusy} className="flex items-center gap-2 rounded-lg bg-white/10 px-3 py-2 text-sm disabled:opacity-50"><RefreshCw size={14} className={liveScanBusy ? "animate-spin" : ""}/>{liveScanBusy ? "Scanning…" : "Refresh now"}</button>
        </div>
        {liveScanError && <p role="status" className="mb-3 rounded-lg border border-rose-400/30 bg-rose-400/5 p-3 text-sm text-rose-200">Live scan unavailable: {liveScanError}</p>}
        {!liveScan?.top?.length ? <div className="py-6 text-center text-sm text-slate-400">{liveScanBusy ? "Fetching and scoring NSE candles…" : liveScan?.data_status === "unavailable" ? "Market candles are unavailable from the configured provider. No signals are being invented." : "No ranked candidates in the available candles."}{liveScan?.errors?.length > 0 && <details className="mx-auto mt-3 max-w-2xl text-left text-xs text-slate-500"><summary>{liveScan.errors.length} symbol data errors (show first 10)</summary><div className="mt-2 max-h-28 overflow-auto">{liveScan.errors.slice(0, 10).map(item => <div key={item.symbol}>{item.symbol}: {item.error}</div>)}</div></details>}</div> : <>
          <div className="mb-4 grid gap-2 sm:grid-cols-2 xl:grid-cols-5">{liveScan.top.map((item, index) => <button key={item.symbol} onClick={() => { setSelectedSignalSymbol(item.symbol); setSymbol(item.symbol) }} className={`rounded-xl border p-3 text-left transition-colors ${selectedSignal?.symbol === item.symbol ? "border-sky-300/50 bg-sky-300/5" : "border-white/10 bg-black/20 hover:border-white/30"}`}>
            <div className="flex items-center justify-between gap-2"><span className="text-xs text-slate-500">#{index + 1} · {item.symbol}</span><span className={`rounded px-2 py-0.5 text-[10px] font-bold ${item.signal === "BUY" ? "bg-emerald-300/15 text-emerald-200" : item.signal === "SELL" ? "bg-rose-300/15 text-rose-200" : "bg-amber-300/10 text-amber-100"}`}>{item.signal}</span></div>
            <div className="mt-2 flex items-baseline justify-between"><b className="font-mono">₹{item.price?.toLocaleString("en-IN")}</b><span className="text-xs text-sky-200">Score {item.score}</span></div>
            <div className="mt-2 text-[11px] text-slate-400">Entry ₹{item.entry_price} · SL ₹{item.stop_price} · Target ₹{item.target_price}</div>
            <div className="mt-1 text-[10px] text-slate-500">{item.change_percent}% · volume {item.volume_ratio}×</div>
          </button>)}</div>
          <div className="grid gap-4 xl:grid-cols-[1.3fr_.7fr]"><div className="rounded-xl border border-white/10 bg-black/20 p-3"><IntradaySignalChart signal={selectedSignal}/></div><div className="rounded-xl border border-white/10 bg-black/20 p-4"><h3 className="font-semibold">{selectedSignal?.symbol} · {selectedSignal?.state?.replaceAll("_", " ")}</h3><p className="mt-2 text-sm text-slate-300">{selectedSignal?.signal === "SELL" ? "Exit/weakness warning: price is below VWAP and the opening-range midpoint. This is not a short-entry instruction." : selectedSignal?.signal === "BUY" ? "Rule-based breakout candidate. Confirm quote freshness, liquidity, spread and your risk limits before any decision." : "Watch only: required breakout, trend or volume confirmation is missing."}</p><ul className="mt-3 space-y-1 text-xs text-slate-400">{selectedSignal?.reasons?.map(reason => <li key={reason}>• {reason}</li>)}</ul><div className="mt-4 grid grid-cols-2 gap-2 text-xs"><span className="text-slate-500">VWAP</span><b>₹{selectedSignal?.vwap}</b><span className="text-slate-500">Opening range</span><b>₹{selectedSignal?.opening_range_low}–₹{selectedSignal?.opening_range_high}</b><span className="text-slate-500">Generated</span><b>{liveScan.generated_at ? new Date(liveScan.generated_at).toLocaleTimeString("en-IN", { timeZone: "Asia/Kolkata" }) : "—"} IST</b><span className="text-slate-500">Candle as of</span><b>{selectedSignal?.as_of ? new Date(selectedSignal.as_of).toLocaleTimeString("en-IN", { timeZone: "Asia/Kolkata" }) : "—"} IST</b></div></div></div>
          <p className="mt-3 text-[11px] text-amber-200/80">{liveScan.disclaimer} Feed refresh is periodic polling, not an exchange tick stream. {liveScan.symbols_scanned} symbols scanned; {liveScan.buy_count} BUY candidates / {liveScan.sell_count} weakness alerts. Data source: {liveScan.source}.</p>
        </>}
      </section>

      <section className="grid gap-5 lg:grid-cols-[1.1fr_.9fr]">
        <div className={card}>
          <div className="mb-4 flex items-center gap-2"><Activity size={18} className="text-emerald-300"/><h2 className="text-lg font-bold">Find a setup</h2></div>
          <div className="flex gap-2"><input list="nse-universe" value={symbol} onChange={e => setSymbol(e.target.value.toUpperCase())} onKeyDown={e => e.key === "Enter" && analyze()} placeholder="NSE symbol e.g. RELIANCE" className="min-w-0 flex-1 rounded-lg border border-white/10 bg-black/20 px-3 py-2.5 outline-none focus:border-emerald-300"/><datalist id="nse-universe">{universe.map(item => <option key={item} value={item}/>)}</datalist><button onClick={() => analyze()} disabled={busy} className="rounded-lg bg-white/10 px-4 font-semibold">Analyze</button></div>
          {setup && <div className="mt-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2"><div><span className="text-xl font-bold">{setup.symbol}</span><span className="ml-2 text-xs text-slate-400">NSE · ₹{setup.current_price?.toLocaleString("en-IN")}</span></div><span className={`rounded-full px-3 py-1 text-xs font-bold ${setup.actionable ? "bg-emerald-300/15 text-emerald-200" : "bg-amber-300/10 text-amber-100"}`}>{setup.status}{setup.actionable ? " · LIVE SETUP" : " · NOT ACTIONABLE"}</span></div>
            <p className="text-sm text-slate-300">{setup.message}</p>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">{[["OR high", setup.opening_range_high], ["OR low", setup.opening_range_low], ["Entry", setup.entry_price], ["As of", setup.as_of ? new Date(setup.as_of).toLocaleTimeString("en-IN", { timeZone: "Asia/Kolkata" }) + " IST" : "—"]].map(([label, value]) => <div key={label} className="rounded-xl bg-black/20 p-3"><div className="text-xs text-slate-400">{label}</div><div className="mt-1 font-mono font-semibold">{typeof value === "number" ? `₹${value.toLocaleString("en-IN")}` : value || "—"}</div></div>)}</div>
            <div className="border-t border-white/10 pt-4"><h3 className="mb-2 font-semibold">Plan & entry rules</h3><div className="mb-3 grid grid-cols-2 gap-3 sm:grid-cols-4"><label className="text-xs text-slate-400">Opening range<select value={rangeMinutes} onChange={e => setRangeMinutes(Number(e.target.value))} className="mt-1 w-full rounded-lg border border-white/10 bg-slate-900 px-2 py-2 text-white">{[5, 10, 15, 20, 30, 45, 60].map(value => <option key={value} value={value}>{value} min</option>)}</select></label><label className="text-xs text-slate-400">Bar interval<select value={interval} onChange={e => setInterval(e.target.value)} className="mt-1 w-full rounded-lg border border-white/10 bg-slate-900 px-2 py-2 text-white"><option value="5m">5 min</option><option value="1m">1 min</option></select></label><label className="text-xs text-slate-400">Stop rule<select value={stopRule} onChange={e => setStopRule(e.target.value)} className="mt-1 w-full rounded-lg border border-white/10 bg-slate-900 px-2 py-2 text-white"><option value="or_low">Opening range low</option><option value="or_mid">Opening range midpoint</option><option value="percent">Percent below entry</option></select></label><label className="text-xs text-slate-400">Target (R)<input type="number" min="1" max="5" step="0.5" value={targetR} onChange={e => setTargetR(Number(e.target.value))} className="mt-1 w-full rounded-lg border border-white/10 bg-black/20 px-3 py-2 text-white"/></label>{stopRule === "percent" && <label className="text-xs text-slate-400">Stop %<input type="number" min="0.1" max="20" step="0.1" value={stopPct} onChange={e => setStopPct(Number(e.target.value))} className="mt-1 w-full rounded-lg border border-white/10 bg-black/20 px-3 py-2 text-white"/></label>}</div><button onClick={() => analyze()} disabled={busy} className="mb-3 rounded-lg bg-white/10 px-3 py-2 text-xs">Refresh analysis with these rules</button><div className="grid gap-3 sm:grid-cols-4">{[["Entry ₹", "entry"], ["Stop ₹", "stop"], ["Target ₹", "target"], ["Shares", "quantity"]].map(([label, key]) => <label key={key} className="text-xs text-slate-400">{label}<input type="number" min="0" step="any" value={key === "quantity" ? quantity : levels[key]} onChange={e => key === "quantity" ? setQuantity(e.target.value) : setLevels(prev => ({ ...prev, [key]: e.target.value }))} className="mt-1 w-full rounded-lg border border-white/10 bg-black/20 px-3 py-2 text-sm text-white"/></label>)}</div><div className="mt-3 flex flex-wrap items-center justify-between gap-2 text-sm"><span>Stop risk: <b className={plannedRisk > settings.max_loss_per_trade_inr ? "text-rose-300" : "text-emerald-200"}>₹{Number.isFinite(plannedRisk) ? plannedRisk.toLocaleString("en-IN", { maximumFractionDigits: 2 }) : "0"}</b> / ₹{settings.max_loss_per_trade_inr.toLocaleString("en-IN")} per trade</span><button onClick={openPaperTrade} disabled={busy || !setup.actionable || setup.status !== "BREAKOUT" || !quantity || riskPerShare <= 0} className="rounded-lg bg-emerald-300 px-4 py-2 font-bold text-slate-950 disabled:cursor-not-allowed disabled:opacity-40">Review paper order</button></div><p className="mt-2 text-xs text-slate-500">The ticket is only a draft until you approve it. The server rechecks the breakout and enforces trade/daily loss, trade count and account-equity limits.</p></div>
            <button onClick={runBacktest} disabled={busy} className="flex items-center gap-2 rounded-lg border border-white/10 px-3 py-2 text-sm"><TrendingUp size={15}/> Replay up to 60 sessions</button>
          </div>}
        </div>
        <div className={card}>
          <div className="mb-4 flex items-center gap-2"><BellRing size={18} className="text-sky-300"/><h2 className="text-lg font-bold">Company headlines</h2></div>
          {!news.length && <p className="text-sm text-slate-500">Analyze a symbol to load its India-focused news feed.</p>}
          <div className="space-y-3">{news.map((item, index) => <a key={`${item.link}-${index}`} href={item.link} target="_blank" rel="noreferrer" className="block rounded-xl bg-black/20 p-3 hover:bg-white/5"><p className="text-sm font-medium">{item.title}</p><p className="mt-1 text-xs text-slate-500">{item.source} · {item.published}</p></a>)}</div>
          {backtest && <div className="mt-5 rounded-xl border border-white/10 p-4"><h3 className="font-semibold">Historical opening-range replay — {backtest.symbol}</h3><p className="mt-1 text-xs text-amber-200">{backtest.warning}</p><div className="mt-3 grid grid-cols-2 gap-2 text-sm"><span>Sessions checked</span><b>{backtest.sessions_checked}</b><span>Trades in sample</span><b>{backtest.trades}</b><span>Targets / stops / close</span><b>{backtest.outcomes.target} / {backtest.outcomes.stop} / {backtest.outcomes.close}</b><span>Target-first rate</span><b>{backtest.win_rate_pct == null ? "—" : `${backtest.win_rate_pct}%`}</b><span>Average R</span><b>{backtest.average_r ?? "—"}</b></div></div>}
        </div>
      </section>

      {taData && <section className={card}><div className="mb-3 flex flex-wrap items-center justify-between gap-2"><h2 className="text-lg font-bold">Technical & AI analyst</h2><span className="rounded-full bg-white/10 px-3 py-1 text-xs">{taData.market_regime || "No regime"} · {taData.trade_status || "—"}</span></div><div className="grid gap-4 md:grid-cols-3"><div><p className="text-xs text-slate-400">Technical score / RSI</p><p className="mt-1 text-lg font-semibold">{taData.technical_score ?? taData.setup_score ?? "—"} / 100 · {taData.rsi_14 ?? "—"}</p></div><div><p className="text-xs text-slate-400">Moving average signal</p><p className="mt-1 text-sm">{taData.moving_averages?.ma_signal || "—"}</p></div><div><p className="text-xs text-slate-400">Model summary</p><p className="mt-1 text-sm text-slate-300">{aiAnalysis?.summary || "AI summary unavailable; see deterministic indicators."}</p></div></div></section>}

      {scan && <section className={card}><div className="mb-3 flex items-center justify-between"><h2 className="text-lg font-bold">{scanStrategy === "daily" ? "Daily technical setups" : "Opening-range breakout scan"}</h2><span className="text-xs text-slate-400">{scan.symbols_scanned} NSE symbols checked</span></div>{!scan.matches.length ? <p className="text-sm text-slate-400">No matching setups in the available bars. A scan match is not a recommendation.</p> : <div className="grid gap-2 md:grid-cols-2 xl:grid-cols-3">{scan.matches.map(match => <button key={match.symbol} onClick={() => analyze(match.symbol)} className="rounded-xl border border-white/10 p-3 text-left hover:border-emerald-300/50"><div className="flex justify-between"><b>{match.symbol}</b><span className="text-xs text-emerald-200">{scanStrategy === "daily" ? match.session_date : match.actionable ? "Current session" : "Historical"}</span></div><div className="mt-2 text-xs text-slate-400">{scanStrategy === "daily" ? `${match.setups.join(" · ")} · close ₹${match.close} · RSI ${match.rsi14}` : `Entry ₹${match.entry_price} · stop ₹${match.stop_price} · target ₹${match.target_price}`}</div></button>)}</div>}{scan.errors?.length > 0 && <details className="mt-3 text-xs text-slate-500"><summary>Data errors ({scan.errors.length})</summary><div className="mt-2 max-h-32 overflow-auto">{scan.errors.map(item => <div key={item.symbol}>{item.symbol}: {item.error}</div>)}</div></details>}</section>}

      <section className="grid gap-5 lg:grid-cols-[.9fr_1.1fr]">
        <div className={card}><div className="mb-4 flex items-center gap-2"><ShieldCheck size={18} className="text-amber-200"/><h2 className="text-lg font-bold">INR risk limits</h2></div><div className="grid grid-cols-2 gap-3">{[["Paper account equity ₹", "account_equity_inr"], ["Max risk / trade ₹", "max_loss_per_trade_inr"], ["Max daily loss ₹", "max_daily_loss_inr"], ["Trades per day", "max_trades_per_day"]].map(([label, key]) => <label key={key} className="text-xs text-slate-400">{label}<input type="number" min="1" value={settings[key]} onChange={e => setSettings(prev => ({ ...prev, [key]: Number(e.target.value) }))} className="mt-1 w-full rounded-lg border border-white/10 bg-black/20 px-3 py-2 text-sm text-white"/></label>)}</div><button onClick={saveSettings} disabled={busy} className="mt-4 rounded-lg bg-white/10 px-4 py-2 text-sm font-semibold">Save risk limits</button></div>
        <div className={card}><div className="mb-4 flex items-center justify-between gap-2"><h2 className="text-lg font-bold">Paper order lifecycle</h2><button onClick={monitorPositions} disabled={busy || !trades.some(t => t.status === "OPEN")} className="flex items-center gap-2 rounded-lg bg-white/10 px-3 py-2 text-xs disabled:opacity-40"><RefreshCw size={13}/>Check stops / targets</button></div>{!trades.length ? <p className="text-sm text-slate-500">No paper orders or positions yet.</p> : <div className="space-y-2">{trades.map(trade => <div key={trade.id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-black/20 p-3 text-sm"><div><b>{trade.symbol}</b> <span className="text-slate-400">{trade.quantity} shares · {trade.status}</span><div className="mt-1 text-xs text-slate-500">Entry ₹{trade.entry_price} · SL ₹{trade.stop_price} · target ₹{trade.target_price} · max risk ₹{trade.max_loss_inr}</div>{trade.status === "PENDING" && <div className="mt-2 flex gap-2"><button onClick={() => confirmPaperOrder(trade.id)} disabled={busy} className="rounded bg-emerald-300 px-3 py-1 text-xs font-bold text-slate-950">Approve paper order</button><button onClick={() => cancelPaperOrder(trade.id)} className="rounded bg-white/10 px-3 py-1 text-xs">Cancel</button></div>}{trade.status === "OPEN" && <button onClick={() => closePaperPosition(trade.id)} disabled={busy} className="mt-2 rounded bg-rose-400/15 px-3 py-1 text-xs text-rose-200">Close at latest quote</button>}</div><div className="text-right text-xs">{trade.status === "CLOSED" ? <><div>P&amp;L ₹{trade.realized_pnl_inr}</div><div className="text-slate-500">{trade.exit_reason}</div></> : trade.status === "OPEN" ? `Risk ₹${trade.max_loss_inr}` : "Review required"}</div></div>)}</div>}</div>
      </section>
      <footer className="text-xs text-slate-500">Data source: Yahoo Finance via yfinance (unofficial). Exchange: NSE. Currency: INR. Long-only cash-equity paper simulation; no broker execution.</footer>
    </div>
  )
}
