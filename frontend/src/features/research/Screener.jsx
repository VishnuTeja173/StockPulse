import { useState } from "react"
import { useNavigate } from "react-router-dom"
import { useQuery } from "@tanstack/react-query"
import { Activity, RefreshCw } from "lucide-react"
import { api } from "../../lib/api"
import { inr, num } from "../../lib/format"
import { Badge, Button, Card, CardHeader, EmptyState, ErrorState, Field, Input, LoadingBlock, PageHeader, Table } from "../../ui"
import { cx } from "../../lib/cx"

const MA_CHOICES = [5, 10, 20, 50, 100, 200]

export default function Screener() {
  const navigate = useNavigate()
  const indexes = useQuery({ queryKey: ["indexes"], queryFn: () => api.get("/indexes"), staleTime: 3600_000 })
  const [form, setForm] = useState({ mas: [20, 50, 200], tolerance: 5, priceTolerance: "", minPrice: 0, indexes: ["ALL"] })
  const [params, setParams] = useState(null)
  const [force, setForce] = useState(false)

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
      {!params && <EmptyState icon={Activity} title="Choose filters and run" body="The first run downloads daily history for the universe, so it can take a minute; results are cached for 15 minutes." />}
      {params && results.isLoading && <LoadingBlock rows={5} />}
      {results.isError && <ErrorState error={results.error} onRetry={() => results.refetch()} />}
      {results.data && (
        <Card padded={false} className="p-2">
          <div className="px-3 py-2 text-sm text-muted">{results.data.count} matches</div>
          <Table rowKey={(r) => r.symbol} rows={results.data.screener_results} onRowClick={(r) => navigate(`/stock/${r.symbol}`)}
            empty={<EmptyState title="No matches" body="Loosen the spread or price distance and try again." />}
            columns={[
              { key: "symbol", label: "Stock", render: (r) => (<div><span className="font-mono font-semibold text-white">{r.symbol}</span><span className="block max-w-[220px] truncate text-xs text-muted">{r.company_name}</span></div>) },
              { key: "current_price", label: "Price", align: "right", render: (r) => inr(r.current_price) },
              ...params.mas.map((m) => ({ key: `ma${m}`, label: `MA${m}`, align: "right", render: (r) => num(r.mas?.[`ma${m}`]) })),
              { key: "diff_pct", label: "MA spread", align: "right", render: (r) => <Badge tone={r.diff_pct < 2 ? "up" : "info"}>{num(r.diff_pct)}%</Badge> },
              { key: "price_diff_pct", label: "Price vs MAs", align: "right", render: (r) => `${num(r.price_diff_pct)}%` },
            ]} />
        </Card>
      )}
    </>
  )
}
