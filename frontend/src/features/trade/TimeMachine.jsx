import { useState } from "react"
import { useSearchParams } from "react-router-dom"
import { useMutation } from "@tanstack/react-query"
import { FlaskConical } from "lucide-react"
import { api } from "../../lib/api"
import { inr, num, ratio } from "../../lib/format"
import { RANGE_CHOICES, STOP_RULES, VERDICT_TONE } from "../../lib/constants"
import { Badge, Button, Card, CardHeader, EmptyState, Field, Input, Notice, PageHeader, Select, Stat, Table } from "../../ui"
import SymbolSearch from "../../components/SymbolSearch"
import { FanChart, Histogram } from "../../components/SimCharts"

export default function TimeMachine() {
  const [params] = useSearchParams()
  const [form, setForm] = useState({
    symbol: params.get("symbol") || "", entry: params.get("entry") || "", stop: params.get("stop") || "",
    target: params.get("target") || "", entry_time: params.get("entry_time") ? params.get("entry_time").slice(11, 16) : "",
    stop_rule: params.get("stop_rule") || "or_mid", range: params.get("range") || 15, r: params.get("r") || 2,
  })
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value })
  const run = useMutation({
    mutationFn: () => {
      let entryTime = null
      if (form.entry_time) {
        const today = new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Kolkata" })
        entryTime = `${today}T${form.entry_time}:00+05:30`
      }
      return api.post("/api/trading/timemachine", {
        symbol: form.symbol, entry_price: Number(form.entry), stop_price: Number(form.stop), target_price: Number(form.target),
        entry_time: entryTime, stop_rule: form.stop_rule === "price" ? "or_mid" : form.stop_rule,
        range_minutes: Number(form.range), target_r: Number(form.r),
      })
    },
  })
  const valid = form.symbol && Number(form.stop) < Number(form.entry) && Number(form.entry) < Number(form.target)
  const d = run.data
  const mc = d?.monte_carlo

  return (
    <>
      <PageHeader eyebrow="Trade" title="Time machine"
        subtitle="Replays your plan through 10,000 sessions built from the stock's last ~60 days of 5-minute bars, then compares the odds with the break-even win rate for your reward:risk." />
      <Card className="mb-6">
        <form className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4" onSubmit={(e) => { e.preventDefault(); run.mutate() }}>
          <Field label="Stock" className="sm:col-span-2">
            {form.symbol
              ? <div className="flex items-center justify-between rounded-lg border border-border bg-surface px-3 py-2 text-sm"><span className="font-mono text-white">{form.symbol}</span>
                  <button type="button" className="text-xs text-accent" onClick={() => setForm({ ...form, symbol: "" })}>Change</button></div>
              : <SymbolSearch onSelect={(symbol) => setForm({ ...form, symbol })} />}
          </Field>
          <Field label="Entry time (IST)" hint="Blank = now"><Input type="time" value={form.entry_time} onChange={set("entry_time")} /></Field>
          <Field label="Target (R) for history replay"><Input type="number" step="0.5" min="0.5" max="10" value={form.r} onChange={set("r")} /></Field>
          <Field label="Entry (₹)"><Input type="number" step="0.05" value={form.entry} onChange={set("entry")} required /></Field>
          <Field label="Stop (₹)"><Input type="number" step="0.05" value={form.stop} onChange={set("stop")} required /></Field>
          <Field label="Target (₹)"><Input type="number" step="0.05" value={form.target} onChange={set("target")} required /></Field>
          <Field label="Stop rule (history replay)"><Select value={form.stop_rule} onChange={set("stop_rule")} options={STOP_RULES.filter((s) => s.value !== "price")} /></Field>
          <Field label="Opening range (history replay)"><Select value={form.range} onChange={set("range")} options={RANGE_CHOICES.map((m) => ({ value: m, label: `${m} min` }))} /></Field>
          <div className="flex items-end sm:col-span-2 lg:col-span-3">
            <Button type="submit" variant="primary" icon={FlaskConical} loading={run.isPending} disabled={!valid}>Run 10,000 replays</Button>
            {!valid && form.entry && <span className="ml-3 text-xs text-warn">Long only: stop &lt; entry &lt; target.</span>}
          </div>
        </form>
      </Card>

      {run.isError && <Notice tone="down" className="mb-6">{run.error.message}</Notice>}
      {!d && !run.isError && <EmptyState icon={FlaskConical} title="Set a plan and run it" body="Tip: open this from the planner and the plan is filled in for you." />}
      {d && (
        <div className="space-y-4">
          <Card>
            <div className="flex flex-wrap items-center gap-3">
              <Badge tone={VERDICT_TONE[d.verdict.label]} className="text-sm">{d.verdict.label.replaceAll("_", " ")}</Badge>
              <p className="flex-1 text-sm text-gray-200">{d.verdict.headline}</p>
            </div>
            {d.verdict.notes.map((n) => <p key={n} className="mt-2 text-xs text-warn">{n}</p>)}
            <div className="mt-4 grid grid-cols-2 gap-3 md:grid-cols-5">
              <Stat label="Target first" value={ratio(mc.p_target)} tone="up" />
              <Stat label="Stop first" value={ratio(mc.p_stop)} tone="down" />
              <Stat label="Neither (flat-by)" value={ratio(mc.p_neither)} />
              <Stat label="Break-even" value={ratio(d.verdict.break_even)} sub={`at ${mc.r_at_target}R`} />
              <Stat label="Average R" value={num(mc.avg_R, 3)} tone={mc.avg_R > 0 ? "up" : mc.avg_R < 0 ? "down" : undefined} />
            </div>
            <p className="mt-3 text-xs text-muted">
              Pool: {d.pool.sessions} full sessions ({d.pool.first} → {d.pool.last}){d.pool.skipped_short_sessions.length ? `, ${d.pool.skipped_short_sessions.length} short sessions skipped` : ""}.
              Entry bar {d.plan.entry_time}, flat by {d.plan.flat_by}; {mc.bars_left} bars simulated, seed {mc.seed}, ±{mc.window} bar window. {d.disclaimer}
            </p>
          </Card>
          <div className="grid gap-4 lg:grid-cols-2">
            <Card><CardHeader title="Price fan" subtitle="Median with 25–75% and 5–95% bands." />
              <FanChart bands={mc.bands} entry={d.plan.entry} stop={d.plan.stop} target={d.plan.target} /></Card>
            <Card><CardHeader title="Close at flat-by" subtitle={`Median ${inr(mc.median_close)} · 5–95% ${inr(mc.p5_close)} – ${inr(mc.p95_close)}`} />
              <Histogram hist={mc.hist} entry={d.plan.entry} /></Card>
          </div>
          <Card>
            <CardHeader title="The same ORB rule on past sessions" subtitle={`${d.history.triggered} of ${d.history.sessions} sessions triggered · target ${d.history.target} · stop ${d.history.stop} · flat-by ${d.history.flat_by} · win rate ${ratio(d.history.win_rate)} · avg ${num(d.history.avg_R, 2)}R`} />
            <Table rows={[...d.history.trades].reverse()} dense empty={<EmptyState title="The rule never triggered in this window" />} columns={[
              { key: "date", label: "Date" }, { key: "time", label: "Entry bar" },
              { key: "entry", label: "Entry", align: "right", render: (t) => inr(t.entry) },
              { key: "stop", label: "Stop", align: "right", render: (t) => inr(t.stop) },
              { key: "target", label: "Target", align: "right", render: (t) => inr(t.target) },
              { key: "outcome", label: "Outcome", render: (t) => <Badge tone={t.outcome === "target" ? "up" : t.outcome === "stop" ? "down" : "neutral"}>{t.outcome}</Badge> },
              { key: "R", label: "R", align: "right", render: (t) => num(t.R, 2) },
            ]} />
          </Card>
        </div>
      )}
    </>
  )
}
