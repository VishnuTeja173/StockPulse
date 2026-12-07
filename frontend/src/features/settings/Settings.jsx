import { useState } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { BellRing, KeyRound, ShieldCheck, User } from "lucide-react"
import { api } from "../../lib/api"
import { useAuth } from "../../lib/authContext"
import { disablePush, enablePush, pushState } from "../../lib/push"
import { Button, Card, CardHeader, ErrorState, Field, Input, LoadingBlock, Notice, PageHeader, Toggle } from "../../ui"

function Profile() {
  const { user, setUser } = useAuth()
  const [name, setName] = useState(user?.display_name || "")
  const save = useMutation({ mutationFn: () => api.patch("/auth/me", { display_name: name.trim() }), onSuccess: (u) => setUser(u) })
  return (
    <Card>
      <CardHeader icon={User} title="Profile" subtitle={user?.email} />
      <div className="flex flex-wrap items-end gap-3">
        <Field label="Display name" className="min-w-[220px] flex-1"><Input value={name} maxLength={80} onChange={(e) => setName(e.target.value)} /></Field>
        <Button variant="primary" loading={save.isPending} onClick={() => save.mutate()}>Save</Button>
      </div>
      {save.isSuccess && <p className="mt-2 text-xs text-up">Saved.</p>}
      {save.isError && <p className="mt-2 text-xs text-down">{save.error.message}</p>}
    </Card>
  )
}

function Password() {
  const [form, setForm] = useState({ current: "", next: "", confirm: "" })
  const [localError, setLocalError] = useState("")
  const save = useMutation({
    mutationFn: () => api.post("/auth/change-password", { current_password: form.current, new_password: form.next }),
    onSuccess: () => setForm({ current: "", next: "", confirm: "" }),
  })
  const submit = (e) => {
    e.preventDefault()
    setLocalError("")
    if (form.next.length < 8) return setLocalError("Use at least 8 characters.")
    if (form.next !== form.confirm) return setLocalError("The new passwords don't match.")
    save.mutate()
  }
  return (
    <Card>
      <CardHeader icon={KeyRound} title="Password" />
      <form onSubmit={submit} className="grid gap-3 sm:grid-cols-3">
        <Field label="Current"><Input type="password" autoComplete="current-password" value={form.current} onChange={(e) => setForm({ ...form, current: e.target.value })} required /></Field>
        <Field label="New"><Input type="password" autoComplete="new-password" value={form.next} onChange={(e) => setForm({ ...form, next: e.target.value })} required /></Field>
        <Field label="Confirm new"><Input type="password" autoComplete="new-password" value={form.confirm} onChange={(e) => setForm({ ...form, confirm: e.target.value })} required /></Field>
        <div className="sm:col-span-3"><Button type="submit" loading={save.isPending}>Change password</Button>
          {(localError || save.isError) && <span className="ml-3 text-xs text-down">{localError || save.error.message}</span>}
          {save.isSuccess && <span className="ml-3 text-xs text-up">Password changed.</span>}</div>
      </form>
    </Card>
  )
}

const NUMBER_FIELDS = [
  ["account_equity_inr", "Paper account equity (₹)", "Sizing and caps are computed from this."],
  ["max_loss_per_trade_inr", "Max loss per trade (₹)", "Loss at the stop for one trade."],
  ["max_daily_loss_inr", "Max daily loss (₹)", "Sum of today's entries' losses at their stops."],
  ["max_trades_per_day", "Max entries per day", ""],
  ["max_orders_per_day", "Max orders per day", "Includes cancelled orders."],
  ["max_position_pct", "Max position (% of equity)", ""],
  ["cash_buffer_pct", "Cash buffer (% kept free)", ""],
  ["min_order_inr", "Min order (₹)", ""],
  ["max_order_inr", "Max order (₹)", ""],
  ["min_reward_risk", "Min reward:risk", "Plans under this are refused."],
  ["min_volume_x", "Min trigger volume (× OR avg)", "0 = off. Breakout bar volume vs opening-range average."],
]

function RiskSettings() {
  const q = useQuery({ queryKey: ["trading", "settings"], queryFn: () => api.get("/api/trading/settings") })
  if (q.isLoading) return <Card><LoadingBlock rows={2} /></Card>
  if (q.isError) return <ErrorState error={q.error} />
  return <RiskSettingsForm initial={q.data} />
}

function RiskSettingsForm({ initial }) {
  const qc = useQueryClient()
  const [form, setForm] = useState({ ...initial, blocked_symbols: (initial.blocked_symbols || []).join(", ") })
  const save = useMutation({
    mutationFn: () => {
      const body = { ...form, blocked_symbols: form.blocked_symbols.split(",").map((s) => s.trim().toUpperCase()).filter(Boolean) }
      NUMBER_FIELDS.forEach(([k]) => { body[k] = Number(body[k]) })
      return api.put("/api/trading/settings", body)
    },
    onSuccess: (data) => { qc.setQueryData(["trading", "settings"], data); qc.invalidateQueries({ queryKey: ["trading", "session"] }) },
  })
  return (
    <Card>
      <CardHeader icon={ShieldCheck} title="Paper-trading risk rules" subtitle="The risk gate checks every paper order against these before it can be created or approved." />
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {NUMBER_FIELDS.map(([k, label, hint]) => (
          <Field key={k} label={label} hint={hint}><Input type="number" step="any" value={form[k]} onChange={(e) => setForm({ ...form, [k]: e.target.value })} /></Field>
        ))}
        <Field label="No entries before (IST)"><Input type="time" value={form.no_entries_before} onChange={(e) => setForm({ ...form, no_entries_before: e.target.value })} /></Field>
        <Field label="No entries after (IST)"><Input type="time" value={form.no_entries_after} onChange={(e) => setForm({ ...form, no_entries_after: e.target.value })} /></Field>
        <Field label="Flat by (IST)" hint="Open positions are squared off at this time."><Input type="time" value={form.flat_by} onChange={(e) => setForm({ ...form, flat_by: e.target.value })} /></Field>
        <Field label="Blocked symbols" hint="Comma-separated; orders in these are refused." className="sm:col-span-2"><Input value={form.blocked_symbols} onChange={(e) => setForm({ ...form, blocked_symbols: e.target.value })} /></Field>
        <div className="flex items-end"><Toggle checked={form.regime_gate} onChange={(v) => setForm({ ...form, regime_gate: v })} label="Block entries when the market regime is STRESSED" /></div>
      </div>
      <div className="mt-4 flex items-center gap-3">
        <Button variant="primary" loading={save.isPending} onClick={() => save.mutate()}>Save risk rules</Button>
        {save.isSuccess && <span className="text-xs text-up">Saved.</span>}
        {save.isError && <span className="text-xs text-down">{save.error.message}</span>}
      </div>
    </Card>
  )
}

function PushSettings() {
  const q = useQuery({ queryKey: ["push-state"], queryFn: pushState })
  const toggle = useMutation({
    mutationFn: (on) => (on ? enablePush(q.data.publicKey) : disablePush()),
    onSuccess: () => q.refetch(),
  })
  const s = q.data
  return (
    <Card>
      <CardHeader icon={BellRing} title="Push notifications" subtitle="Get alerts and trade fills on this device even when StockPulse is closed." />
      {q.isLoading ? <LoadingBlock rows={1} /> : !s?.supported ? <Notice tone="neutral">This browser doesn't support web push. On iPhone, add StockPulse to the home screen first.</Notice>
        : !s.enabled ? <Notice tone="neutral">Push isn't configured on the server (VAPID keys). Notifications still arrive in your inbox.</Notice>
          : (
            <div className="flex items-center gap-3">
              <Toggle checked={s.subscribed} onChange={(on) => toggle.mutate(on)} label={s.subscribed ? "Enabled on this device" : "Off on this device"} />
              {toggle.isError && <span className="text-xs text-down">{toggle.error.message}</span>}
            </div>
          )}
    </Card>
  )
}

export default function Settings() {
  return (
    <>
      <PageHeader title="Settings" />
      <div className="space-y-4">
        <Profile />
        <RiskSettings />
        <PushSettings />
        <Password />
      </div>
    </>
  )
}
