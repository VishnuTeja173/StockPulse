import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Trash2 } from "lucide-react"
import { api } from "../../../lib/api"
import { inr } from "../../../lib/format"
import { SETUP_STATUS_TONE } from "../../../lib/constants"
import { Badge, Button, Card, CardHeader, Table } from "../../../ui"

const STATUS_TONE = { WATCHING: "info", TRIGGERED: "up", EXPIRED: "neutral" }

export default function WatchedSetups() {
  const qc = useQueryClient()
  const watched = useQuery({ queryKey: ["watched-setups"], queryFn: () => api.get("/api/trading/watch"), select: (d) => d.watched, refetchInterval: 60_000 })
  const remove = useMutation({ mutationFn: (id) => api.del(`/api/trading/watch/${id}`), onSuccess: () => qc.invalidateQueries({ queryKey: ["watched-setups"] }) })
  if (!watched.data?.length) return null
  return (
    <Card>
      <CardHeader title="Watched setups" subtitle="You get a notification the minute one triggers (checked every minute in session)." />
      <Table rows={watched.data} rowKey={(w) => w.id} dense columns={[
        { key: "symbol", label: "Stock", render: (w) => <span className="font-mono text-white">{w.symbol}</span> },
        { key: "setup", label: "Setup", render: (w) => (w.setup === "level" ? `Level ${inr(w.level)}` : `ORB ${w.range_minutes}m`) },
        { key: "session_date", label: "Session" },
        { key: "status", label: "Status", render: (w) => <Badge tone={STATUS_TONE[w.status]}>{w.status}</Badge> },
        { key: "last_state", label: "Last check", render: (w) => w.last_state ? <Badge tone={SETUP_STATUS_TONE[w.last_state]}>{w.last_state}</Badge> : "—" },
        { key: "x", label: "", render: (w) => <Button size="sm" variant="ghost" icon={Trash2} aria-label="Remove" onClick={() => remove.mutate(w.id)} /> },
      ]} />
    </Card>
  )
}
