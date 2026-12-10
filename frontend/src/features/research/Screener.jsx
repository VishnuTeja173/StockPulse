import { useState } from "react"
import { useNavigate } from "react-router-dom"
import { useQuery } from "@tanstack/react-query"
import { Activity, CheckCircle2, LifeBuoy, RefreshCw, XCircle } from "lucide-react"
import { api } from "../../lib/api"
import { inr, num, pct } from "../../lib/format"
import SymbolSearch from "../../components/SymbolSearch"
import { Badge, Button, Card, CardHeader, EmptyState, ErrorState, Field, Input, LoadingBlock, Modal, Notice, PageHeader, Table, Tabs } from "../../ui"
import { cx } from "../../lib/cx"

const MA_CHOICES = [5, 10, 20, 50, 100, 200]
const VERDICT = {
  CONSIDER: ["up", "Consider"], WATCH: ["info", "Watch"], AVOID: ["down", "Avoid"], WAIT: ["warn", "Wait"],
}
const ACTION = { HOLD: ["up", "Hold"], CAUTION: ["warn", "Caution"], EXIT: ["down", "Exit"] }

function Checklist({ items }) {
  return (
    <ul className="space-y-1 text-sm">
      {items.map((i) => (
        <li key={i.key} className="flex items-start gap-2">
          {i.ok ? <CheckCircle2 size={15} className="mt-0.5 shrink-0 text-up" /> : <XCircle size={15} className="mt-0.5 shrink-0 text-down" />}
          <span className="text-gray-200">{i.text}</span>
        </li>
      ))}
    </ul>
  )
}

function Odds({ a }) {
  const o = a.odds || {}
  return (
    <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
      {[["Higher after 3 months", `${num(o.p_up_3m, 1)}%`], ["+10% before -8%", `${num(o.p_10_before_8, 1)}%`],
        ["Median 3-month move", pct(o.median_3m)], ["Typical worst drop", pct(o.median_worst_drop)]].map(([k, v]) => (
        <div key={k} className="rounded-lg border border-border bg-surface px-3 py-2">
          <p className="text-[10px] uppercase tracking-wider text-muted">{k}</p>
          <p className="font-mono text-sm font-semibold text-white">{v}</p>
        </div>
      ))}
    </div>
  )
}

function Analysis({ a, symbol }) {
  if (!a) return <p className="text-sm text-muted">Not enough history for an analysis.</p>
  const [tone, label] = VERDICT[a.verdict] || ["neutral", a.verdict]
  const o = a.odds || {}
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-mono text-lg text-white">{symbol}</span><Badge tone={tone}>{label}</Badge>
        <span className="text-sm text-muted">Setup score {a.score} · confidence {num(a.confidence, 0)}%</span>
      </div>
      <p className="text-sm text-gray-200">{a.text}</p>
      <Checklist items={a.checklist} />
      <div>
        <p className="mb-2 text-xs text-muted">What happened after {o.n} past convergences with the same score ({o.window}, NSE stocks):</p>
        <Odds a={a} />
      </div>
      <Notice tone="info">
        <p className="font-medium">If you buy: exit on a daily close below {inr(a.plan.exit_below)} ({pct(a.plan.risk_to_exit_pct)} from here).</p>
        <p className="mt-1">{a.plan.exit_rule} Expect a dip on the way: {a.plan.note.toLowerCase().replace("half", `half (${pct(o.median_worst_drop)})`)}</p>
        <p className="mt-1 text-xs">In the study, this rule cut the worst 5% of outcomes from {pct(o.worst5_hold)} (holding 3 months) to {pct(o.worst5_ma50_exit)}.</p>
      </Notice>
    </div>
  )
}

function PositionCheck() {
  const [symbol, setSymbol] = useState("")
  const [price, setPrice] = useState("")
  const [bought, setBought] = useState("")
  const [query, setQuery] = useState(null)
  const q = useQuery({
    queryKey: ["position-check", query], enabled: Boolean(query),
    queryFn: () => api.get("/screener/position-check", { symbol: query.symbol, buy_price: query.price, buy_date: query.bought || undefined }),
  })
  const d = q.data
  const [tone, label] = d ? ACTION[d.action] || ["neutral", d.action] : []
  return (
    <Card className="mb-6">
      <CardHeader icon={LifeBuoy} title="Already own one? Check when to exit" subtitle="Uses the same exit rule: sell on a daily close more than 1% below the 50-day average" />
      <div className="grid gap-3 sm:grid-cols-[1fr_160px_170px_auto] sm:items-end">
        <Field label="Stock">
          {symbol ? <div className="flex items-center gap-2"><span className="font-mono text-white">{symbol}</span><Button size="sm" variant="ghost" onClick={() => setSymbol("")}>Change</Button></div>
            : <SymbolSearch onSelect={setSymbol} placeholder="e.g. DIXON" />}
        </Field>
        <Field label="Your buy price (₹)"><Input type="number" min="0" step="0.05" value={price} onChange={(e) => setPrice(e.target.value)} /></Field>
        <Field label="Bought on (optional)"><Input type="date" value={bought} onChange={(e) => setBought(e.target.value)} /></Field>
        <Button variant="primary" disabled={!symbol || !price} loading={q.isFetching} onClick={() => setQuery({ symbol, price: Number(price), bought })}>Check</Button>
      </div>
      {q.isError && <Notice tone="down" className="mt-3">{q.error.message}</Notice>}
      {d && (
        <div className="mt-4 space-y-3">
          <div className="flex flex-wrap items-center gap-3">
            <span className="font-mono text-lg text-white">{d.symbol}</span><Badge tone={tone}>{label}</Badge>
            <span className="text-sm text-muted">Last close {inr(d.price)} · your P&L <span className={d.pnl_pct >= 0 ? "text-up" : "text-down"}>{pct(d.pnl_pct)}</span>{d.buy_date ? ` · ${pct(d.off_peak_pct)} from the high since you bought (${inr(d.peak_since_buy)})` : ""}</span>
          </div>
          <p className="text-sm text-gray-200">{d.why}</p>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            {[["Exit if it closes below", inr(d.exit_below)], ["Your result at that level", pct(d.loss_at_exit_pct)],
              ["50-day average", inr(d.analysis.features.ma50)], ["Setup today", `${(VERDICT[d.analysis.verdict] || [null, d.analysis.verdict])[1]} · ${num(d.analysis.confidence, 0)}%`]].map(([k, v]) => (
              <div key={k} className="rounded-lg border border-border bg-surface px-3 py-2">
                <p className="text-[10px] uppercase tracking-wider text-muted">{k}</p><p className="font-mono text-sm font-semibold text-white">{v}</p>
              </div>
            ))}
          </div>
          <p className="text-xs text-muted">Check after the close (15:30), not during the day: the rule uses daily closes, so an intraday dip below the level is not a signal.</p>
        </div>
      )}
    </Card>
  )
}

export default function Screener() {
  const navigate = useNavigate()
  const indexes = useQuery({ queryKey: ["indexes"], queryFn: () => api.get("/indexes"), staleTime: 3600_000 })
  const [form, setForm] = useState({ mas: [20, 50, 200], tolerance: 5, priceTolerance: "", minPrice: 0, indexes: ["ALL"] })
  const [params, setParams] = useState(null)
  const [force, setForce] = useState(false)
  const [show, setShow] = useState("all")
  const [open, setOpen] = useState(null)

  const results = useQuery({
    queryKey: ["screener", params, force],
    queryFn: () => api.get("/screener/ma-convergence", {
      mas: params.mas, tolerance_pct: params.tolerance / 100, price_tolerance: params.priceTolerance ? params.priceTolerance / 100 : undefined,
      min_price: params.minPrice, indexes: params.indexes, force: force || undefined,
    }),
    enabled: Boolean(params),
    staleTime: 15 * 60_000,
  })

  const toggle = (key, value) => setForm((f) => ({
    ...f, [key]: f[key].includes(value) ? f[key].filter((v) => v !== value) : [...f[key], value],
  }))
  const run = (fresh = false) => { setForce(fresh); setParams({ ...form, mas: [...form.mas].sort((a, b) => a - b) }) }

  return (
    <>
      <PageHeader eyebrow="Research" title="MA convergence screener"
        subtitle="Stocks whose moving averages have bunched together (spread = highest MA vs lowest MA). Bunched averages often come before a trend move." />
      <Card className="mb-6">
        <CardHeader icon={Activity} title="Filters" />
        <div className="grid gap-4 lg:grid-cols-2">
          <Field label="Moving averages">
            <div className="flex flex-wrap gap-1.5">
              {MA_CHOICES.map((m) => (
                <button key={m} type="button" onClick={() => toggle("mas", m)}
                  className={cx("rounded-lg border px-3 py-1.5 font-mono text-xs",
                    form.mas.includes(m) ? "border-accent/50 bg-accent/10 text-accent" : "border-border text-muted")}>MA{m}</button>
              ))}
            </div>
          </Field>
          <Field label="Universe">
            <div className="flex flex-wrap gap-1.5">
              {["ALL", ...Object.keys(indexes.data?.indexes || {})].map((name) => (
                <button key={name} type="button" onClick={() => toggle("indexes", name)}
                  className={cx("rounded-lg border px-2.5 py-1.5 text-xs",
                    form.indexes.includes(name) ? "border-accent/50 bg-accent/10 text-accent" : "border-border text-muted")}>{name === "ALL" ? "All stocks" : name}</button>
              ))}
            </div>
          </Field>
          <div className="grid grid-cols-3 gap-3 lg:col-span-2">
            <Field label="Max MA spread (%)"><Input type="number" min="0.5" max="50" step="0.5" value={form.tolerance} onChange={(e) => setForm({ ...form, tolerance: Number(e.target.value) })} /></Field>
            <Field label="Max price distance (%), optional"><Input type="number" min="0.5" max="50" step="0.5" placeholder="Any" value={form.priceTolerance} onChange={(e) => setForm({ ...form, priceTolerance: e.target.value === "" ? "" : Number(e.target.value) })} /></Field>
            <Field label="Min price (₹)"><Input type="number" min="0" step="10" value={form.minPrice} onChange={(e) => setForm({ ...form, minPrice: Number(e.target.value) })} /></Field>
          </div>
        </div>
        <div className="mt-4 flex gap-2">
          <Button variant="primary" disabled={form.mas.length < 2 || !form.indexes.length} loading={results.isFetching} onClick={() => run(false)}>Run screener</Button>
          {params && <Button icon={RefreshCw} onClick={() => run(true)}>Refresh data</Button>}
        </div>
      </Card>
      <PositionCheck />
      {!params && <EmptyState icon={Activity} title="Choose filters and run" body="The first run downloads daily history for the universe, so it can take a minute; results are cached for 15 minutes." />}
      {params && results.isLoading && <LoadingBlock rows={5} />}
      {results.isError && <ErrorState error={results.error} onRetry={() => results.refetch()} />}
      {results.data && (() => {
        const all = results.data.screener_results
        const count = (v) => all.filter((r) => r.analysis?.verdict === v).length
        const order = { CONSIDER: 0, WATCH: 1, WAIT: 2, AVOID: 3 }
        const rows = all.filter((r) => show === "all" || r.analysis?.verdict === show)
          .sort((a, b) => (order[a.analysis?.verdict] ?? 9) - (order[b.analysis?.verdict] ?? 9) || (b.analysis?.confidence ?? 0) - (a.analysis?.confidence ?? 0))
        return (
        <Card padded={false} className="p-2">
          <div className="flex flex-wrap items-center justify-between gap-2 px-3 py-2">
            <span className="text-sm text-muted">{results.data.count} matches · ranked by how similar setups did</span>
            <Tabs value={show} onChange={setShow} tabs={[{ value: "all", label: "All", count: all.length },
              { value: "CONSIDER", label: "Consider", count: count("CONSIDER") }, { value: "WATCH", label: "Watch", count: count("WATCH") },
              { value: "WAIT", label: "Wait", count: count("WAIT") }, { value: "AVOID", label: "Avoid", count: count("AVOID") }]} />
          </div>
          <Notice tone="warn" className="mx-3 mb-2">A moving-average convergence alone is close to a coin flip: over 5 years about half of these stocks were higher 3 months later, and the typical one dipped about 8% on the way. Confidence is the share of past setups with the same checklist score that were higher after 3 months, over the last 2 years. Use the exit level.</Notice>
          <Table rowKey={(r) => r.symbol} rows={rows} onRowClick={(r) => setOpen(r)}
            empty={<EmptyState title="No matches" body="Loosen the spread or price distance and try again." />}
            columns={[
              { key: "symbol", label: "Stock", render: (r) => (<div><span className="font-mono font-semibold text-white">{r.symbol}</span><span className="block max-w-[220px] truncate text-xs text-muted">{r.company_name}</span></div>) },
              { key: "current_price", label: "Price", align: "right", render: (r) => inr(r.current_price) },
              ...params.mas.map((m) => ({ key: `ma${m}`, label: `MA${m}`, align: "right", render: (r) => num(r.mas?.[`ma${m}`]) })),
              { key: "diff_pct", label: "MA spread", align: "right", render: (r) => `${num(r.diff_pct)}%` },
              { key: "price_diff_pct", label: "Price vs MAs", align: "right", render: (r) => `${num(r.price_diff_pct)}%` },
              { key: "verdict", label: "Verdict", render: (r) => { const [t, l] = VERDICT[r.analysis?.verdict] || ["neutral", "—"]; return <Badge tone={t}>{l}</Badge> } },
              { key: "confidence", label: "Confidence", align: "right", render: (r) => r.analysis ? <span title="Share of past setups with this score that were higher after 3 months (last 2 years)" className={cx("font-mono", r.analysis.confidence >= 50 ? "text-up" : r.analysis.confidence < 45 ? "text-down" : "text-white")}>{num(r.analysis.confidence, 0)}%</span> : "—" },
              { key: "exit", label: "Exit below", align: "right", render: (r) => r.analysis ? inr(r.analysis.plan.exit_below) : "—" },
              { key: "why", label: "", align: "right", render: (r) => <Button size="sm" variant="ghost" onClick={(e) => { e.stopPropagation(); setOpen(r) }}>Why</Button> },
            ]} />
        </Card>
        )
      })()}
      <Modal open={Boolean(open)} onClose={() => setOpen(null)} title={open ? `${open.symbol} · ${open.company_name}` : ""} wide
        footer={open && <><Button variant="ghost" onClick={() => setOpen(null)}>Close</Button><Button variant="primary" onClick={() => navigate(`/stock/${open.symbol}`)}>Open chart</Button></>}>
        {open && <Analysis a={open.analysis} symbol={open.symbol} />}
      </Modal>
    </>
  )
}
