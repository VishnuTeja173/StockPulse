import { useMemo, useState } from "react"
import { Link } from "react-router-dom"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Briefcase, Pencil, Plus, Trash2 } from "lucide-react"
import { api } from "../../lib/api"
import { useHoldings, useQuotes } from "../../lib/hooks"
import { inr, pct, signed, tone } from "../../lib/format"
import { Button, Card, Change, EmptyState, ErrorState, Field, Input, LoadingBlock, Modal, Notice, PageHeader, Stat, Table } from "../../ui"
import { cx } from "../../lib/cx"
import SymbolSearch from "../../components/SymbolSearch"

function HoldingForm({ initial, onClose }) {
  const qc = useQueryClient()
  const [form, setForm] = useState(initial || { symbol: "", company_name: "", buy_price: "", quantity: "" })
  const save = useMutation({
    mutationFn: (body) => api.put(`/user/portfolio/${encodeURIComponent(initial?.symbol || body.symbol)}`, body),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["portfolio"] }); qc.invalidateQueries({ queryKey: ["digest"] }); onClose() },
  })
  const submit = (e) => {
    e.preventDefault()
    save.mutate({ symbol: form.symbol, company_name: form.company_name || "", buy_price: Number(form.buy_price),
      quantity: Number(form.quantity), exchange: "NSE" })
  }
  return (
    <Modal open onClose={onClose} title={initial ? `Edit ${initial.symbol}` : "Add holding"}>
      <form onSubmit={submit} className="space-y-4">
        {save.isError && <Notice tone="down">{save.error.message}</Notice>}
        <Field label="Stock">
          {form.symbol
            ? <div className="flex items-center justify-between rounded-lg border border-border bg-surface px-3 py-2 text-sm">
                <span><span className="font-mono font-semibold text-white">{form.symbol}</span> <span className="text-muted">{form.company_name}</span></span>
                {!initial && <button type="button" className="text-xs text-accent" onClick={() => setForm({ ...form, symbol: "", company_name: "" })}>Change</button>}
              </div>
            : <SymbolSearch autoFocus onSelect={(symbol, item) => setForm({ ...form, symbol, company_name: item?.name || "" })} />}
        </Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label="Average buy price (₹)"><Input type="number" step="0.05" min="0.05" required value={form.buy_price} onChange={(e) => setForm({ ...form, buy_price: e.target.value })} /></Field>
          <Field label="Quantity"><Input type="number" min="1" step="1" required value={form.quantity} onChange={(e) => setForm({ ...form, quantity: e.target.value })} /></Field>
        </div>
        <div className="flex justify-end gap-2">
          <Button type="button" variant="ghost" onClick={onClose}>Cancel</Button>
          <Button type="submit" variant="primary" loading={save.isPending} disabled={!form.symbol}>Save</Button>
        </div>
      </form>
    </Modal>
  )
}

export default function Portfolio() {
  const qc = useQueryClient()
  const holdings = useHoldings()
  const quotes = useQuotes(holdings.data?.map((h) => h.symbol))
  const [editing, setEditing] = useState(null)
  const remove = useMutation({
    mutationFn: (symbol) => api.del(`/user/portfolio/${encodeURIComponent(symbol)}`),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["portfolio"] }); qc.invalidateQueries({ queryKey: ["digest"] }) },
  })

  const rows = useMemo(() => (holdings.data || []).map((h) => {
    const q = quotes.data?.[h.symbol]
    const price = q?.current_price || null
    const value = price ? price * h.quantity : null
    const cost = h.buy_price * h.quantity
    return { ...h, price, day: q?.change_percent, value, cost, pnl: value != null ? value - cost : null,
      pnlPct: value != null ? ((value - cost) / cost) * 100 : null }
  }), [holdings.data, quotes.data])

  const totals = rows.reduce((t, r) => ({ cost: t.cost + r.cost, value: t.value + (r.value ?? r.cost) }), { cost: 0, value: 0 })
  const pnl = totals.value - totals.cost

  return (
    <>
      <PageHeader eyebrow="Invest" title="Portfolio" subtitle="Your holdings, valued at the latest NSE prices."
        actions={<Button variant="primary" icon={Plus} onClick={() => setEditing({})}>Add holding</Button>} />
      {holdings.isLoading && <LoadingBlock />}
      {holdings.isError && <ErrorState error={holdings.error} onRetry={() => holdings.refetch()} />}
      {holdings.data && !rows.length && (
        <EmptyState icon={Briefcase} title="No holdings yet" body="Add what you own to get a daily AI digest, P&L alerts and allocation."
          action={<Button variant="primary" icon={Plus} onClick={() => setEditing({})}>Add your first holding</Button>} />
      )}
      {rows.length > 0 && (
        <>
          <div className="mb-6 grid grid-cols-2 gap-3 md:grid-cols-4">
            <Stat label="Current value" value={inr(totals.value, { whole: true })} />
            <Stat label="Invested" value={inr(totals.cost, { whole: true })} />
            <Stat label="Unrealised P&L" value={signed(pnl)} tone={tone(pnl)} />
            <Stat label="Return" value={pct((pnl / totals.cost) * 100)} tone={tone(pnl)} />
          </div>
          {quotes.isError && <Notice tone="warn" className="mb-4">Live prices are unavailable right now; values use your buy prices.</Notice>}
          <Card padded={false} className="p-2">
            <Table rowKey={(r) => r.symbol} rows={rows} columns={[
              { key: "symbol", label: "Stock", render: (r) => (
                <Link to={`/stock/${r.symbol}`} className="hover:text-accent">
                  <span className="font-mono font-semibold text-white">{r.symbol}</span>
                  <span className="block max-w-[200px] truncate text-xs text-muted">{r.company_name}</span>
                </Link>) },
              { key: "quantity", label: "Qty", align: "right" },
              { key: "buy_price", label: "Avg price", align: "right", render: (r) => inr(r.buy_price) },
              { key: "price", label: "LTP", align: "right", render: (r) => inr(r.price) },
              { key: "day", label: "Day", align: "right", render: (r) => <Change value={r.day} /> },
              { key: "value", label: "Value", align: "right", render: (r) => inr(r.value, { whole: true }) },
              { key: "pnl", label: "P&L", align: "right", render: (r) => (
                <span className={cx(r.pnl > 0 ? "text-up" : r.pnl < 0 ? "text-down" : "")}>{signed(r.pnl)}<span className="block text-xs">{pct(r.pnlPct)}</span></span>) },
              { key: "weight", label: "Weight", align: "right", render: (r) => pct(((r.value ?? r.cost) / totals.value) * 100, { sign: false, digits: 1 }) },
              { key: "actions", label: "", render: (r) => (
                <div className="flex justify-end gap-1">
                  <Button size="sm" variant="ghost" icon={Pencil} aria-label="Edit" onClick={() => setEditing(r)} />
                  <Button size="sm" variant="ghost" icon={Trash2} aria-label="Delete"
                    onClick={() => window.confirm(`Remove ${r.symbol} from your portfolio?`) && remove.mutate(r.symbol)} />
                </div>) },
            ]} />
          </Card>
        </>
      )}
      {editing && <HoldingForm initial={editing.symbol ? editing : null} onClose={() => setEditing(null)} />}
    </>
  )
}
