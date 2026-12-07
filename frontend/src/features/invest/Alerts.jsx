import { useState } from "react"
import { Link, useSearchParams } from "react-router-dom"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Bell, BellOff, Plus, RefreshCw, Trash2 } from "lucide-react"
import { api } from "../../lib/api"
import { dateTime, inr } from "../../lib/format"
import { Badge, Button, Card, CardHeader, EmptyState, ErrorState, Field, Input, LoadingBlock, Notice, PageHeader, Select, Table, Toggle } from "../../ui"
import SymbolSearch from "../../components/SymbolSearch"

const TYPES = [
  { value: "price_above", label: "Price rises above", unit: "₹" },
  { value: "price_below", label: "Price falls below", unit: "₹" },
  { value: "pct_move", label: "Day move beyond ±%", unit: "%" },
  { value: "pnl_percent", label: "Holding P&L reaches %", unit: "%" },
  { value: "time", label: "Reminder at a time (IST)" },
  { value: "opening_bell", label: "Opening bell (09:15 IST)" },
]
const TYPE_LABEL = {
  ...Object.fromEntries(TYPES.map((t) => [t.value, t.label])),
  plan_stop: "Paper plan: stop", plan_target: "Paper plan: target", plan_flat_by: "Paper plan: flat-by",
}
const needsSymbol = (t) => ["price_above", "price_below", "pct_move", "pnl_percent"].includes(t)

function describe(a) {
  if (a.type === "time" || a.type === "plan_flat_by") return `at ${a.display_value} IST`
  if (a.type === "opening_bell") return "09:15 IST"
  if (a.type === "pct_move") return `±${Math.abs(a.value)}%`
  if (a.type === "pnl_percent") return `${a.value > 0 ? "+" : ""}${a.value}%`
  return inr(a.value)
}

function CreateAlert() {
  const qc = useQueryClient()
  const [params] = useSearchParams()
  const [form, setForm] = useState({ symbol: params.get("symbol") || "", alert_type: "price_above", target_value: "", time: "09:20", rearm: false, note: "" })
  const create = useMutation({
    mutationFn: () => api.post("/user/alerts", {
      symbol: needsSymbol(form.alert_type) ? form.symbol : form.symbol || "",
      alert_type: form.alert_type,
      target_value: ["time", "opening_bell"].includes(form.alert_type) ? 0 : Number(form.target_value),
      time: form.alert_type === "time" ? form.time : null,
      rearm: form.rearm, note: form.note,
    }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["alerts"] })
      setForm((f) => ({ ...f, target_value: "", note: "" }))
    },
  })
  const type = TYPES.find((t) => t.value === form.alert_type)
  return (
    <Card className="mb-6">
      <CardHeader icon={Plus} title="New alert" subtitle="Alerts are checked on the server every 2 minutes during market hours and land in your inbox." />
      <form className="grid gap-3 md:grid-cols-6" onSubmit={(e) => { e.preventDefault(); create.mutate() }}>
        <Field label="Type" className="md:col-span-2">
          <Select value={form.alert_type} onChange={(e) => setForm({ ...form, alert_type: e.target.value })}
            options={TYPES.map((t) => ({ value: t.value, label: t.label }))} />
        </Field>
        <Field label={needsSymbol(form.alert_type) ? "Stock" : "Stock (optional)"} className="md:col-span-2">
          {form.symbol
            ? <div className="flex items-center justify-between rounded-lg border border-border bg-surface px-3 py-2 text-sm">
                <span className="font-mono font-semibold text-white">{form.symbol}</span>
                <button type="button" className="text-xs text-accent" onClick={() => setForm({ ...form, symbol: "" })}>Change</button>
              </div>
            : <SymbolSearch onSelect={(symbol) => setForm({ ...form, symbol })} />}
        </Field>
        {form.alert_type === "time" ? (
          <Field label="Time (IST)"><Input type="time" value={form.time} onChange={(e) => setForm({ ...form, time: e.target.value })} required /></Field>
        ) : form.alert_type !== "opening_bell" ? (
          <Field label={`Value${type?.unit ? ` (${type.unit})` : ""}`}
            hint={form.alert_type === "pnl_percent" ? "Negative = loss threshold" : undefined}>
            <Input type="number" step="any" value={form.target_value} onChange={(e) => setForm({ ...form, target_value: e.target.value })} required />
          </Field>
        ) : <div />}
        <div className="flex items-end">
          <Button type="submit" variant="primary" className="w-full" loading={create.isPending}
            disabled={needsSymbol(form.alert_type) && !form.symbol}>Create</Button>
        </div>
        <Field label="Note (optional)" className="md:col-span-4">
          <Input value={form.note} maxLength={200} onChange={(e) => setForm({ ...form, note: e.target.value })} />
        </Field>
        <div className="flex items-end md:col-span-2">
          <Toggle checked={form.rearm || ["time", "opening_bell"].includes(form.alert_type)}
            onChange={(v) => setForm({ ...form, rearm: v })} label="Repeat (re-arm after firing)" />
        </div>
        {create.isError && <Notice tone="down" className="md:col-span-6">{create.error.message}</Notice>}
      </form>
    </Card>
  )
}

export default function Alerts() {
  const qc = useQueryClient()
  const alerts = useQuery({ queryKey: ["alerts"], queryFn: () => api.get("/user/alerts"), select: (d) => d.alerts, refetchInterval: 120_000 })
  const toggle = useMutation({
    mutationFn: ({ id, active }) => api.patch(`/user/alerts/${id}?active=${active}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["alerts"] }),
  })
  const remove = useMutation({
    mutationFn: (id) => api.del(`/user/alerts/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["alerts"] }),
  })
  const check = useMutation({
    mutationFn: () => api.post("/user/alerts/check"),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["alerts"] })
      qc.invalidateQueries({ queryKey: ["notifications"] })
    },
  })

  const rows = alerts.data || []
  const isPlan = (a) => (a.source || "").startsWith("plan")
  const manual = rows.filter((a) => !isPlan(a))
  const plan = rows.filter(isPlan)
  const columns = [
    { key: "type", label: "Alert", render: (a) => (
      <div>
        <span className="text-white">{TYPE_LABEL[a.type] || a.type}</span>
        {a.note && <span className="block text-xs text-muted">{a.note}</span>}
      </div>) },
    { key: "symbol", label: "Stock", render: (a) => a.symbol ? <Link to={`/stock/${a.symbol}`} className="font-mono hover:text-accent">{a.symbol}</Link> : "—" },
    { key: "value", label: "Condition", render: describe },
    { key: "last_price", label: "Last price", align: "right", render: (a) => inr(a.last_price) },
    { key: "status", label: "Status", render: (a) => a.triggered_at && !a.active
      ? <Badge tone="up">Fired {dateTime(a.triggered_at)}</Badge>
      : a.active ? <Badge tone="info">Active{a.rearm ? " · repeats" : ""}</Badge> : <Badge>Paused</Badge> },
    { key: "actions", label: "", render: (a) => (
      <div className="flex justify-end gap-1">
        <Button size="sm" variant="ghost" icon={a.active ? BellOff : Bell} aria-label={a.active ? "Pause" : "Activate"}
          onClick={() => toggle.mutate({ id: a.id, active: !a.active })} />
        <Button size="sm" variant="ghost" icon={Trash2} aria-label="Delete" onClick={() => remove.mutate(a.id)} />
      </div>) },
  ]

  return (
    <>
      <PageHeader eyebrow="Invest" title="Alerts" subtitle="Price, move, P&L and time alerts — evaluated on the server even when this tab is closed."
        actions={<Button icon={RefreshCw} loading={check.isPending} onClick={() => check.mutate()}>Check now</Button>} />
      {check.data && <Notice tone="info" className="mb-4">Checked {check.data.checked} alerts; {Array.isArray(check.data.triggered) ? check.data.triggered.length : check.data.triggered} fired.</Notice>}
      <CreateAlert />
      {alerts.isLoading && <LoadingBlock />}
      {alerts.isError && <ErrorState error={alerts.error} onRetry={() => alerts.refetch()} />}
      {alerts.data && (
        <>
          <Card padded={false} className="mb-6 p-2">
            <Table rows={manual} rowKey={(a) => a.id} columns={columns}
              empty={<EmptyState icon={Bell} title="No alerts yet" body="Create one above, or add one from your watchlist." />} />
          </Card>
          {plan.length > 0 && (
            <Card>
              <CardHeader title="Paper-trade plan alerts" subtitle="Created automatically when you approve a paper trade; removed when it closes." />
              <Table rows={plan} rowKey={(a) => a.id} columns={columns} dense />
            </Card>
          )}
        </>
      )}
    </>
  )
}
