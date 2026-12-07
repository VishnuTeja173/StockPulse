import { useState } from "react"
import { Link, useParams } from "react-router-dom"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { ArrowLeft, Clock, MessageSquare, RefreshCw, Target } from "lucide-react"
import { api } from "../../lib/api"
import { crore, date, dateTime, inr, num, pct } from "../../lib/format"
import { Badge, Button, Card, CardHeader, EmptyState, ErrorState, Input, KeyValue, LoadingBlock, Notice, ScoreBar, Stat, Table, Tabs } from "../../ui"
import { BuyPct, PhaseBadge, StatusBadge } from "./ipoUi"
import { decisionInfo } from "./ipoData"

const SCORE_ROWS = [
  ["fundamental_quality", "Fundamental quality"], ["business_quality", "Business quality"], ["governance", "Governance"],
  ["valuation", "Valuation"], ["ipo_quality", "IPO structure"], ["growth", "Growth"], ["profitability", "Profitability"],
  ["cash_flow", "Cash flow"], ["balance_sheet", "Balance sheet"], ["moat", "Moat"], ["stability", "Stability"],
  ["risk", "Risk (higher = safer)"], ["confidence", "Data confidence"],
]

function BuyTab({ company }) {
  const qc = useQueryClient()
  const analyze = useMutation({
    mutationFn: () => api.post(`/api/ipo/companies/${company.id}/analyze`),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["ipo"] }) },
  })
  const b = company.buy_analysis || {}
  const s = company.sentiment
  return (
    <div className="space-y-4">
      <Card>
        <CardHeader icon={Target} title="Buy %" subtitle={b.is_live_refreshed ? `Live analysis ${dateTime(b.analyzed_at)}` : "Estimate from stored data; run a live analysis for current price, technicals and sentiment."}
          actions={<Button icon={RefreshCw} loading={analyze.isPending} onClick={() => analyze.mutate()}>Run live analysis</Button>} />
        {analyze.isError && <Notice tone="down" className="mb-3">{analyze.error.message}</Notice>}
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <Stat label="Buy % (now)" value={<BuyPct value={b.buy_percentage} live={b.is_live_refreshed} />} sub={b.action_label} />
          <Stat label="Subscribe (primary)" value={<BuyPct value={b.primary_buy_pct} />} />
          <Stat label="Buy after listing" value={<BuyPct value={b.secondary_buy_pct} />} sub={b.secondary_action} />
          <Stat label="Suggested allocation" value={b.suggested_allocation_pct != null ? `${num(b.suggested_allocation_pct, 1)}%` : "—"} sub="of IPO budget" />
        </div>
        <div className="mt-4">
          <KeyValue cols={4} items={[
            ["Live price", inr(b.live_price)], ["vs issue", pct(b.return_vs_issue_pct)], ["vs listing", pct(b.return_vs_listing_pct)],
            ["Live P/E", num(b.live_pe, 1)], ["Technicals", b.technical_stance], ["RSI", num(b.rsi_14, 1)],
            ["Fundamental part", num(b.fundamental_component, 0)], ["Sentiment part", num(b.sentiment_component, 0)],
          ]} />
        </div>
        {b.entry_strategy && <p className="mt-3 text-sm text-gray-200">{b.entry_strategy}</p>}
        <div className="mt-3 grid gap-3 md:grid-cols-2">
          <div>{(b.reasons_for || []).map((r) => <p key={r} className="text-sm text-up">+ {r}</p>)}</div>
          <div>{(b.reasons_against || []).map((r) => <p key={r} className="text-sm text-down">− {r}</p>)}</div>
        </div>
      </Card>
      <SentimentCard company={company} sentiment={s} />
    </div>
  )
}

function SentimentCard({ company, sentiment }) {
  const qc = useQueryClient()
  const refresh = useMutation({
    mutationFn: () => api.get(`/api/ipo/companies/${company.id}/sentiment`, { force_refresh: true }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["ipo"] }),
  })
  const s = sentiment
  return (
    <Card>
      <CardHeader icon={MessageSquare} title="News & social sentiment"
        subtitle={s ? `${s.news_count} news · ${s.social_count} social · ${dateTime(s.analyzed_at)}` : "Not analysed yet"}
        actions={<Button size="sm" icon={RefreshCw} loading={refresh.isPending} onClick={() => refresh.mutate()}>Refresh</Button>} />
      {refresh.isError && <Notice tone="down" className="mb-3">{refresh.error.message}</Notice>}
      {!s ? <p className="text-sm text-muted">Refresh to collect headlines and posts about this issue.</p> : (
        <>
          <div className="mb-3 flex flex-wrap gap-2">
            <Badge tone={s.overall_sentiment_score >= 60 ? "up" : s.overall_sentiment_score <= 40 ? "down" : "warn"}>{s.sentiment_label} · {num(s.overall_sentiment_score, 0)}</Badge>
            <Badge tone="info">buzz {s.buzz_level}</Badge>
          </div>
          {s.summary && <p className="text-sm text-gray-200">{s.summary}</p>}
          <div className="mt-3 grid gap-3 md:grid-cols-2">
            <div>{(s.bull_signals || []).map((r) => <p key={r} className="text-xs text-up">+ {r}</p>)}</div>
            <div>{(s.bear_signals || []).map((r) => <p key={r} className="text-xs text-down">− {r}</p>)}</div>
          </div>
          {(s.sample_items || []).length > 0 && (
            <ul className="mt-3 divide-y divide-border/60">
              {s.sample_items.slice(0, 6).map((it, i) => (
                <li key={i} className="py-2 text-sm">
                  {it.link ? <a href={it.link} target="_blank" rel="noreferrer" className="text-gray-200 hover:text-white">{it.title || it.text}</a> : <span>{it.title || it.text}</span>}
                  <span className="ml-2 text-xs text-muted">{it.source}</span>
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </Card>
  )
}

function ListingTab({ company }) {
  const d = company.ipo_detail || {}
  const info = decisionInfo(company.ipo_summary?.listing_day_decision || d.listing_day_decision)
  return (
    <Card>
      <CardHeader title="Listing-day strategy" />
      {info ? <Notice tone={info.tone} className="mb-4"><b>{info.label}.</b> {info.text}</Notice>
        : <p className="mb-4 text-sm text-muted">No listing-day decision is available for this issue yet.</p>}
      <KeyValue items={[
        ["Segment", `${company.segment} (${company.exchange})`], ["Issue price", inr(d.issue_price)],
        ["Price band", d.price_band_low ? `${inr(d.price_band_low)} – ${inr(d.price_band_high)}` : "—"], ["GMP", inr(d.gmp)],
        ["Subscription (total)", d.subscription_total ? `${num(d.subscription_total, 2)}×` : "—"], ["QIB", d.subscription_qib ? `${num(d.subscription_qib, 2)}×` : "—"],
        ["NII", d.subscription_nii ? `${num(d.subscription_nii, 2)}×` : "—"], ["Retail", d.subscription_retail ? `${num(d.subscription_retail, 2)}×` : "—"],
        ["Fresh issue", crore(d.fresh_issue_cr)], ["Offer for sale", crore(d.ofs_cr)],
        ["Listing price", inr(d.listing_price)], ["Listing gain", pct(d.listing_gain_loss_pct)],
      ]} />
    </Card>
  )
}

function ScoresTab({ company }) {
  const s = company.score
  if (!s) return <EmptyState title="Not scored yet" body="Scores appear once financial statements are loaded for this company." />
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card>
        <CardHeader title={`Research score ${num(s.final_research_score, 0)}/100`} subtitle={`Model v${s.scoring_model_version} · ${dateTime(s.calculated_at)}`} actions={<StatusBadge status={s.status} />} />
        {s.is_critical_override && <Notice tone="down" className="mb-3">Critical override: {s.override_reason}</Notice>}
        <div className="space-y-2.5">
          {SCORE_ROWS.map(([k, label]) => (
            <div key={k}>
              <div className="mb-1 flex justify-between text-xs"><span className="text-gray-300">{label}</span><span className="font-mono">{num(s[k], 0)}</span></div>
              <ScoreBar value={s[k]} />
            </div>
          ))}
        </div>
      </Card>
      <Card>
        <CardHeader title="Why" />
        {s.positive_factors.map((f) => <p key={f} className="mb-1 text-sm text-up">+ {f}</p>)}
        {s.negative_factors.map((f) => <p key={f} className="mb-1 text-sm text-down">− {f}</p>)}
        {s.warnings.map((f) => <p key={f} className="mb-1 text-sm text-warn">! {f}</p>)}
        {!s.positive_factors.length && !s.negative_factors.length && <p className="text-sm text-muted">No factor explanations stored.</p>}
      </Card>
    </div>
  )
}

function FinancialsTab({ id }) {
  const [period, setPeriod] = useState("annual")
  const q = useQuery({ queryKey: ["ipo", "financials", id, period], queryFn: () => api.get(`/api/ipo/companies/${id}/financials`, { period_type: period }) })
  return (
    <Card>
      <CardHeader title="Financial statements" actions={<Tabs value={period} onChange={setPeriod} tabs={[{ value: "annual", label: "Annual" }, { value: "quarterly", label: "Quarterly" }]} />} />
      {q.isLoading ? <LoadingBlock /> : q.isError ? <ErrorState error={q.error} /> : !q.data.periods.length
        ? <EmptyState title="No statements loaded" /> : (
          <>
            <div className="mb-4 grid grid-cols-2 gap-3 md:grid-cols-4">
              <Stat label="Revenue CAGR" value={pct(q.data.growth_summary.revenue_cagr_3y)} />
              <Stat label="PAT CAGR" value={pct(q.data.growth_summary.pat_cagr_3y)} />
              <Stat label="Revenue consistency" value={num(q.data.growth_summary.revenue_consistency, 0)} />
              <Stat label="PAT consistency" value={num(q.data.growth_summary.pat_consistency, 0)} />
            </div>
            <Table rows={q.data.periods} rowKey={(p) => p.period_end_date} dense columns={[
              { key: "fy", label: "Period", render: (p) => p.fiscal_year || p.period_end_date },
              { key: "rev", label: "Revenue (Cr)", align: "right", render: (p) => num(p.income_statement.revenue, 0) },
              { key: "ebitda", label: "EBITDA", align: "right", render: (p) => num(p.income_statement.ebitda, 0) },
              { key: "pat", label: "PAT", align: "right", render: (p) => num(p.income_statement.pat, 0) },
              { key: "cfo", label: "CFO", align: "right", render: (p) => num(p.cash_flow.cfo, 0) },
              { key: "debt", label: "Debt", align: "right", render: (p) => num(p.balance_sheet.total_debt, 0) },
              { key: "roe", label: "ROE %", align: "right", render: (p) => num(p.ratios.roe, 1) },
              { key: "roce", label: "ROCE %", align: "right", render: (p) => num(p.ratios.roce, 1) },
              { key: "npm", label: "PAT margin %", align: "right", render: (p) => num(p.ratios.net_margin ?? p.ratios.pat_margin, 1) },
              { key: "de", label: "D/E", align: "right", render: (p) => num(p.ratios.debt_to_equity, 2) },
            ]} />
          </>
        )}
    </Card>
  )
}

function DetailsTab({ company }) {
  const d = company.ipo_detail || {}
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card>
        <CardHeader title="Issue details" />
        <KeyValue items={[
          ["Opens", date(d.ipo_open_date)], ["Closes", date(d.ipo_close_date)], ["Lists", date(company.listing_date)],
          ["Lot size", d.lot_size], ["Issue size", crore(d.issue_size_cr)], ["Face value", inr(company.face_value)],
          ["Promoter pre-IPO", d.promoter_holding_pre_ipo != null ? `${num(d.promoter_holding_pre_ipo, 1)}%` : "—"],
          ["Promoter post-IPO", d.promoter_holding_post_ipo != null ? `${num(d.promoter_holding_post_ipo, 1)}%` : "—"],
          ["ISIN", company.isin], ["Data source", company.source],
        ]} />
        {d.use_of_proceeds && <p className="mt-3 text-sm text-gray-300"><span className="text-muted">Use of proceeds: </span>{d.use_of_proceeds}</p>}
        {company.business_description && <p className="mt-3 text-sm text-gray-300">{company.business_description}</p>}
      </Card>
      <Card>
        <CardHeader title="Shareholding" />
        <Table rows={company.shareholdings} rowKey={(s) => s.as_of_date} dense empty={<p className="text-sm text-muted">No shareholding data.</p>} columns={[
          { key: "as_of_date", label: "As of" },
          { key: "promoter", label: "Promoter", align: "right", render: (s) => num(s.promoter, 1) },
          { key: "fii", label: "FII", align: "right", render: (s) => num(s.fii, 1) },
          { key: "dii", label: "DII", align: "right", render: (s) => num(s.dii, 1) },
          { key: "public", label: "Public", align: "right", render: (s) => num(s.public, 1) },
          { key: "pledge", label: "Pledge", align: "right", render: (s) => num(s.pledge, 1) },
        ]} />
      </Card>
    </div>
  )
}

function BacktestTab({ id }) {
  const [day, setDay] = useState("")
  const run = useMutation({ mutationFn: () => api.post(`/api/ipo/companies/${id}/backtest?decision_date=${day}`) })
  const r = run.data
  return (
    <Card>
      <CardHeader icon={Clock} title="Point-in-time backtest" subtitle="What the scoring engine would have said on a past date, using only statements published before it." />
      <div className="flex flex-wrap items-center gap-2">
        <Input type="date" className="w-auto" value={day} onChange={(e) => setDay(e.target.value)} />
        <Button variant="primary" disabled={!day} loading={run.isPending} onClick={() => run.mutate()}>Run backtest</Button>
      </div>
      {run.isError && <Notice tone="down" className="mt-3">{run.error.message}</Notice>}
      {r && (
        <div className="mt-4 space-y-3">
          <div className="flex flex-wrap gap-2"><StatusBadge status={r.research_status} />
            <span className="text-xs text-muted">{r.periods_used_count} periods used · latest {r.latest_period_used || "—"}</span></div>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            {Object.entries(r.backtest_metrics).filter(([k]) => k !== "decision_date").map(([k, v]) => (
              <Stat key={k} label={k.replaceAll("_", " ")} value={typeof v === "number" ? num(v, 1) : String(v ?? "—")} />
            ))}
          </div>
        </div>
      )}
    </Card>
  )
}

export default function IpoDetail() {
  const { id } = useParams()
  const [tab, setTab] = useState("buy")
  const q = useQuery({ queryKey: ["ipo", "detail", id], queryFn: () => api.get(`/api/ipo/companies/${id}`) })
  if (q.isLoading) return <LoadingBlock rows={5} />
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />
  const c = q.data
  return (
    <>
      <Link to="/ipo" className="mb-3 inline-flex items-center gap-1 text-sm text-muted hover:text-white"><ArrowLeft size={14} /> All IPOs</Link>
      <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
        <div>
          <div className="mb-1 flex flex-wrap items-center gap-2"><PhaseBadge phase={c.ipo_phase} /><Badge>{c.segment}</Badge><StatusBadge status={c.score?.status} /></div>
          <h1 className="font-display text-2xl font-bold text-white sm:text-3xl">{c.company_name}</h1>
          <p className="text-sm text-muted">{c.sector}{c.industry ? ` · ${c.industry}` : ""} · {c.ticker}</p>
        </div>
        {c.ipo_phase === "LISTED" && c.ticker && (
          <Link to={`/stock/${c.ticker.replace(/\.(NS|BO)$/, "")}`}><Button>Open stock page</Button></Link>
        )}
      </div>
      <Tabs className="mb-4" value={tab} onChange={setTab} tabs={[
        { value: "buy", label: "Buy % & sentiment" }, { value: "listing", label: "Listing day" }, { value: "scores", label: "Scores" },
        { value: "financials", label: "Financials" }, { value: "details", label: "Issue & shareholding" }, { value: "backtest", label: "Backtest" }]} />
      {tab === "buy" && <BuyTab company={c} />}
      {tab === "listing" && <ListingTab company={c} />}
      {tab === "scores" && <ScoresTab company={c} />}
      {tab === "financials" && <FinancialsTab id={c.id} />}
      {tab === "details" && <DetailsTab company={c} />}
      {tab === "backtest" && <BacktestTab id={c.id} />}
    </>
  )
}
