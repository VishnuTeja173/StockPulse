import { useState } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Download, NotebookPen } from "lucide-react"
import { api, downloadFile } from "../../lib/api"
import { dateTime, inr, num, ratio, signed, tone } from "../../lib/format"
import { VERDICT_TONE } from "../../lib/constants"
import { Badge, Button, Card, CardHeader, EmptyState, ErrorState, Field, Input, LoadingBlock, Modal, PageHeader, Stat, Table, Tabs, Textarea } from "../../ui"
import { cx } from "../../lib/cx"
import { EquityCurve } from "../../components/SimCharts"

function EditEntry({ trade, onClose }) {
  const qc = useQueryClient()
  const [notes, setNotes] = useState(trade.notes || "")
  const [tags, setTags] = useState((trade.tags || []).join(", "))
  const save = useMutation({
    mutationFn: () => api.patch(`/api/trading/paper-trades/${trade.id}/journal`, {
      notes, tags: tags.split(",").map((t) => t.trim()).filter(Boolean).slice(0, 12),
    }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["journal"] }); onClose() },
  })
  return (
    <Modal open onClose={onClose} title={`${trade.symbol} · journal`} footer={<>
      <Button variant="ghost" onClick={onClose}>Cancel</Button>
      <Button variant="primary" loading={save.isPending} onClick={() => save.mutate()}>Save</Button></>}>
      <Field label="Notes"><Textarea rows={5} value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="What did you see, what did you do, what would you change?" /></Field>
      <Field label="Tags" hint="Comma-separated, e.g. chased, A+ setup, news" className="mt-3"><Input value={tags} onChange={(e) => setTags(e.target.value)} /></Field>
      {save.isError && <p className="mt-2 text-xs text-down">{save.error.message}</p>}
    </Modal>
  )
}

const BREAKDOWNS = [
  { value: "by_setup", label: "Setup" }, { value: "by_stop_rule", label: "Stop rule" },
  { value: "by_exit_reason", label: "Exit" }, { value: "by_hour", label: "Entry hour" },
]

export default function Journal() {
  const journal = useQuery({ queryKey: ["journal"], queryFn: () => api.get("/api/trading/journal") })
  const [editing, setEditing] = useState(null)
  const [group, setGroup] = useState("by_setup")
  const [downloading, setDownloading] = useState(false)

  const download = async () => {
    setDownloading(true)
    try { await downloadFile("/api/trading/journal.csv", "stockpulse-journal.csv") } finally { setDownloading(false) }
  }

  return (
    <>
      <PageHeader eyebrow="Trade" title="Journal" subtitle="Every closed paper trade, with the numbers that tell you whether your edge is real."
        actions={<Button icon={Download} loading={downloading} onClick={download}>Export CSV</Button>} />
      {journal.isLoading && <LoadingBlock rows={4} />}
      {journal.isError && <ErrorState error={journal.error} onRetry={() => journal.refetch()} />}
      {journal.data && !journal.data.trades.length && (
        <EmptyState icon={NotebookPen} title="No closed trades yet" body="Closed paper trades land here with R-multiples, win rate, expectancy and drawdown." />
      )}
      {journal.data?.trades.length > 0 && (() => {
        const o = journal.data.stats.overall
        return (
          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-3 md:grid-cols-4 lg:grid-cols-7">
              <Stat label="Trades" value={o.trades} sub={`${o.wins}W / ${o.losses}L`} />
              <Stat label="Win rate" value={ratio(o.win_rate)} />
              <Stat label="Avg R" value={num(o.avg_R, 2)} tone={tone(o.avg_R)} />
              <Stat label="Expectancy" value={o.expectancy_R != null ? `${num(o.expectancy_R, 2)}R` : "—"} tone={tone(o.expectancy_R)} />
              <Stat label="Profit factor" value={num(o.profit_factor, 2)} />
              <Stat label="Net P&L" value={signed(o.total_pnl_inr)} tone={tone(o.total_pnl_inr)} />
              <Stat label="Max drawdown" value={inr(o.max_drawdown_inr)} tone={o.max_drawdown_inr < 0 ? "down" : undefined} />
            </div>
            <div className="grid gap-4 lg:grid-cols-2">
              <Card><CardHeader title="Equity curve" subtitle="Cumulative paper P&L by trade." /><EquityCurve points={journal.data.stats.equity_curve} /></Card>
              <Card>
                <CardHeader title="Breakdown" actions={<Tabs value={group} onChange={setGroup} tabs={BREAKDOWNS} />} />
                <Table rows={journal.data.stats[group]} rowKey={(r) => String(r.key)} dense columns={[
                  { key: "key", label: "Group", render: (r) => String(r.key).replace("_", " ") },
                  { key: "trades", label: "Trades", align: "right" },
                  { key: "win_rate", label: "Win", align: "right", render: (r) => ratio(r.win_rate, 0) },
                  { key: "avg_R", label: "Avg R", align: "right", render: (r) => num(r.avg_R, 2) },
                  { key: "total_pnl_inr", label: "P&L", align: "right", render: (r) => <span className={cx(r.total_pnl_inr >= 0 ? "text-up" : "text-down")}>{signed(r.total_pnl_inr)}</span> },
                ]} />
              </Card>
            </div>
            <Card padded={false} className="p-2">
              <Table rows={journal.data.trades} rowKey={(t) => t.id} onRowClick={setEditing} columns={[
                { key: "closed_at", label: "Closed", render: (t) => <span className="text-xs">{dateTime(t.closed_at)}</span> },
                { key: "symbol", label: "Stock", render: (t) => <span className="font-mono font-semibold text-white">{t.symbol}</span> },
                { key: "setup", label: "Setup", render: (t) => <span className="text-xs">{t.setup?.toUpperCase()} · {t.stop_rule}</span> },
                { key: "quantity", label: "Qty", align: "right" },
                { key: "entry_price", label: "Entry", align: "right", render: (t) => inr(t.entry_price) },
                { key: "exit_price", label: "Exit", align: "right", render: (t) => inr(t.exit_price) },
                { key: "exit_reason", label: "Exit", render: (t) => <Badge tone={t.exit_reason === "TARGET" ? "up" : t.exit_reason === "STOP" ? "down" : "neutral"}>{t.exit_reason}</Badge> },
                { key: "r_multiple", label: "R", align: "right", render: (t) => <span className={cx(t.r_multiple > 0 ? "text-up" : t.r_multiple < 0 ? "text-down" : "")}>{num(t.r_multiple, 2)}</span> },
                { key: "realized_pnl_inr", label: "P&L", align: "right", render: (t) => signed(t.realized_pnl_inr) },
                { key: "tm", label: "TM", render: (t) => t.tm_verdict ? <Badge tone={VERDICT_TONE[t.tm_verdict.label]}>{t.tm_verdict.label.replaceAll("_", " ")}</Badge> : "—" },
                { key: "notes", label: "Notes", render: (t) => <span className="block max-w-[220px] truncate text-xs text-muted">{t.notes || (t.tags || []).join(", ") || "Add notes…"}</span> },
              ]} />
            </Card>
          </div>
        )
      })()}
      {editing && <EditEntry trade={editing} onClose={() => setEditing(null)} />}
    </>
  )
}
