import { useState } from "react"
import { Link } from "react-router-dom"
import { useQuery, useQueryClient } from "@tanstack/react-query"
import { Briefcase, ChevronDown, ChevronUp, RefreshCw, Sparkles, Zap } from "lucide-react"
import { api } from "../../lib/api"
import { useAuth } from "../../lib/authContext"
import { inr, pct, signed, tone } from "../../lib/format"
import { REGIME_TONE } from "../../lib/constants"
import { Badge, Button, Card, CardHeader, Change, EmptyState, ErrorState, LoadingBlock, PageHeader, Stat } from "../../ui"
import { cx } from "../../lib/cx"
import NewsList from "../../components/NewsList"

const ACTION_TONE = { BUY: "up", SELL: "down", HOLD: "warn", "WATCH CLOSELY": "info" }
const SENTIMENT_TONE = { positive: "up", negative: "down", neutral: "neutral" }

function MarketPulse() {
  const q = useQuery({ queryKey: ["market", "pulse"], queryFn: () => api.get("/api/v1/market/pulse"), refetchInterval: 5 * 60_000 })
  if (q.isLoading) return <LoadingBlock rows={1} />
  if (q.isError) return null
  const d = q.data
  return (
    <div className="mb-6 grid grid-cols-2 gap-3 md:grid-cols-4 lg:grid-cols-5">
      {d.indices.map((i) => (
        <div key={i.name} className="rounded-xl border border-border bg-card px-4 py-3">
          <p className="text-xs text-muted">{i.name}</p>
          <p className="mt-1 font-mono font-semibold text-white">{i.price ? i.price.toLocaleString("en-IN") : "—"}</p>
          <Change value={i.change_percent} className="text-xs" />
        </div>
      ))}
      <div className="rounded-xl border border-border bg-card px-4 py-3">
        <p className="text-xs text-muted">Market regime</p>
        <div className="mt-1.5"><Badge tone={REGIME_TONE[d.regime] || "neutral"}>{d.regime}</Badge></div>
        {d.regime_score != null && <p className="mt-1 text-xs text-muted">Score {Math.round(d.regime_score)}</p>}
      </div>
    </div>
  )
}

function DigestCard({ item }) {
  const [open, setOpen] = useState(false)
  const ai = item.ai_summary || {}
  return (
    <Card className={cx("border-l-2", item.pnl >= 0 ? "border-l-up/60" : "border-l-down/60")}>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <Link to={`/stock/${item.symbol}`} className="font-display font-semibold text-white hover:text-accent">{item.company_name}</Link>
          <p className="font-mono text-xs text-muted">{item.symbol} · {item.quantity} @ {inr(item.buy_price)}</p>
        </div>
        <div className="text-right">
          <p className="font-mono font-semibold text-white">{inr(item.current_price)}</p>
          <Change value={item.change_percent} className="text-xs" />
          {item.moving && <Badge tone="warn" className="ml-1">MOVING</Badge>}
        </div>
      </div>
      <div className="mt-3 flex items-center justify-between rounded-lg bg-surface px-3 py-2 text-sm">
        <span className="text-muted">P&amp;L</span>
        <span className={cx("font-mono font-semibold", item.pnl >= 0 ? "text-up" : "text-down")}>
          {signed(item.pnl)} ({pct(item.pnl_percent)})
        </span>
      </div>
      {ai.summary && (
        <div className="mt-3 rounded-lg border border-info/20 bg-info/5 p-3 text-sm text-gray-200">
          <p>{ai.summary}</p>
          {ai.key_point && <p className="mt-2 text-xs text-info">{ai.key_point}</p>}
        </div>
      )}
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <Badge tone={ACTION_TONE[item.action] || "neutral"}>{item.action}</Badge>
        <Badge tone={SENTIMENT_TONE[item.sentiment]}>{item.sentiment}</Badge>
        {ai.risk_level && <Badge tone={ai.risk_level === "high" ? "down" : ai.risk_level === "low" ? "up" : "warn"}>risk {ai.risk_level}</Badge>}
        {item.news_count > 0 && (
          <button onClick={() => setOpen((o) => !o)} className="ml-auto flex items-center gap-1 text-xs text-muted hover:text-white">
            {item.news_count} headlines {open ? <ChevronUp size={12} /> : <ChevronDown size={12} />}
          </button>
        )}
      </div>
      {open && <div className="mt-2"><NewsList items={item.news_items} compact /></div>}
    </Card>
  )
}

export default function Dashboard() {
  const { user } = useAuth()
  const qc = useQueryClient()
  const [refreshing, setRefreshing] = useState(false)
  const digest = useQuery({ queryKey: ["digest"], queryFn: () => api.get("/api/v1/digest"), staleTime: 10 * 60_000 })

  const refresh = async () => {
    setRefreshing(true)
    try { qc.setQueryData(["digest"], await api.get("/api/v1/digest", { force: true })) } finally { setRefreshing(false) }
  }

  const hour = new Date().toLocaleString("en-IN", { timeZone: "Asia/Kolkata", hour: "numeric", hour12: false })
  const greeting = hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening"
  const s = digest.data?.summary

  return (
    <>
      <PageHeader eyebrow="Daily digest" title={`${greeting}${user?.display_name ? `, ${user.display_name}` : ""}`}
        subtitle="Your holdings with live prices, headlines and an AI read on what matters today."
        actions={<Button icon={RefreshCw} loading={refreshing} onClick={refresh}>Refresh</Button>} />
      <MarketPulse />
      {digest.isLoading && <LoadingBlock rows={4} />}
      {digest.isError && <ErrorState error={digest.error} onRetry={() => digest.refetch()} />}
      {digest.data && !digest.data.digest.length && (
        <EmptyState icon={Briefcase} title="No holdings yet"
          body="Add the stocks you own and the digest will summarise their news and moves every day."
          action={<Link to="/portfolio"><Button variant="primary">Add holdings</Button></Link>} />
      )}
      {digest.data?.digest.length > 0 && (
        <>
          <div className="mb-6 grid grid-cols-2 gap-3 md:grid-cols-4">
            <Stat label="Value" value={inr(s.value, { whole: true })} />
            <Stat label="Invested" value={inr(s.cost, { whole: true })} />
            <Stat label="P&L" value={signed(s.pnl)} tone={tone(s.pnl)} />
            <Stat label="Return" value={pct(s.pnl_percent)} tone={tone(s.pnl_percent)} />
          </div>
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {digest.data.digest.map((item) => <DigestCard key={item.symbol} item={item} />)}
          </div>
        </>
      )}
      <Card className="mt-6">
        <CardHeader icon={Zap} title="Quick actions" />
        <div className="flex flex-wrap gap-2">
          <Link to="/trade"><Button icon={Sparkles}>Today's setups</Button></Link>
          <Link to="/research/screener"><Button>MA convergence screener</Button></Link>
          <Link to="/ipo"><Button>IPO research</Button></Link>
          <Link to="/alerts"><Button>Manage alerts</Button></Link>
        </div>
      </Card>
    </>
  )
}
