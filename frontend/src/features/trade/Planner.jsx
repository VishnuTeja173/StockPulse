import { useMemo, useState } from "react"
import { Link, useSearchParams } from "react-router-dom"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { BellRing, FlaskConical, Play, ShieldCheck, Sparkles } from "lucide-react"
import { api } from "../../lib/api"
import { dateTime, inr, num, ratio } from "../../lib/format"
import { RANGE_CHOICES, REGIME_TONE, SETUP_STATUS_TONE, STOP_RULES, VERDICT_TONE } from "../../lib/constants"
import { Badge, Button, Card, CardHeader, EmptyState, ErrorState, Field, Input, KeyValue, LoadingBlock, Notice, PageHeader, Select, Textarea } from "../../ui"
import { cx } from "../../lib/cx"
import PriceChart from "../../components/PriceChart"
import { planPriceLines } from "../../lib/chart"
import SymbolSearch from "../../components/SymbolSearch"
import NewsList from "../../components/NewsList"
import SessionBanner from "./components/SessionBanner"
import PaperTrades from "./components/PaperTrades"

const DEFAULTS = { setup: "orb", level: "", range_minutes: 15, interval: "5m", stop_rule: "or_mid", stop_pct: 1, stop_price: "", atr_k: 1, target_r: 2 }

function PlanForm({ value, onChange }) {
  const set = (k) => (e) => onChange({ ...value, [k]: e.target.value })
  return (
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
      <Field label="Setup">
        <Select value={value.setup} onChange={set("setup")} options={[{ value: "orb", label: "Opening-range breakout" }, { value: "level", label: "Break of my level" }]} />
      </Field>
      {value.setup === "level"
        ? <Field label="Trigger level (₹)"><Input type="number" step="0.05" value={value.level} onChange={set("level")} required /></Field>
        : <Field label="Opening range"><Select value={value.range_minutes} onChange={set("range_minutes")} options={RANGE_CHOICES.map((m) => ({ value: m, label: `${m} min` }))} /></Field>}
      <Field label="Bars"><Select value={value.interval} onChange={set("interval")} options={[{ value: "5m", label: "5-minute" }, { value: "1m", label: "1-minute" }]} /></Field>
      <Field label="Target (R multiple)"><Input type="number" step="0.5" min="0.5" max="10" value={value.target_r} onChange={set("target_r")} /></Field>
      <Field label="Stop rule" className="sm:col-span-2"><Select value={value.stop_rule} onChange={set("stop_rule")} options={STOP_RULES} /></Field>
      {value.stop_rule === "pct" && <Field label="Stop % under entry"><Input type="number" step="0.1" min="0.1" max="20" value={value.stop_pct} onChange={set("stop_pct")} /></Field>}
      {value.stop_rule === "atr" && <Field label="ATR multiple"><Input type="number" step="0.25" min="0.25" max="10" value={value.atr_k} onChange={set("atr_k")} /></Field>}
      {value.stop_rule === "price" && <Field label="Stop price (₹)"><Input type="number" step="0.05" value={value.stop_price} onChange={set("stop_price")} /></Field>}
    </div>
  )
}

function SetupSummary({ data }) {
  const s = data.setup
  return (
    <Card>
      <CardHeader title={`${s.symbol} · ${s.name || ""}`} subtitle={`Session ${s.session_date}${s.as_of ? ` · last bar ${dateTime(s.as_of)}` : ""}`}
        actions={<>
          <Badge tone={SETUP_STATUS_TONE[s.status]}>{s.status.replace("_", " ")}</Badge>
          {s.actionable && <Badge tone="up">actionable</Badge>}
          {data.moving && <Badge tone="warn">MOVING</Badge>}
          {data.regime?.label && <Badge tone={REGIME_TONE[data.regime.label]}>regime {data.regime.label}</Badge>}
        </>} />
      {s.message && <p className="mb-3 text-sm text-gray-300">{s.message}</p>}
      {s.plan_error && <Notice tone="down" className="mb-3">{s.plan_error}</Notice>}
      <PriceChart intraday candles={s.candles} priceLines={planPriceLines(s)} height={340}
        lines={[{ key: "vwap", title: "VWAP", color: "#fbbf24", data: s.candles.map((c) => ({ time: c.time, value: c.vwap })) }]} />
      <div className="mt-4">
        <KeyValue cols={4} items={[
          ["Last", inr(s.current_price)],
          ["OR high / low", s.opening_range_high ? `${num(s.opening_range_high)} / ${num(s.opening_range_low)}` : "—"],
          ["Trigger level", inr(s.level)],
          s.distance_inr != null && ["Distance", `${inr(s.distance_inr)} (${num(s.distance_pct)}%)`],
          s.entry_price && ["Entry", inr(s.entry_price)],
          s.stop_price && ["Stop", `${inr(s.stop_price)}`],
          s.target_price && ["Target", inr(s.target_price)],
          s.risk_per_share && ["Risk / share", inr(s.risk_per_share)],
          s.reward_risk && ["Reward : risk", `${s.reward_risk}R`],
          s.volume_x != null && ["Trigger volume", `${num(s.volume_x)}× OR avg${s.volume_confirmed ? " ✓" : ""}`],
          s.atr && ["ATR (14 bars)", num(s.atr.value, 2)],
          ["Window", `${s.window.no_entries_before}–${s.window.no_entries_after}, flat ${s.window.flat_by}`],
        ]} />
        {s.stop_label && <p className="mt-2 text-xs text-muted">Stop: {s.stop_label}, rounded down to the ₹0.05 tick.</p>}
      </div>
    </Card>
  )
}

function OrderPanel({ data, plan, onTimeMachine, tm }) {
  const qc = useQueryClient()
  const s = data.setup
  const ready = s.status === "TRIGGERED" && s.entry_price && s.stop_price && s.target_price
  const quote = useMemo(() => ready ? { symbol: s.symbol, entry_price: s.entry_price, stop_price: s.stop_price, target_price: s.target_price } : null,
    [ready, s.symbol, s.entry_price, s.stop_price, s.target_price])
  const sizing = useQuery({
    queryKey: ["size", quote, data.fresh_price],
    queryFn: () => api.post("/api/trading/size", { ...quote, fresh_price: data.fresh_price || undefined }),
    enabled: Boolean(quote),
  })
  const [qtyInput, setQty] = useState(null)
  const [notes, setNotes] = useState("")
  const qty = qtyInput ?? String(sizing.data?.suggested_shares || "")
  const gate = useQuery({
    queryKey: ["risk-check", quote, qty],
    queryFn: () => api.post("/api/trading/risk-check", { ...quote, quantity: Number(qty) }),
    enabled: Boolean(quote) && Number(qty) > 0,
  })
  const create = useMutation({
    mutationFn: () => api.post("/api/trading/paper-trades", {
      ...quote, quantity: Number(qty), setup: plan.setup, level: plan.setup === "level" ? Number(plan.level) : null,
      range_minutes: Number(plan.range_minutes), interval: plan.interval, target_r: Number(plan.target_r),
      stop_rule: plan.stop_rule, stop_pct: Number(plan.stop_pct), atr_k: plan.stop_rule === "atr" ? Number(plan.atr_k) : null,
      tm_verdict: tm?.snapshot || null, notes,
    }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["paper-trades"] }); setNotes("") },
  })

  if (!ready) {
    return (
      <Card>
        <CardHeader icon={ShieldCheck} title="Size & risk" />
        <p className="text-sm text-muted">Sizing and the risk gate unlock once the setup has triggered with a valid plan.</p>
      </Card>
    )
  }
  const z = sizing.data
  const g = gate.data
  return (
    <Card>
      <CardHeader icon={ShieldCheck} title="Size & risk gate" subtitle="Shares = the smallest of four limits from your risk settings." />
      {sizing.isError && <ErrorState error={sizing.error} />}
      {z && (
        <>
          <div className="mb-3 grid grid-cols-2 gap-2 text-xs sm:grid-cols-4">
            {Object.entries(z.limits).map(([k, v]) => (
              <div key={k} className={cx("rounded-lg border px-2 py-1.5", k === z.binding ? "border-accent/50 bg-accent/5" : "border-border")}>
                <p className="text-muted">{k.replace("_", " ")}</p><p className="font-mono text-white">{v} sh</p>
              </div>
            ))}
          </div>
          {z.reasons?.map((r) => <Notice key={r} tone="warn" className="mb-2 py-2 text-xs">{r}</Notice>)}
          {z.size_at !== s.entry_price && <p className="mb-2 text-xs text-muted">Sized at the fresher price {inr(z.size_at)}.</p>}
        </>
      )}
      <div className="grid grid-cols-2 gap-3">
        <Field label="Quantity"><Input type="number" min="1" step="1" value={qty} onChange={(e) => setQty(e.target.value)} /></Field>
        <div className="flex flex-col justify-end text-sm">
          <span className="text-muted">Notional {inr(Number(qty) * s.entry_price, { whole: true })}</span>
          <span className="text-down">Max loss {inr(Number(qty) * (s.entry_price - s.stop_price))}</span>
        </div>
      </div>
      {g && (
        <div className="mt-3">
          <div className="flex items-center gap-2">
            <Badge tone={g.verdict === "PASS" ? "up" : "down"}>{g.verdict}</Badge>
            <span className="font-mono text-[11px] text-muted">fingerprint {g.fingerprint}</span>
          </div>
          {g.blocks.map((b) => <p key={b.check + b.message} className="mt-1 text-xs text-down">✕ {b.message}</p>)}
          {g.warnings.map((w) => <p key={w} className="mt-1 text-xs text-warn">! {w}</p>)}
        </div>
      )}
      <div className="mt-4 rounded-xl border border-border bg-surface p-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="text-sm text-gray-300">Time machine</span>
          {tm?.verdict
            ? <Badge tone={VERDICT_TONE[tm.verdict.label]}>{tm.verdict.label.replaceAll("_", " ")}</Badge>
            : <Button size="sm" icon={FlaskConical} loading={tm?.loading} onClick={onTimeMachine}>Replay 10,000 sessions</Button>}
        </div>
        {tm?.error && <p className="mt-2 text-xs text-down">{tm.error}</p>}
        {tm?.verdict && <p className="mt-2 text-xs text-gray-300">{tm.verdict.headline}</p>}
        {tm?.monte_carlo && (
          <p className="mt-1 text-xs text-muted">Target {ratio(tm.monte_carlo.p_target)} · stop {ratio(tm.monte_carlo.p_stop)} · neither {ratio(tm.monte_carlo.p_neither)} ·{" "}
            <Link className="text-accent" to={`/trade/timemachine?${new URLSearchParams({ symbol: s.symbol, entry: s.entry_price, stop: s.stop_price, target: s.target_price, entry_time: s.entry_time || "", stop_rule: plan.stop_rule, range: plan.range_minutes, r: plan.target_r })}`}>full report</Link></p>
        )}
      </div>
      <Field label="Journal note (optional)" className="mt-3"><Textarea value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="Why this trade?" /></Field>
      {create.isError && <Notice tone="down" className="mt-3">{create.error.message}</Notice>}
      {create.isSuccess && <Notice tone="up" className="mt-3">{create.data.message}</Notice>}
      <Button variant="primary" className="mt-3 w-full" icon={Play} loading={create.isPending}
        disabled={!data.setup.actionable || g?.verdict !== "PASS"} onClick={() => create.mutate()}>
        Create paper order
      </Button>
      {!data.setup.actionable && <p className="mt-2 text-center text-xs text-muted">Orders need a live trigger inside today's entry window.</p>}
    </Card>
  )
}

export default function Planner() {
  const [params, setParams] = useSearchParams()
  const symbol = (params.get("symbol") || "").toUpperCase()
  const [plan, setPlan] = useState(DEFAULTS)
  const [submitted, setSubmitted] = useState(DEFAULTS)
  const [tmState, setTmState] = useState(null)
  const qc = useQueryClient()

  const analysis = useQuery({
    queryKey: ["analyze", symbol, submitted],
    queryFn: () => api.get(`/api/trading/analyze/${symbol}`, {
      setup: submitted.setup, level: submitted.setup === "level" ? submitted.level : undefined, range_minutes: submitted.range_minutes,
      interval: submitted.interval, stop_rule: submitted.stop_rule, stop_pct: submitted.stop_pct,
      stop_price: submitted.stop_rule === "price" ? submitted.stop_price : undefined, atr_k: submitted.atr_k, target_r: submitted.target_r,
    }),
    enabled: Boolean(symbol) && (submitted.setup !== "level" || Number(submitted.level) > 0),
    refetchInterval: (q) => (q.state.data?.setup?.live_session ? 60_000 : false),
  })
  const planKey = JSON.stringify([symbol, submitted, analysis.data?.setup?.entry_price, analysis.data?.setup?.stop_price])
  const tm = tmState?.key === planKey ? tmState.value : null
  const setTm = (value) => setTmState({ key: planKey, value })

  const runTm = async () => {
    const s = analysis.data.setup
    setTm({ loading: true })
    try {
      const res = await api.post("/api/trading/timemachine", {
        symbol: s.symbol, entry_price: s.entry_price, stop_price: s.stop_price, target_price: s.target_price,
        entry_time: s.entry_time || null, range_minutes: Number(submitted.range_minutes), stop_rule: submitted.stop_rule,
        target_r: Number(submitted.target_r), stop_pct: Number(submitted.stop_pct), atr_k: Number(submitted.atr_k),
      })
      setTm(res)
    } catch (err) { setTm({ error: err.message }) }
  }

  const watch = useMutation({
    mutationFn: () => api.post("/api/trading/watch", { symbol, setup: submitted.setup, level: submitted.setup === "level" ? Number(submitted.level) : null, range_minutes: Number(submitted.range_minutes) }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["watched-setups"] }),
  })

  return (
    <>
      <PageHeader eyebrow="Trade" title="Planner" subtitle="Rule-based NSE intraday plans: trigger, stop, target, position size and a risk gate before any paper order." />
      <SessionBanner />
      <Card className="mb-6">
        <div className="mb-4 flex flex-wrap items-end gap-3">
          <Field label="Stock" className="min-w-[240px] flex-1">
            <SymbolSearch placeholder={symbol || "Search a stock to plan…"} onSelect={(s) => setParams({ symbol: s })} />
          </Field>
          {symbol && <span className="rounded-lg border border-accent/40 bg-accent/10 px-3 py-2 font-mono text-sm text-accent">{symbol}</span>}
        </div>
        <PlanForm value={plan} onChange={setPlan} />
        <div className="mt-4 flex flex-wrap gap-2">
          <Button variant="primary" icon={Sparkles} disabled={!symbol} loading={analysis.isFetching} onClick={() => {
            setSubmitted({ ...plan })
            if (JSON.stringify(plan) === JSON.stringify(submitted)) analysis.refetch()
          }}>Analyze</Button>
          {symbol && analysis.data && analysis.data.setup.status !== "TRIGGERED" && (
            <Button icon={BellRing} loading={watch.isPending} onClick={() => watch.mutate()}>Notify me when it triggers</Button>
          )}
          {watch.isSuccess && <span className="self-center text-xs text-up">Watching {symbol} for today's session.</span>}
          {watch.isError && <span className="self-center text-xs text-down">{watch.error.message}</span>}
        </div>
      </Card>

      {!symbol && <EmptyState title="Pick a stock" body="Search above, or open one from the scanner." action={<Link to="/trade"><Button>Go to scanner</Button></Link>} />}
      {symbol && analysis.isLoading && <LoadingBlock rows={4} />}
      {analysis.isError && <ErrorState error={analysis.error} onRetry={() => analysis.refetch()} />}
      {analysis.data && (
        <div className="grid gap-4 lg:grid-cols-3">
          <div className="space-y-4 lg:col-span-2">
            <SetupSummary data={analysis.data} />
            <Card><CardHeader title="Headlines" /><NewsList items={analysis.data.news} limit={6} compact /></Card>
          </div>
          <OrderPanel key={planKey} data={analysis.data} plan={submitted} tm={tm} onTimeMachine={runTm} />
        </div>
      )}
      <div className="mt-6"><PaperTrades /></div>
    </>
  )
}
