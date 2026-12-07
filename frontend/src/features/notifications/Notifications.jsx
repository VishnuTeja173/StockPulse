import { useState } from "react"
import { Link } from "react-router-dom"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Bell, CheckCheck } from "lucide-react"
import { api } from "../../lib/api"
import { dateTime, timeAgo } from "../../lib/format"
import { Badge, Button, Card, EmptyState, ErrorState, LoadingBlock, PageHeader, Tabs } from "../../ui"
import { cx } from "../../lib/cx"

const KIND_TONE = { alert: "warn", trade: "info", system: "neutral" }

export default function Notifications() {
  const qc = useQueryClient()
  const [filter, setFilter] = useState("all")
  const q = useQuery({
    queryKey: ["notifications", "list", filter],
    queryFn: () => api.get("/api/v1/notifications", { unread_only: filter === "unread" || undefined, limit: 100 }),
    refetchInterval: 60_000,
  })
  const markRead = useMutation({
    mutationFn: (ids) => api.post("/api/v1/notifications/read", { ids }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["notifications"] }),
  })
  return (
    <>
      <PageHeader title="Notifications" subtitle="Fired alerts, paper-trade fills and square-offs, and triggered watched setups."
        actions={<Button icon={CheckCheck} disabled={!q.data?.unread} loading={markRead.isPending} onClick={() => markRead.mutate(null)}>Mark all read</Button>} />
      <Tabs className="mb-4 w-fit" value={filter} onChange={setFilter} tabs={[{ value: "all", label: "All" }, { value: "unread", label: "Unread", count: q.data?.unread }]} />
      {q.isLoading && <LoadingBlock />}
      {q.isError && <ErrorState error={q.error} onRetry={() => q.refetch()} />}
      {q.data && !q.data.notifications.length && <EmptyState icon={Bell} title="You're all caught up" body="Create alerts or watch a setup and you'll be notified here." />}
      {q.data?.notifications.length > 0 && (
        <Card padded={false}>
          <ul className="divide-y divide-border/60">
            {q.data.notifications.map((n) => (
              <li key={n.id} className={cx("flex gap-3 px-4 py-3", !n.read && "bg-accent/[0.03]")}>
                <span className={cx("mt-1.5 h-2 w-2 shrink-0 rounded-full", n.read ? "bg-transparent" : "bg-accent")} />
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-medium text-white">{n.title}</span>
                    <Badge tone={KIND_TONE[n.kind]}>{n.kind}</Badge>
                  </div>
                  {n.body && <p className="mt-0.5 text-sm text-gray-300">{n.body}</p>}
                  <div className="mt-1 flex gap-3 text-xs text-muted">
                    <span title={dateTime(n.created_at)}>{timeAgo(n.created_at)}</span>
                    {n.link && <Link to={n.link} onClick={() => !n.read && markRead.mutate([n.id])} className="text-accent hover:underline">Open</Link>}
                    {!n.read && <button className="hover:text-white" onClick={() => markRead.mutate([n.id])}>Mark read</button>}
                  </div>
                </div>
              </li>
            ))}
          </ul>
        </Card>
      )}
    </>
  )
}
