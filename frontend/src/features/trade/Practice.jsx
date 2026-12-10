import { useState } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Area, AreaChart, CartesianGrid, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts"
import { RotateCcw, Wallet, X } from "lucide-react"
import { api } from "../../lib/api"
import { date, dateTime, inr, num, pct, signed } from "../../lib/format"
import SymbolSearch from "../../components/SymbolSearch"
import { Badge, Button, Card, CardHeader, EmptyState, ErrorState, Field, Input, LoadingBlock, Modal, Notice, PageHeader, Select, Stat, Table, Tabs } from "../../ui"
import { cx } from "../../lib/cx"

const toneOf = (v) => (v > 0 ? "up" : v < 0 ? "down" : undefined)
const ORDER_TONE = { FILLED: "up", OPEN: "info", CANCELLED: "neutral", EXPIRED: "neutral", REJECTED: "down" }

function Ticket({ account, onDone, initial }) {
  const qc = useQueryClient()
  const [f, setF] = useState({ symbol: initial?.symbol || "", side: initial?.side || "BUY", product: initial?.product || "DELIVERY",
    order_type: "MARKET", quantity: initial?.quantity || 1, price: "", trigger_price: "", stop_loss: "", target: "" })
  const set = (k) => (e) => setF({ ...f, [k]: e?.target ? e.target.value : e })
  const qty = Number(f.quantity) || 0
  const preview = useQuery({
    queryKey: ["practice", "preview", f.symbol, f.side, f.product, qty, f.price],
    queryFn: () => api.post("/api/practice/orders/preview", { symbol: f.symbol, side: f.side, product: f.product, quantity: qty,
      price: f.order_type === "LIMIT" && f.price ? Number(f.price) : f.order_type === "SL" && f.trigger_price ? Number(f.trigger_price) : null }),
    enabled: Boolean(f.symbol) && qty > 0,
  })
  const place = useMutation({
    mutationFn: () => api.post("/api/practice/orders", {
      symbol: f.symbol, side: f.side, product: f.product, order_type: f.order_type, quantity: qty,
      price: f.order_type === "LIMIT" ? Number(f.price) : null, trigger_price: f.order_type === "SL" ? Number(f.trigger_price) : null,
      stop_loss: f.side === "BUY" && f.stop_loss ? Number(f.stop_loss) : null, target: f.side === "BUY" && f.target ? Number(f.target) : null }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["practice"] }); onDone?.() },
  })
  const p = preview.data
  const closed = account?.market?.state !== "OPEN"
  return (
    <Card>
      <CardHeader icon={Wallet} title="Place an order" subtitle={`Available cash ${inr(account?.available_cash)}`} />
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Stock" className="sm:col-span-2">
          {f.symbol
            ? <div className="flex items-center gap-2"><span className="font-mono text-lg text-white">{f.symbol}</span>
                <Button size="sm" variant="ghost" icon={X} onClick={() => setF({ ...f, symbol: "" })}>Change</Button></div>
            : <SymbolSearch onSelect={(s) => setF({ ...f, symbol: s })} placeholder="Search a stock to trade…" />}
        </Field>
        <div className="flex gap-2 sm:col-span-2">
          {["BUY", "SELL"].map((s) => (
            <button key={s} type="button" onClick={() => setF({ ...f, side: s })}
              className={cx("flex-1 rounded-lg border px-3 py-2 text-sm font-semibold", f.side === s
                ? (s === "BUY" ? "border-up bg-up/15 text-up" : "border-down bg-down/15 text-down") : "border-border text-muted")}>{s}</button>
          ))}
        </div>
        <Field label="Product" hint={f.product === "INTRADAY" ? "Squared off automatically at 15:20" : "Kept overnight (holdings)"}>
          <Select value={f.product} onChange={set("product")} options={[{ value: "DELIVERY", label: "Delivery (CNC)" }, { value: "INTRADAY", label: "Intraday (MIS)" }]} />
        </Field>
        <Field label="Order type">
          <Select value={f.order_type} onChange={set("order_type")} options={[{ value: "MARKET", label: "Market" }, { value: "LIMIT", label: "Limit" }, { value: "SL", label: "Stop-loss (trigger)" }]} />
        </Field>
        <Field label="Quantity"><Input type="number" min="1" value={f.quantity} onChange={set("quantity")} /></Field>
        {f.order_type === "LIMIT" && <Field label="Limit price"><Input type="number" step="0.05" value={f.price} onChange={set("price")} /></Field>}
        {f.order_type === "SL" && <Field label="Trigger price" hint={f.side === "BUY" ? "Buys when price rises to this" : "Sells when price falls to this"}>
          <Input type="number" step="0.05" value={f.trigger_price} onChange={set("trigger_price")} /></Field>}
        {f.side === "BUY" && <>
          <Field label="Stop-loss (optional)" hint="Placed automatically once bought"><Input type="number" step="0.05" value={f.stop_loss} onChange={set("stop_loss")} /></Field>
          <Field label="Target (optional)" hint="Whichever fills first cancels the other"><Input type="number" step="0.05" value={f.target} onChange={set("target")} /></Field>
        </>}
      </div>
      {p && (
        <div className="mt-3 rounded-lg border border-border bg-surface px-3 py-2 text-sm">
          <div className="flex flex-wrap justify-between gap-2"><span className="text-muted">Price {inr(p.price)} × {qty}</span><span className="font-mono text-white">{inr(p.value)}</span></div>
          <div className="flex flex-wrap justify-between gap-2"><span className="text-muted">Charges (brokerage, STT, exchange, GST, stamp{f.side === "SELL" && f.product === "DELIVERY" ? ", DP" : ""})</span><span className="font-mono">{inr(p.charges.total)}</span></div>
          <div className="flex flex-wrap justify-between gap-2 font-medium"><span>{f.side === "BUY" ? "You need" : "You receive"}</span><span className="font-mono text-white">{inr(p.required ?? p.proceeds)}</span></div>
        </div>
      )}
      {closed && <Notice tone="info" className="mt-3">Market is closed: this will be an after-market order (AMO) and fill at the next session's opening price.</Notice>}
      {place.isError && <Notice tone="down" className="mt-3">{place.error.message}</Notice>}
      {place.isSuccess && <Notice tone="up" className="mt-3">Order {place.data.order.status === "FILLED" ? `filled at ${inr(place.data.order.fill_price)}` : "placed"}.</Notice>}
      <Button className="mt-3 w-full" variant="primary" loading={place.isPending} disabled={!f.symbol || qty < 1} onClick={() => place.mutate()}>
        {f.side === "BUY" ? "Buy" : "Sell"} {qty || ""} {f.symbol}
      </Button>
    </Card>
  )
}

function Positions({ rows, onExit, exiting }) {
  const open = rows.filter((r) => r.open)
  if (!open.length) return <EmptyState icon={Wallet} title="No positions yet" body="Buy a stock with the order form. Your holdings, live price and profit or loss appear here." />
  return (
    <Table rowKey={(r) => `${r.symbol}-${r.product}`} rows={open} columns={[
      { key: "symbol", label: "Stock", render: (r) => <span><span className="font-mono text-white">{r.symbol}</span> <Badge tone="neutral">{r.product === "INTRADAY" ? "MIS" : "CNC"}</Badge></span> },
      { key: "quantity", label: "Qty", align: "right" },
      { key: "avg_price", label: "Avg price", align: "right", render: (r) => inr(r.avg_price) },
      { key: "ltp", label: "Last price", align: "right", render: (r) => inr(r.ltp) },
      { key: "value", label: "Value", align: "right", render: (r) => inr(r.value) },
      { key: "unrealized_pnl", label: "P&L", align: "right", render: (r) => <span className={cx("font-mono", r.unrealized_pnl > 0 ? "text-up" : r.unrealized_pnl < 0 ? "text-down" : "")}>{signed(r.unrealized_pnl)} <span className="text-xs">({pct(r.unrealized_pct)})</span></span> },
      { key: "exit", label: "", align: "right", render: (r) => <Button size="sm" variant="ghost" loading={exiting === `${r.symbol}-${r.product}`} onClick={() => onExit(r)}>Exit</Button> },
    ]} />
  )
}

function Orders({ rows, onCancel }) {
  if (!rows.length) return <EmptyState title="No orders yet" />
  return (
    <Table dense rowKey={(r) => r.id} rows={rows} columns={[
      { key: "created_at", label: "Placed", render: (r) => dateTime(r.created_at) },
      { key: "symbol", label: "Stock", render: (r) => <span className="font-mono text-white">{r.symbol}</span> },
      { key: "side", label: "Side", render: (r) => <Badge tone={r.side === "BUY" ? "up" : "down"}>{r.side}</Badge> },
      { key: "type", label: "Type", render: (r) => `${r.order_type}${r.price ? ` @ ${num(r.price)}` : ""}${r.trigger_price ? ` trg ${num(r.trigger_price)}` : ""}${r.is_amo ? " · AMO" : ""}${r.source === "bracket" ? " · exit leg" : r.source === "agent" ? " · AI idea" : r.source === "square_off" ? " · auto square-off" : ""}` },
      { key: "quantity", label: "Qty", align: "right" },
      { key: "status", label: "Status", render: (r) => <span title={r.reason || ""}><Badge tone={ORDER_TONE[r.status]}>{r.status}</Badge></span> },
      { key: "fill_price", label: "Filled at", align: "right", render: (r) => (r.fill_price ? inr(r.fill_price) : "—") },
      { key: "realized_pnl", label: "P&L", align: "right", render: (r) => (r.realized_pnl !== null && r.realized_pnl !== undefined ? <span className={r.realized_pnl >= 0 ? "text-up" : "text-down"}>{signed(r.realized_pnl)}</span> : "—") },
      { key: "charges", label: "Charges", align: "right", render: (r) => (r.charges ? inr(r.charges) : "—") },
      { key: "x", label: "", align: "right", render: (r) => r.status === "OPEN" ? <Button size="sm" variant="ghost" onClick={() => onCancel(r.id)}>Cancel</Button> : null },
    ]} />
  )
}

function History() {
  const q = useQuery({ queryKey: ["practice", "history"], queryFn: () => api.get("/api/practice/history") })
  if (q.isLoading) return <LoadingBlock rows={3} />
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />
  const d = q.data
  return (
    <div className="space-y-4">
      <Card>
        <CardHeader title="Account value" subtitle="Recorded after every close" />
        {d.equity_curve.length ? (
          <ResponsiveContainer width="100%" height={220}>
            <AreaChart data={[{ date: "Start", equity: d.starting_cash }, ...d.equity_curve.map((p) => ({ ...p, date: date(p.date) }))]}>
              <CartesianGrid stroke="#2a2a38" strokeDasharray="3 3" />
              <XAxis dataKey="date" tick={{ fill: "#8b8fa3", fontSize: 11 }} />
              <YAxis domain={["auto", "auto"]} width={80} tick={{ fill: "#8b8fa3", fontSize: 11 }} tickFormatter={(v) => `₹${Math.round(v).toLocaleString("en-IN")}`} />
              <Tooltip contentStyle={{ background: "#14141c", border: "1px solid #2a2a38" }} formatter={(v) => [inr(v), "Value"]} />
              <ReferenceLine y={d.starting_cash} stroke="#8b8fa3" strokeDasharray="4 4" />
              <Area dataKey="equity" stroke="#6ee7b7" fill="#6ee7b7" fillOpacity={0.12} strokeWidth={2} />
            </AreaChart>
          </ResponsiveContainer>
        ) : <p className="text-sm text-muted">The chart starts after your first trading day closes.</p>}
      </Card>
      <Card padded={false} className="p-2">
        <p className="px-3 py-2 text-sm text-muted">Profit and loss by day (booked trades)</p>
        <Table dense rowKey={(r) => r.date} rows={d.daily} empty={<EmptyState title="No trades yet" />} columns={[
          { key: "date", label: "Day", render: (r) => date(r.date) },
          { key: "orders", label: "Orders filled", align: "right" },
          { key: "realized_pnl", label: "Booked P&L", align: "right", render: (r) => <span className={r.realized_pnl >= 0 ? "text-up" : "text-down"}>{signed(r.realized_pnl)}</span> },
          { key: "charges", label: "Charges", align: "right", render: (r) => inr(r.charges) },
          { key: "net", label: "Net", align: "right", render: (r) => signed(r.realized_pnl - r.charges) },
        ]} />
      </Card>
    </div>
  )
}

export default function Practice() {
  const qc = useQueryClient()
  const [tab, setTab] = useState("positions")
  const [confirmReset, setConfirmReset] = useState(false)
  const acct = useQuery({ queryKey: ["practice", "account"], queryFn: () => api.get("/api/practice/account"),
    refetchInterval: (q) => (q.state.data?.market?.state === "OPEN" ? 15_000 : false) })
  const orders = useQuery({ queryKey: ["practice", "orders"], queryFn: () => api.get("/api/practice/orders"),
    refetchInterval: () => (acct.data?.market?.state === "OPEN" ? 15_000 : false) })
  const refresh = () => qc.invalidateQueries({ queryKey: ["practice"] })
  const exit = useMutation({ mutationFn: (r) => api.post("/api/practice/positions/exit", { symbol: r.symbol, product: r.product }), onSuccess: refresh })
  const cancel = useMutation({ mutationFn: (id) => api.post(`/api/practice/orders/${id}/cancel`), onSuccess: refresh })
  const reset = useMutation({ mutationFn: () => api.post("/api/practice/reset"), onSuccess: () => { setConfirmReset(false); refresh() } })
  const a = acct.data
  const all = orders.data?.orders || []
  const open = all.filter((o) => o.status === "OPEN")
  return (
    <>
      <PageHeader eyebrow="Trade" title="Practice account"
        subtitle="₹1,00,000 of virtual money to trade with real NSE prices. Orders, charges and profit and loss work like a real account; nothing here touches real money."
        actions={<Button icon={RotateCcw} variant="ghost" onClick={() => setConfirmReset(true)}>Start over</Button>} />
      {acct.isLoading && <LoadingBlock rows={4} />}
      {acct.isError && <ErrorState error={acct.error} onRetry={() => acct.refetch()} />}
      {a && (
        <>
          <div className="mb-6 grid grid-cols-2 gap-3 lg:grid-cols-6">
            <Stat label="Account value" value={inr(a.equity)} sub={`started with ${inr(a.starting_cash, { whole: true })}`} />
            <Stat label="Overall P&L" value={signed(a.net_pnl)} sub={pct(a.net_pnl_pct)} tone={toneOf(a.net_pnl)} />
            <Stat label="Today" value={signed(a.today_pnl)} sub={pct(a.today_pnl_pct)} tone={toneOf(a.today_pnl)} />
            <Stat label="Cash" value={inr(a.cash)} sub={`${inr(a.available_cash)} free`} />
            <Stat label="Invested" value={inr(a.invested)} sub={`unrealized ${signed(a.unrealized_pnl)}`} tone={toneOf(a.unrealized_pnl)} />
            <Stat label="Booked P&L" value={signed(a.realized_pnl)} sub={`charges ${inr(a.charges)}${a.win_rate !== null ? ` · ${num(a.win_rate, 0)}% winners` : ""}`} tone={toneOf(a.realized_pnl)} />
          </div>
          {exit.isError && <Notice tone="down" className="mb-4">{exit.error.message}</Notice>}
          <div className="grid gap-6 xl:grid-cols-[1fr_380px]">
            <div>
              <Tabs className="mb-4" value={tab} onChange={setTab} tabs={[
                { value: "positions", label: "Positions", count: a.positions.filter((p) => p.open).length },
                { value: "open", label: "Open orders", count: open.length },
                { value: "orders", label: "All orders", count: all.length },
                { value: "history", label: "P&L history" }]} />
              {tab === "positions" && <Positions rows={a.positions} onExit={(r) => exit.mutate(r)} exiting={exit.isPending ? `${exit.variables?.symbol}-${exit.variables?.product}` : null} />}
              {tab === "open" && <Orders rows={open} onCancel={(id) => cancel.mutate(id)} />}
              {tab === "orders" && <Orders rows={all} onCancel={(id) => cancel.mutate(id)} />}
              {tab === "history" && <History />}
            </div>
            <Ticket account={a} onDone={refresh} />
          </div>
          <p className="mt-6 text-xs text-muted">Prices from Yahoo Finance, a few minutes delayed. Charges follow discount-broker rates (₹20 or 0.03% intraday brokerage, free delivery, STT, exchange, SEBI, stamp duty, GST, DP on delivery sales). Not modelled: leverage, short selling, partial fills, T+1 settlement.</p>
        </>
      )}
      <Modal open={confirmReset} onClose={() => setConfirmReset(false)} title="Start over?"
        footer={<><Button variant="ghost" onClick={() => setConfirmReset(false)}>Keep my account</Button>
          <Button variant="danger" loading={reset.isPending} onClick={() => reset.mutate()}>Reset to ₹1,00,000</Button></>}>
        <p className="text-sm text-gray-200">This clears every order, position and the P&L history, and gives you a fresh ₹1,00,000.</p>
      </Modal>
    </>
  )
}
