import { Link } from "react-router-dom"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Check, RefreshCw, X } from "lucide-react"
import { api } from "../../../lib/api"
import { dateTime, inr, signed } from "../../../lib/format"
import { VERDICT_TONE } from "../../../lib/constants"
import { Badge, Button, Card, CardHeader, EmptyState, Notice, Table } from "../../../ui"
import { cx } from "../../../lib/cx"

const STATUS_TONE = { PENDING: "warn", OPEN: "info", CLOSED: "neutral", CANCELLED: "neutral" }

export default function PaperTrades() {
  const qc = useQueryClient()
  const trades = useQuery({ queryKey: ["paper-trades"], queryFn: () => api.get("/api/trading/paper-trades"), refetchInterval: 60_000 })
  const done = () => {
    qc.invalidateQueries({ queryKey: ["paper-trades"] })
    qc.invalidateQueries({ queryKey: ["journal"] })
    qc.invalidateQueries({ queryKey: ["alerts"] })
  }
  const act = useMutation({ mutationFn: ({ id, action }) => api.post(`/api/trading/paper-trades/${id}/${action}`), onSuccess: done })
  const monitor = useMutation({ mutationFn: () => api.post("/api/trading/paper-trades/monitor"), onSuccess: done })

  const active = (trades.data?.trades || []).filter((t) => t.status === "PENDING" || t.status === "OPEN")
  return (
    <Card>
      <CardHeader title="Paper orders & positions" subtitle="Approval re-checks the setup and risk gate. Stops and targets are monitored every minute; open positions are squared off at flat-by."
        actions={<Button size="sm" icon={RefreshCw} loading={monitor.isPending} onClick={() => monitor.mutate()}>Check stops now</Button>} />
      {act.isError && <Notice tone="down" className="mb-3">{act.error.message}</Notice>}
      <Table rows={active} rowKey={(t) => t.id} dense
        empty={<EmptyState title="No pending orders or open positions" body="Analyze a setup in the planner, then create a paper order." />}
        columns={[
          { key: "symbol", label: "Stock", render: (t) => <Link to={`/trade/planner?symbol=${t.symbol}`} className="font-mono font-semibold text-white hover:text-accent">{t.symbol}</Link> },
          { key: "status", label: "Status", render: (t) => <Badge tone={STATUS_TONE[t.status]}>{t.status}</Badge> },
          { key: "quantity", label: "Qty", align: "right" },
          { key: "entry_price", label: "Entry", align: "right", render: (t) => inr(t.entry_price) },
          { key: "stop_price", label: "Stop", align: "right", render: (t) => <span className="text-down">{inr(t.stop_price)}</span> },
          { key: "target_price", label: "Target", align: "right", render: (t) => <span className="text-up">{inr(t.target_price)}</span> },
          { key: "max_loss_inr", label: "Max loss", align: "right", render: (t) => inr(t.max_loss_inr) },
          { key: "tm", label: "Time machine", render: (t) => t.tm_verdict ? <Badge tone={VERDICT_TONE[t.tm_verdict.label]}>{t.tm_verdict.label.replace("_", " ")}</Badge> : "—" },
          { key: "when", label: "Since", render: (t) => <span className="text-xs text-muted">{dateTime(t.opened_at || t.created_at)}</span> },
          { key: "actions", label: "", render: (t) => (
            <div className="flex justify-end gap-1">
              {t.status === "PENDING" && <>
                <Button size="sm" variant="primary" icon={Check} loading={act.isPending && act.variables?.id === t.id && act.variables?.action === "approve"}
                  onClick={() => act.mutate({ id: t.id, action: "approve" })}>Approve</Button>
                <Button size="sm" variant="ghost" icon={X} onClick={() => act.mutate({ id: t.id, action: "cancel" })}>Cancel</Button>
              </>}
              {t.status === "OPEN" && <Button size="sm" variant="danger"
                onClick={() => window.confirm(`Close the ${t.symbol} paper position at the latest price?`) && act.mutate({ id: t.id, action: "close" })}>Close</Button>}
            </div>) },
        ]} />
      {(trades.data?.trades || []).some((t) => t.status === "CLOSED") && (
        <p className="mt-3 text-xs text-muted">
          Last closed: {(() => { const c = trades.data.trades.find((t) => t.status === "CLOSED"); return <span className={cx(c.realized_pnl_inr >= 0 ? "text-up" : "text-down")}>{c.symbol} {signed(c.realized_pnl_inr)} ({c.exit_reason})</span> })()}
          {" · "}<Link to="/trade/journal" className="text-accent hover:underline">Open journal</Link>
        </p>
      )}
    </Card>
  )
}
