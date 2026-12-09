import { createElement, useState } from "react"
import { useNavigate } from "react-router-dom"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Bot, CandlestickChart, Clock, Newspaper, PlayCircle, ShieldAlert, Sparkles, Target } from "lucide-react"
import { api } from "../../lib/api"
import { dateTime, inr, num, pct } from "../../lib/format"
import { useAuth } from "../../lib/authContext"
import { Badge, Button, Card, CardHeader, EmptyState, ErrorState, LoadingBlock, Notice, PageHeader, Stat, Table, Tabs, Toggle } from "../../ui"
import { cx } from "../../lib/cx"

const STATUS = {
  WATCHING: ["info", "Waiting for entry"], ACTIVE: ["up", "In trade"], TARGET1: ["up", "Target 1 hit"],
  TARGET2: ["up", "Target 2 hit"], BREAKEVEN: ["neutral", "Closed at entry"], STOPPED: ["down", "Stopped out"],
  EXPIRED: ["neutral", "Expired"], INVALIDATED: ["neutral", "Cancelled"], CLOSED_EOD: ["neutral", "Closed 15:15"],
}
const ENTRY = { BREAKOUT: "Buy above", PULLBACK: "Buy on dip to", NOW: "Bought at" }

function Confidence({ value }) {
  const tone = value >= 65 ? "bg-up" : value >= 50 ? "bg-info" : "bg-warn"
  return (
    <div className="min-w-[120px]">
      <div className="flex justify-between text-[11px] text-muted"><span>Confidence</span><span className="font-mono text-white">{value}%</span></div>
      <div className="mt-1 h-1.5 rounded-full bg-surface"><div className={cx("h-1.5 rounded-full", tone)} style={{ width: `${value}%` }} /></div>
    </div>
  )
}

function Level({ label, value, tone, sub }) {
  return (
    <div className="rounded-lg border border-border bg-surface px-3 py-2">
      <p className="text-[10px] uppercase tracking-wider text-muted">{label}</p>
      <p className={cx("font-mono text-sm font-semibold", tone === "up" ? "text-up" : tone === "down" ? "text-down" : "text-white")}>{value}</p>
      {sub && <p className="text-[10px] text-muted">{sub}</p>}
    </div>
  )
}

function Section({ icon, title, children }) {
  if (!children) return null
  return (
    <div>
      <p className="mb-1 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-muted">{createElement(icon, { size: 13 })}{title}</p>
      <p className="whitespace-pre-line text-sm leading-relaxed text-gray-200">{children}</p>
    </div>
  )
}

function IdeaCard({ idea }) {
  const navigate = useNavigate()
  const qc = useQueryClient()
  const [open, setOpen] = useState(idea.open)
  const paper = useMutation({
    mutationFn: () => api.post(`/api/agent/ideas/${idea.id}/paper`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["paper-trades"] }),
  })
  const [tone, label] = STATUS[idea.status] || ["neutral", idea.status]
  const tm = idea.evidence?.time_machine
  const risk = idea.entry - idea.stop
  return (
    <Card className={cx(idea.open && "border-accent/30")}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-mono text-lg font-semibold text-white">{idea.symbol}</span>
            <Badge tone={tone}>{label}</Badge>
            <Badge tone={idea.source === "claude" ? "info" : "neutral"}>{idea.source === "claude" ? "AI reviewed" : "Rule-based"}</Badge>
            {idea.result_r !== null && idea.result_r !== undefined &&
              <Badge tone={idea.result_r > 0 ? "up" : idea.result_r < 0 ? "down" : "neutral"}>{idea.result_r > 0 ? "+" : ""}{num(idea.result_r)}R</Badge>}
          </div>
          <p className="text-xs text-muted">{idea.name} · {idea.setup} · {dateTime(idea.created_at)}</p>
        </div>
        <Confidence value={idea.confidence} />
      </div>
      <p className="mt-3 font-medium text-white">{idea.headline}</p>
      <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6">
        <Level label={ENTRY[idea.entry_type] || "Entry"} value={inr(idea.entry)} sub={`valid till ${idea.valid_until}`} />
        <Level label="Stop loss" value={inr(idea.stop)} tone="down" sub={`risk ${pct(idea.risk_pct, { sign: false })}`} />
        <Level label="Target 1 (book half)" value={inr(idea.target1)} tone="up" sub={`${num(idea.reward_risk)}R`} />
        <Level label="Target 2 (rest)" value={idea.target2 ? inr(idea.target2) : "—"} tone="up"
          sub={idea.target2 && risk > 0 ? `${num((idea.target2 - idea.entry) / risk)}R` : "exit by 15:15"} />
        <Level label="Last price" value={inr(idea.last_price)} />
        <Level label="Past replays" value={tm?.p_target !== undefined && tm?.p_target !== null ? `${num(tm.p_target, 0)}% target` : "—"}
          sub={tm?.p_stop !== undefined && tm?.p_stop !== null ? `${num(tm.p_stop, 0)}% stop first` : "time machine"} />
      </div>
      <div className="mt-3 flex flex-wrap gap-2">
        <Button size="sm" icon={CandlestickChart} onClick={() => navigate(`/trade/planner?symbol=${idea.symbol}`)}>Chart</Button>
        {idea.open && <Button size="sm" variant="primary" loading={paper.isPending} onClick={() => paper.mutate()}>Paper trade this</Button>}
        <Button size="sm" variant="ghost" onClick={() => setOpen(!open)}>{open ? "Hide analysis" : "Show analysis"}</Button>
      </div>
      {paper.isSuccess && <Notice tone="up" className="mt-3">{paper.data.message} ({paper.data.trade.quantity} shares)</Notice>}
      {paper.isError && <Notice tone="down" className="mt-3">{paper.error.message}</Notice>}
      {open && (
        <div className="mt-4 grid gap-4 lg:grid-cols-2">
          <div className="space-y-3">
            <Section icon={Sparkles} title="Why">{idea.rationale}</Section>
            <Section icon={Target} title="How to trade it">{idea.how_to_trade}</Section>
          </div>
          <div className="space-y-3">
            <Section icon={ShieldAlert} title="Cancel the idea if">{idea.invalidation}</Section>
            <Section icon={ShieldAlert} title="Risks">{idea.risks}</Section>
            <Section icon={Newspaper} title="News">{idea.news_view}</Section>
            {idea.updates?.length > 0 && (
              <div>
                <p className="mb-1 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-muted"><Clock size={13} />Timeline</p>
                <ul className="space-y-1 text-sm">
                  {idea.updates.map((u, i) => <li key={i} className="flex gap-2"><span className="font-mono text-xs text-muted">{u.at}</span><span className="text-gray-200">{u.text}</span></li>)}
                </ul>
              </div>
            )}
          </div>
        </div>
      )}
    </Card>
  )
}

function Brief({ run }) {
  if (!run) return null
  const b = run.payload || {}
  return (
    <Card className="mb-6">
      <CardHeader icon={Bot} title={`Morning brief · ${b.headline || run.summary}`} subtitle={`${dateTime(run.finished_at)} · ${run.source === "claude" ? "AI written" : "rule-based"}`} />
      <div className="grid gap-4 lg:grid-cols-3">
        <Section icon={Sparkles} title="Mood">{b.market_mood}</Section>
        <Section icon={Clock} title="What to expect">{b.what_to_expect}</Section>
        <div>
          {b.plan_for_today?.length > 0 && <>
            <p className="mb-1 text-xs font-semibold uppercase tracking-wider text-muted">Plan for today</p>
            <ul className="list-disc space-y-1 pl-4 text-sm text-gray-200">{b.plan_for_today.map((x, i) => <li key={i}>{x}</li>)}</ul>
          </>}
          {b.stocks_in_focus?.length > 0 && <p className="mt-2 text-sm text-muted">In focus: <span className="font-mono text-white">{b.stocks_in_focus.join(", ")}</span></p>}
        </div>
      </div>
    </Card>
  )
}

function Activity({ runs }) {
  if (!runs.length) return <EmptyState title="No reviews yet today" body="The agent reviews new candidates every few minutes between 09:30 and 14:45." />
  return (
    <div className="space-y-3">
      {runs.map((r) => (
        <Card key={r.id}>
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <span className="font-mono text-xs text-muted">{dateTime(r.started_at)}</span>
            <Badge tone="neutral">{r.kind}</Badge>
            <Badge tone={r.status === "OK" ? "up" : r.status === "ERROR" ? "down" : "neutral"}>{r.status}</Badge>
            <Badge tone={r.source === "claude" ? "info" : "neutral"}>{r.source}</Badge>
            <span className="text-muted">{r.candidates} candidates · {r.ideas_created} ideas{r.cost_usd ? ` · $${num(r.cost_usd, 3)}` : ""}</span>
          </div>
          {r.summary && <p className="mt-2 text-sm text-gray-200">{r.summary}</p>}
          {(r.payload?.decisions || []).length > 0 && (
            <ul className="mt-2 space-y-1 text-sm">
              {r.payload.decisions.map((d) => (
                <li key={d.symbol} className="flex gap-2">
                  <Badge tone={d.decision === "TAKE" ? "up" : d.decision === "WATCH" ? "info" : "neutral"}>{d.decision}</Badge>
                  <span className="font-mono text-white">{d.symbol}</span><span className="text-muted">{d.headline}</span>
                </li>
              ))}
            </ul>
          )}
          {(r.payload?.rejected || []).map((x) => <p key={x.symbol} className="mt-1 text-xs text-warn">Rejected {x.symbol}: {x.reason}</p>)}
        </Card>
      ))}
    </div>
  )
}

function TrackRecord() {
  const q = useQuery({ queryKey: ["agent", "track-record"], queryFn: () => api.get("/api/agent/track-record", { days: 90 }) })
  if (q.isLoading) return <LoadingBlock rows={3} />
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />
  const d = q.data
  const o = d.overall
  return (
    <>
      <div className="mb-4 grid grid-cols-2 gap-3 lg:grid-cols-5">
        <Stat label="Ideas (90 days)" value={d.ideas} sub={`${d.never_triggered} never triggered`} />
        <Stat label="Trades" value={o.trades} />
        <Stat label="Win rate" value={o.trades ? `${num(o.win_rate, 1)}%` : "—"} />
        <Stat label="Average result" value={o.trades ? `${num(o.avg_r)}R` : "—"} tone={o.avg_r > 0 ? "up" : o.avg_r < 0 ? "down" : undefined} />
        <Stat label="AI cost" value={`$${num(d.ai_cost_usd)}`} />
      </div>
      <Card padded={false} className="mb-4 p-2">
        <p className="px-3 py-2 text-sm text-muted">Does the stated confidence mean anything? Each row should win more often than the one above it.</p>
        <Table dense rowKey={(r) => r.confidence} rows={d.by_confidence}
          columns={[{ key: "confidence", label: "Stated confidence" }, { key: "trades", label: "Trades", align: "right" },
            { key: "win_rate", label: "Win rate", align: "right", render: (r) => r.trades ? `${num(r.win_rate, 1)}%` : "—" },
            { key: "avg_r", label: "Avg R", align: "right", render: (r) => r.trades ? num(r.avg_r) : "—" }]} />
      </Card>
      <p className="text-xs text-muted">{d.note}</p>
    </>
  )
}

export default function Agent() {
  const { user } = useAuth()
  const qc = useQueryClient()
  const [tab, setTab] = useState("live")
  const q = useQuery({
    queryKey: ["agent", "today"], queryFn: () => api.get("/api/agent/today"),
    refetchInterval: (query) => (query.state.data?.market?.state === "OPEN" ? 60_000 : false),
  })
  const alerts = useQuery({ queryKey: ["agent", "alerts"], queryFn: () => api.get("/api/agent/alerts") })
  const setAlerts = useMutation({ mutationFn: (enabled) => api.put("/api/agent/alerts", { enabled }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["agent", "alerts"] }) })
  const run = useMutation({ mutationFn: (kind) => api.post(`/api/agent/run?kind=${kind}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["agent"] }) })
  const d = q.data
  const live = (d?.ideas || []).filter((i) => i.open)
  const closed = (d?.ideas || []).filter((i) => !i.open)
  return (
    <>
      <PageHeader eyebrow="Trade" title="AI trading agent"
        subtitle="Watches the market all day, reads the charts and the news, and posts long intraday ideas with entry, stop and targets. It keeps tracking each idea and tells you when to act."
        actions={<Toggle checked={alerts.data?.enabled ?? true} onChange={(v) => setAlerts.mutate(v)} label="Notify me" />} />
      {q.isLoading && <LoadingBlock rows={4} />}
      {q.isError && <ErrorState error={q.error} onRetry={() => q.refetch()} />}
      {d && (
        <>
          <div className="mb-4 flex flex-wrap items-center gap-2 text-xs text-muted">
            <Badge tone={d.market?.state === "OPEN" ? "up" : "neutral"}>Market {String(d.market?.state || "").replace(/_/g, " ").toLowerCase()}</Badge>
            <Badge tone={d.ai.configured ? "info" : "warn"}>{d.ai.configured ? `AI: ${d.ai.model}` : "AI off: rule-based ideas only"}</Badge>
            <span>{d.ai.calls_today}/{d.ai.daily_cap} AI reviews today · every {d.ai.review_minutes} min</span>
            {!d.is_today && <Badge tone="warn">Showing {d.session_date}</Badge>}
            {user?.is_admin && <span className="ml-auto flex gap-2">
              <Button size="sm" icon={PlayCircle} loading={run.isPending && run.variables === "brief"} onClick={() => run.mutate("brief")}>Write brief</Button>
              <Button size="sm" icon={PlayCircle} loading={run.isPending && run.variables === "review"} onClick={() => run.mutate("review")}>Review now</Button>
            </span>}
          </div>
          {run.isError && <Notice tone="down" className="mb-4">{run.error.message}</Notice>}
          <Notice tone="warn" className="mb-6">Decision support for paper trading, not investment advice. Every idea has a stop: if you trade it for real, place the stop with your broker and size the position so a stop-out is a loss you accept.</Notice>
          <Brief run={d.brief} />
          <Tabs className="mb-4" value={tab} onChange={setTab} tabs={[
            { value: "live", label: "Live ideas", count: live.length }, { value: "closed", label: "Closed today", count: closed.length },
            { value: "activity", label: "Agent activity", count: d.runs.length }, { value: "record", label: "Track record" }]} />
          {tab === "live" && (live.length ? <div className="space-y-4">{live.map((i) => <IdeaCard key={i.id} idea={i} />)}</div>
            : <EmptyState icon={Bot} title="No live ideas right now" body={d.market?.state === "OPEN"
              ? "The agent only posts a trade when the chart, volume and news line up. Most of the time the right answer is to wait."
              : "Ideas appear during market hours (09:30-14:45 IST). You will get a notification for each one."} />)}
          {tab === "closed" && (closed.length ? <div className="space-y-4">{closed.map((i) => <IdeaCard key={i.id} idea={i} />)}</div>
            : <EmptyState title="Nothing closed yet" />)}
          {tab === "activity" && <Activity runs={d.runs} />}
          {tab === "record" && <TrackRecord />}
        </>
      )}
    </>
  )
}
