import { useMemo, useState } from "react"
import { Link, useParams } from "react-router-dom"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Bell, Bot, CandlestickChart, Eye, Gauge, Newspaper } from "lucide-react"
import { api } from "../../lib/api"
import { useWatchlist } from "../../lib/hooks"
import { int, inr, num } from "../../lib/format"
import { Badge, Button, Card, CardHeader, Change, ErrorState, KeyValue, LoadingBlock, ScoreBar, Skeleton, Tabs } from "../../ui"
import PriceChart from "../../components/PriceChart"
import NewsList from "../../components/NewsList"

const PERIODS = ["1M", "3M", "6M", "1Y", "2Y"]
const MA_LINES = [
  { key: "ema9", color: "#fbbf24", title: "EMA9" },
  { key: "ema21", color: "#f472b6", title: "EMA21" },
  { key: "ma20", color: "#60a5fa", title: "MA20" },
  { key: "ma50", color: "#a78bfa", title: "MA50" },
  { key: "ma200", color: "#e5e7eb", title: "MA200" },
]
const STANCE_TONE = { "Strong Bullish": "up", Bullish: "up", Neutral: "warn", Bearish: "down" }

function ChartCard({ symbol }) {
  const [period, setPeriod] = useState("6M")
  const [shown, setShown] = useState(["ma20", "ma50", "ma200"])
  const chart = useQuery({ queryKey: ["chart", symbol, period], queryFn: () => api.get(`/stock/chart/${symbol}`, { period }), staleTime: 5 * 60_000 })
  const lines = useMemo(() => MA_LINES.filter((l) => shown.includes(l.key)).map((l) => ({ ...l, data: chart.data?.[l.key] || [] })), [chart.data, shown])
  return (
    <Card>
      <CardHeader icon={CandlestickChart} title="Price chart" actions={
        <Tabs value={period} onChange={setPeriod} tabs={PERIODS.map((p) => ({ value: p, label: p }))} />} />
      <div className="mb-3 flex flex-wrap gap-1.5">
        {MA_LINES.map((l) => (
          <button key={l.key} onClick={() => setShown((s) => (s.includes(l.key) ? s.filter((x) => x !== l.key) : [...s, l.key]))}
            className="rounded-full border px-2 py-0.5 text-[11px]"
            style={{ borderColor: shown.includes(l.key) ? l.color : "#2a2a38", color: shown.includes(l.key) ? l.color : "#8b8fa3" }}>
            {l.title}
          </button>
        ))}
      </div>
      {chart.isLoading ? <Skeleton className="h-[380px]" /> : chart.isError ? <ErrorState error={chart.error} onRetry={() => chart.refetch()} />
        : <PriceChart candles={chart.data.candles} lines={lines} />}
    </Card>
  )
}

function Technicals({ ta }) {
  const ma = ta.moving_averages || {}
  const pv = ta.pivot_points || {}
  return (
    <Card>
      <CardHeader icon={Gauge} title="Technicals" subtitle="Daily bars; Wilder RSI(14)." actions={
        <Badge tone={STANCE_TONE[ta.overall_stance] || "neutral"}>{ta.overall_stance}</Badge>} />
      <div className="mb-4">
        <div className="mb-1 flex justify-between text-xs"><span className="text-muted">Setup score</span><span className="font-mono">{ta.setup_score}/100</span></div>
        <ScoreBar value={ta.setup_score} />
      </div>
      <KeyValue items={[
        ["RSI (14)", num(ta.rsi_14, 1)],
        ["MACD hist.", num(ta.macd?.histogram, 2)],
        ["Volume", `${int(ta.volume)} (${ta.volume_status})`],
        ["20-day avg vol.", int(ta.avg_volume_20)],
        ["MA alignment", ma.ma_signal],
        ["MA50 / MA200", ma.cross_signal?.split(" (")[0]],
        ["EMA9 / EMA21", `${num(ma.ema9)} / ${num(ma.ema21)}`],
        ["MA20 / 50 / 200", `${num(ma.ma20, 0)} / ${num(ma.ma50, 0)} / ${num(ma.ma200, 0)}`],
        ["Bollinger", ta.bollinger_bands ? `${num(ta.bollinger_bands.lower, 0)} – ${num(ta.bollinger_bands.upper, 0)}` : "—"],
        ["Regime", ta.market_regime?.replaceAll("_", " ")],
      ]} />
      <p className="mb-2 mt-4 text-xs font-medium uppercase tracking-wider text-muted">Pivot levels</p>
      <div className="grid grid-cols-7 gap-1 text-center text-xs">
        {["s3", "s2", "s1", "pivot", "r1", "r2", "r3"].map((k) => (
          <div key={k} className="rounded-lg bg-surface py-1.5">
            <p className={k.startsWith("s") ? "text-down" : k.startsWith("r") ? "text-up" : "text-white"}>{k.toUpperCase()}</p>
            <p className="font-mono text-gray-200">{num(pv[k], 0)}</p>
          </div>
        ))}
      </div>
    </Card>
  )
}

function AiDigest({ ai }) {
  if (!ai) return null
  const setup = ai.trade_setup || {}
  return (
    <Card>
      <CardHeader icon={Bot} title="AI technical read" subtitle="Generated from the numbers on this page. Not advice."
        actions={ai.technical_stance && <Badge tone={STANCE_TONE[ai.technical_stance] || "info"}>{ai.technical_stance}</Badge>} />
      <p className="text-sm text-gray-200">{ai.summary}</p>
      {ai.market_structure && <p className="mt-2 text-sm text-muted">{ai.market_structure}</p>}
      <div className="mt-4 grid gap-3 sm:grid-cols-2">
        <div>
          <p className="mb-1 text-xs uppercase tracking-wider text-muted">Support</p>
          {(ai.key_support_zones || []).map((z) => <p key={z.zone} className="text-sm"><span className="font-mono text-down">{z.zone}</span> <span className="text-xs text-muted">{z.strength}</span></p>)}
        </div>
        <div>
          <p className="mb-1 text-xs uppercase tracking-wider text-muted">Resistance</p>
          {(ai.key_resistance_zones || []).map((z) => <p key={z.zone} className="text-sm"><span className="font-mono text-up">{z.zone}</span> <span className="text-xs text-muted">{z.strength}</span></p>)}
        </div>
      </div>
      {setup.action && setup.action !== "NONE" && (
        <div className="mt-4 rounded-xl border border-border bg-surface p-3">
          <p className="mb-2 text-xs uppercase tracking-wider text-muted">Swing idea ({setup.action})</p>
          <KeyValue cols={2} items={[["Entry", inr(setup.entry)], ["Stop", inr(setup.stop_loss)], ["Target 1", inr(setup.target_1)], ["Risk:reward", setup.risk_reward]]} />
          {setup.trigger && <p className="mt-2 text-xs text-muted">Trigger: {setup.trigger}</p>}
        </div>
      )}
      {ai.invalidation && <p className="mt-3 text-xs text-warn">Invalidation: {ai.invalidation}</p>}
    </Card>
  )
}

export default function StockDetail() {
  const { symbol: raw } = useParams()
  const symbol = raw.toUpperCase().replace(/\.NS$|\.BO$/, "")
  const qc = useQueryClient()
  const research = useQuery({ queryKey: ["research", symbol], queryFn: () => api.get(`/api/v1/research/${symbol}`), staleTime: 5 * 60_000 })
  const watch = useWatchlist()
  const watching = watch.data?.some((w) => w.symbol === symbol)
  const addWatch = useMutation({
    mutationFn: () => api.post("/user/watchlist/", { symbol, company_name: research.data?.quote?.company_name || "" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["watchlist"] }),
  })

  const q = research.data?.quote
  return (
    <>
      <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="mb-1 text-xs font-medium uppercase tracking-wider text-accent">NSE · {symbol}</p>
          <h1 className="font-display text-2xl font-bold text-white sm:text-3xl">{q?.company_name || symbol}</h1>
          {q && (
            <div className="mt-1 flex flex-wrap items-baseline gap-3">
              <span className="font-mono text-2xl text-white">{inr(q.current_price)}</span>
              <Change value={q.change_percent} />
              {q.moving && <Badge tone="warn">MOVING</Badge>}
              {q.week52_high > 0 && <span className="text-xs text-muted">52W {inr(q.week52_low)} – {inr(q.week52_high)}</span>}
            </div>
          )}
        </div>
        <div className="flex flex-wrap gap-2">
          <Button icon={Eye} disabled={watching} loading={addWatch.isPending} onClick={() => addWatch.mutate()}>{watching ? "On watchlist" : "Watch"}</Button>
          <Link to={`/alerts?symbol=${symbol}`}><Button icon={Bell}>Alert</Button></Link>
          <Link to={`/trade/planner?symbol=${symbol}`}><Button variant="primary" icon={CandlestickChart}>Plan a trade</Button></Link>
        </div>
      </div>
      <div className="grid gap-4 lg:grid-cols-3">
        <div className="space-y-4 lg:col-span-2">
          <ChartCard symbol={symbol} />
          {research.isLoading ? <LoadingBlock rows={2} /> : research.isError
            ? <ErrorState error={research.error} onRetry={() => research.refetch()} />
            : <AiDigest ai={research.data.ai_digest} />}
        </div>
        <div className="space-y-4">
          {research.data && <Technicals ta={research.data.ta_data} />}
          <Card>
            <CardHeader icon={Newspaper} title="Headlines" />
            {research.isLoading ? <LoadingBlock rows={3} /> : <NewsList items={research.data?.news} limit={8} compact />}
          </Card>
        </div>
      </div>
    </>
  )
}
