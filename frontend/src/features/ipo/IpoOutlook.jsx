import { useState } from "react"
import { useNavigate } from "react-router-dom"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { PlayCircle, Scale } from "lucide-react"
import { api } from "../../lib/api"
import { date, num, pct } from "../../lib/format"
import { useAuth } from "../../lib/authContext"
import { Badge, Button, Card, CardHeader, EmptyState, Notice, Table } from "../../ui"

const VERDICT = {
  APPLY: ["up", "Apply"], APPLY_FOR_LISTING_GAIN: ["up", "Apply for listing gain"], NEUTRAL: ["info", "Neutral"],
  AVOID: ["down", "Avoid"], WAIT_FOR_DATA: ["neutral", "Wait for subscription data"],
  HOLD_ON_LISTING: ["up", "Listing today: hold part"], BOOK_ON_LISTING: ["warn", "Listing today: book at open"],
}

function OutlookCard({ o }) {
  const navigate = useNavigate()
  const [more, setMore] = useState(false)
  const [tone, label] = VERDICT[o.verdict] || ["neutral", o.verdict]
  const sub = o.details?.subscription || {}
  const comps = o.details?.comparable_odds || {}
  return (
    <div className="rounded-xl border border-border bg-surface p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <button className="text-left font-semibold text-white hover:underline" onClick={() => navigate(`/ipo/${o.company_id}`)}>{o.company}</button>
          <p className="text-xs text-muted">{o.details?.segment} · {o.stage === "LISTING" ? "lists today" : `bids ${date(o.details?.open_date)} – ${date(o.details?.close_date)}`}
            {o.details?.price_band?.[1] ? ` · ₹${o.details.price_band[1]}` : ""}</p>
        </div>
        <div className="flex items-center gap-2">
          <Badge tone={tone}>{label}</Badge>
          {o.confidence ? <span className="font-mono text-sm text-white">{o.confidence}%</span> : null}
        </div>
      </div>
      <div className="mt-3 grid grid-cols-2 gap-2 text-sm sm:grid-cols-4">
        <div><p className="text-[10px] uppercase text-muted">Subscribed</p><p className="font-mono text-white">{sub.total ? `${num(sub.total)}x` : "—"}</p>
          <p className="text-[10px] text-muted">QIB {sub.qib ? `${num(sub.qib)}x` : "—"} · Retail {sub.retail ? `${num(sub.retail)}x` : "—"}</p></div>
        <div><p className="text-[10px] uppercase text-muted">Similar IPOs listed higher</p><p className="font-mono text-white">{o.prob_listing_gain !== null && o.prob_listing_gain !== undefined ? `${num(o.prob_listing_gain, 0)}%` : "—"}</p>
          <p className="text-[10px] text-muted">{o.comparables_n} comparable IPOs</p></div>
        <div><p className="text-[10px] uppercase text-muted">Median listing gain</p><p className="font-mono text-white">{pct(o.median_gain_pct)}</p>
          <p className="text-[10px] text-muted">middle half {pct(o.p25_gain_pct)} to {pct(o.p75_gain_pct)}</p></div>
        <div><p className="text-[10px] uppercase text-muted">Gained 10%+</p><p className="font-mono text-white">{o.prob_gain_10 !== null && o.prob_gain_10 !== undefined ? `${num(o.prob_gain_10, 0)}%` : "—"}</p>
          <p className="text-[10px] text-muted">day-5 median {pct(comps.median_day5_pct)}</p></div>
      </div>
      <p className="mt-3 text-sm font-medium text-white">{o.headline}</p>
      <p className="mt-1 text-sm text-gray-300">{o.summary}</p>
      <Button size="sm" variant="ghost" className="mt-2" onClick={() => setMore(!more)}>{more ? "Less" : "Plan, risks and comparable IPOs"}</Button>
      {more && (
        <div className="mt-2 space-y-2 text-sm">
          {o.plan && <p><span className="font-semibold text-white">Plan: </span><span className="text-gray-300">{o.plan}</span></p>}
          {o.risks && <p><span className="font-semibold text-white">Risks: </span><span className="text-gray-300">{o.risks}</span></p>}
          {(comps.examples || []).length > 0 && (
            <Table dense rowKey={(r) => r.company + r.listing_date} rows={comps.examples} columns={[
              { key: "company", label: "Comparable IPO" }, { key: "listing_date", label: "Listed", render: (r) => date(r.listing_date) },
              { key: "sub_total", label: "Subscribed", align: "right", render: (r) => `${num(r.sub_total)}x` },
              { key: "listing_gain_pct", label: "Listing", align: "right", render: (r) => pct(r.listing_gain_pct) },
              { key: "day5_close_pct", label: "Day 5", align: "right", render: (r) => pct(r.day5_close_pct) }]} />
          )}
          <p className="text-xs text-muted">Source: {o.source === "claude" ? "AI written from the statistics" : "rule-based"} · updated {date(o.updated_at)}</p>
        </div>
      )}
    </div>
  )
}

export default function IpoOutlook() {
  const { user } = useAuth()
  const qc = useQueryClient()
  const q = useQuery({ queryKey: ["ipo", "outlook"], queryFn: () => api.get("/api/ipo/outlook"), staleTime: 5 * 60_000 })
  const run = useMutation({ mutationFn: () => api.post("/api/ipo/outlook/run"), onSuccess: () => qc.invalidateQueries({ queryKey: ["ipo", "outlook"] }) })
  const d = q.data
  const cal = d?.calibration
  return (
    <Card className="mb-6">
      <CardHeader icon={Scale} title="IPO outlook: should you apply?"
        subtitle={d?.as_of_date ? `As of ${date(d.as_of_date)} · updated 08:45, 13:45 and 18:45 IST` : "Updated 08:45, 13:45 and 18:45 IST"}
        actions={user?.is_admin && <Button size="sm" icon={PlayCircle} loading={run.isPending} onClick={() => run.mutate()}>Refresh now</Button>} />
      {run.isError && <Notice tone="down" className="mb-3">{run.error.message}</Notice>}
      {q.isLoading ? <p className="text-sm text-muted">Loading…</p> : !d?.outlooks?.length ? (
        <EmptyState title="No outlook yet" body="It appears when there are open, upcoming or listing IPOs." />
      ) : (
        <div className="grid gap-3 xl:grid-cols-2">{d.outlooks.map((o) => <OutlookCard key={o.id} o={o} />)}</div>
      )}
      {d?.history?.with_outcome > 0 && (
        <p className="mt-4 text-xs text-muted">
          Odds come from {d.history.with_outcome} NSE IPOs listed {date(d.history.first_listing)} – {date(d.history.last_listing)} ({d.history.share_listed_higher}% listed above the issue price overall).
          {cal?.n > 0 && ` Checked on past IPOs: when the comparable odds said 50%+, the IPO listed higher ${cal.accuracy_at_50}% of the time (${cal.n} IPOs tested).`}
          {" "}Applying gives a chance of allotment, not a guaranteed one.
        </p>
      )}
    </Card>
  )
}
