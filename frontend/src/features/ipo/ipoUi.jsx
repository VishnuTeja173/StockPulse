import { Badge } from "../../ui"

const STATUS_TONE = {
  "STRONG RESEARCH CANDIDATE": "up", "RESEARCH CANDIDATE": "info", WATCH: "warn", NEUTRAL: "neutral",
  "HIGH RISK": "down", "INSUFFICIENT DATA": "neutral",
}
const PHASE_TONE = { OPEN: "up", UPCOMING: "info", LISTING_TODAY: "warn", LISTED: "neutral" }

export const StatusBadge = ({ status }) => status ? <Badge tone={STATUS_TONE[status] || "neutral"}>{status}</Badge> : null
export const PhaseBadge = ({ phase }) => <Badge tone={PHASE_TONE[phase] || "neutral"}>{(phase || "").replace("_", " ")}</Badge>

export function BuyPct({ value, live }) {
  if (value == null) return <span className="text-muted">—</span>
  const v = Number(value)
  return (
    <span className={v >= 65 ? "text-up" : v >= 45 ? "text-warn" : "text-down"}>
      <span className="font-mono font-semibold">{v.toFixed(0)}%</span>
      {live === false && <span className="ml-1 text-[10px] text-muted">est.</span>}
    </span>
  )
}
