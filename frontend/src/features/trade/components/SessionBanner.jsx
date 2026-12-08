import { Clock } from "lucide-react"
import { useSession } from "../../../lib/hooks"
import { Badge, Notice } from "../../../ui"

export default function SessionBanner() {
  const { data } = useSession()
  if (!data) return null
  const m = data.market
  return (
    <Notice tone={data.entry.allowed ? "up" : "neutral"} className="mb-6 flex flex-wrap items-center gap-x-4 gap-y-1">
      <span className="flex items-center gap-2 font-medium"><Clock size={14} />
        {data.entry.allowed ? "Entry window open" : data.entry.reason}</span>
      <span className="text-xs text-gray-300">NSE {m.state.replace("_", " ").toLowerCase()}{m.holiday ? ` (${m.holiday})` : ""}</span>
      {data.window && <span className="text-xs text-gray-300">Entries {data.window.no_entries_before}–{data.window.no_entries_after} · flat by {data.window.flat_by} IST</span>}
      {!m.calendar_verified && <Badge tone="warn">{m.calendar_status === "tentative" ? "holiday calendar tentative" : "holiday calendar unverified"}</Badge>}
      <Badge tone="info" className="ml-auto">Paper trading only</Badge>
    </Notice>
  )
}
