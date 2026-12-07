import { ExternalLink } from "lucide-react"
import { Badge, EmptyState } from "../ui"

const TAG_TONE = { results: "info", order_win: "up", block_deal: "warn", regulatory: "down", rating: "info",
  corporate_action: "neutral", mna: "info", management: "warn", ipo: "neutral" }

export default function NewsList({ items, limit, compact }) {
  if (!items?.length) return <EmptyState title="No recent headlines" body="Nothing in the news feeds for this stock in the last few days." />
  return (
    <ul className="divide-y divide-border/60">
      {(limit ? items.slice(0, limit) : items).map((n, i) => (
        <li key={`${n.link}-${i}`} className={compact ? "py-2" : "py-3"}>
          <a href={n.link} target="_blank" rel="noreferrer" className="group flex items-start gap-2">
            <span className="flex-1 text-sm text-gray-200 group-hover:text-white">{n.title}</span>
            <ExternalLink size={12} className="mt-1 shrink-0 text-muted group-hover:text-accent" />
          </a>
          <div className="mt-1 flex flex-wrap items-center gap-1.5 text-xs text-muted">
            <span>{n.source}</span>
            {n.published && <span>· {n.published.replace(/ \d{2}:\d{2}:\d{2} GMT$/, "")}</span>}
            {(n.tags || []).map((t) => <Badge key={t} tone={TAG_TONE[t]}>{t.replace("_", " ")}</Badge>)}
          </div>
        </li>
      ))}
    </ul>
  )
}
