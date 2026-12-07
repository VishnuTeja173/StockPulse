import { Link } from "react-router-dom"
import { useQuery } from "@tanstack/react-query"
import { Bell } from "lucide-react"
import { api } from "../lib/api"

export default function NotificationBell() {
  const { data } = useQuery({
    queryKey: ["notifications", "unread"],
    queryFn: () => api.get("/api/v1/notifications/unread-count"),
    refetchInterval: 60_000,
    refetchOnWindowFocus: true,
  })
  const unread = data?.unread || 0
  return (
    <Link to="/notifications" aria-label={`Notifications${unread ? ` (${unread} unread)` : ""}`}
      className="relative rounded-lg p-2 text-muted hover:bg-white/5 hover:text-white">
      <Bell size={18} />
      {unread > 0 && (
        <span className="absolute -right-0.5 -top-0.5 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-down px-1 text-[10px] font-bold text-white">
          {unread > 99 ? "99+" : unread}
        </span>
      )}
    </Link>
  )
}
