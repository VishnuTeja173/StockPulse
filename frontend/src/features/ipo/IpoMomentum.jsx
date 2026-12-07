import { useState } from "react"
import { Link } from "react-router-dom"
import { useQuery } from "@tanstack/react-query"
import { Rocket } from "lucide-react"
import { api } from "../../lib/api"
import { date, inr, num, pct } from "../../lib/format"
import { REGIME_TONE } from "../../lib/constants"
import { Badge, Card, CardHeader, EmptyState, ErrorState, LoadingBlock, PageHeader, ScoreBar, Select, Stat, Table, Tabs } from "../../ui"
import { BuyPct, PhaseBadge } from "./ipoUi"

const MOMENTUM_TONE = { "STRONG MOMENTUM PATTERN": "up", "MOMENTUM PATTERN": "up", WATCH: "warn", NEUTRAL: "neutral", "HIGH RISK": "down", "INSUFFICIENT DATA": "neutral" }

function MomentumCard({ e }) {
  const m = e.momentum
  return (
    <Card>
      <div className="mb-3 flex items-start justify-between gap-3">
        <div>
          <Link to={`/ipo/${e.company_id}`} className="font-display font-semibold text-white hover:text-accent">{m.company}</Link>
          <div className="mt-1 flex flex-wrap gap-1.5"><PhaseBadge phase={e.ipo_phase} /><Badge>{e.segment}</Badge>
            <Badge tone={MOMENTUM_TONE[m.research_status]}>{m.research_status}</Badge></div>
        </div>
        <div className="text-right">
          <p className="font-mono text-2xl font-semibold text-white">{num(m.momentum_score, 0)}</p>
          <p className="text-[11px] text-muted">momentum</p>
        </div>
      </div>
      <ScoreBar value={m.momentum_score} />
      <div className="mt-3 grid grid-cols-4 gap-2 text-center text-xs">
        {[20, 30, 40, 50].map((t) => (
          <div key={t} className="rounded-lg bg-surface py-1.5"><p className="text-muted">30d &gt;{t}%</p><p className="font-mono text-white">{num(m[`likelihood_30d_${t}_plus`], 0)}%</p></div>
        ))}
      </div>
      <div className="mt-3 grid grid-cols-3 gap-2 text-xs">
        <span className="text-muted">GMP <span className="font-mono text-gray-200">{inr(e.gmp)}</span></span>
        <span className="text-muted">Buy % <BuyPct value={e.buy_analysis?.buy_percentage} /></span>
        <span className="text-muted">Lists <span className="text-gray-200">{date(e.listing_date)}</span></span>
      </div>
      <div className="mt-3 space-y-0.5">
        {m.positive_factors.slice(0, 3).map((f) => <p key={f} className="text-xs text-up">{f}</p>)}
        {m.negative_factors.slice(0, 3).map((f) => <p key={f} className="text-xs text-down">{f}</p>)}
      </div>
    </Card>
  )
}

function Benchmark() {
  const q = useQuery({ queryKey: ["ipo", "benchmark"], queryFn: () => api.get("/api/ipo/momentum/benchmark"), staleTime: Infinity })
  if (q.isLoading) return <LoadingBlock />
  if (q.isError) return <ErrorState error={q.error} />
  return (
    <Card padded={false} className="p-2">
      <p className="px-3 py-2 text-sm text-muted">{q.data.benchmark_cohort}: Engine B's call before listing vs what actually happened over 30 days.</p>
      <Table rows={q.data.evaluations} rowKey={(r) => r.features.record_id} columns={[
        { key: "company", label: "IPO", render: (r) => <span className="text-white">{r.features.company}</span> },
        { key: "date", label: "Decision", render: (r) => r.features.decision_date },
        { key: "score", label: "Momentum", align: "right", render: (r) => num(r.momentum.momentum_score, 0) },
        { key: "status", label: "Call", render: (r) => <Badge tone={MOMENTUM_TONE[r.momentum.research_status]}>{r.momentum.research_status}</Badge> },
        { key: "p20", label: "P(>20%)", align: "right", render: (r) => `${num(r.momentum.likelihood_30d_20_plus, 0)}%` },
        { key: "list", label: "Listing day", align: "right", render: (r) => pct(r.outcomes.listing_day_return_pct) },
        { key: "r30", label: "30-day", align: "right", render: (r) => pct(r.outcomes.return_30d_pct) },
        { key: "max", label: "Max gain", align: "right", render: (r) => pct(r.outcomes.maximum_gain_within_30d_pct) },
      ]} />
    </Card>
  )
}

export default function IpoMomentum() {
  const [tab, setTab] = useState("active")
  const [lastListed, setLastListed] = useState(3)
  const q = useQuery({ queryKey: ["ipo", "momentum", lastListed], queryFn: () => api.get("/api/ipo/momentum/active", { last_listed: lastListed }), enabled: tab === "active" })
  const d = q.data
  return (
    <>
      <PageHeader eyebrow="Research" title="IPO listing momentum"
        subtitle="Engine B: short-term listing-pop odds from subscription quality, issue structure, valuation, market regime and similar past IPOs." />
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <Tabs value={tab} onChange={setTab} tabs={[{ value: "active", label: "Going to list" }, { value: "benchmark", label: "2024 benchmark" }]} />
        {tab === "active" && <Select className="w-auto" value={lastListed} onChange={(e) => setLastListed(Number(e.target.value))}
          options={[0, 3, 5, 10].map((n) => ({ value: n, label: `+ last ${n} listed` }))} />}
      </div>
      {tab === "benchmark" && <Benchmark />}
      {tab === "active" && (q.isLoading ? <LoadingBlock rows={4} /> : q.isError ? <ErrorState error={q.error} onRetry={() => q.refetch()} /> : (
        <>
          <div className="mb-6 grid grid-cols-2 gap-3 md:grid-cols-4">
            <Stat label="Evaluated" value={d.total_evaluated} sub={d.cohort_rule} />
            <Stat label="High momentum" value={d.cohort_summary.high_momentum_count} tone="up" />
            <Stat label="Avg momentum" value={num(d.cohort_summary.avg_momentum_score, 0)} />
            <Stat label="Market regime" value={<Badge tone={REGIME_TONE[d.market_regime?.market_regime || d.market_regime]}>{d.market_regime?.market_regime || d.market_regime || "—"}</Badge>} />
          </div>
          {!d.evaluations.length
            ? <EmptyState icon={Rocket} title="No IPOs in the window" body="Nothing is open, upcoming or recently listed right now." />
            : <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">{d.evaluations.map((e) => <MomentumCard key={e.company_id} e={e} />)}</div>}
        </>
      ))}
    </>
  )
}
