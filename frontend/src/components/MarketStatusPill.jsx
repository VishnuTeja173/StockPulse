import { useQuery } from "@tanstack/react-query"
import { api } from "../lib/api"
import {  } from "../ui"
import { cx } from "../lib/cx"

const LABEL = { OPEN: "Market open", PRE_OPEN: "Pre-open", CLOSED: "Closed", HOLIDAY: "Holiday", WEEKEND: "Weekend" }

export default function MarketStatusPill() {
  const { data } = useQuery({
    queryKey: ["market", "status"],
    queryFn: () => api.get("/api/v1/market/status"),
    refetchInterval: 60_000,
  })
  if (!data) return null
  const open = data.state === "OPEN"
  return (
    <span title={data.holiday || (data.calendar_verified ? "" : data.calendar_status === "tentative" ? "Holiday calendar is tentative until NSE publishes this year's list" : "Holiday calendar not yet published for this year")}
      className={cx("hidden items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs sm:inline-flex",
        open ? "border-up/30 bg-up/10 text-up" : "border-border bg-surface text-muted")}>
      <span className={cx("h-1.5 w-1.5 rounded-full", open ? "animate-pulse bg-up" : "bg-muted")} />
      NSE · {LABEL[data.state] || data.state}
    </span>
  )
}
