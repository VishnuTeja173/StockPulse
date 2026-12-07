import { Link } from "react-router-dom"
import { useQuery } from "@tanstack/react-query"
import { api } from "../../lib/api"
import { useQuotes, useWatchlist } from "../../lib/hooks"
import { inr } from "../../lib/format"
import { Card, CardHeader, Change, PageHeader } from "../../ui"
import SymbolSearch from "../../components/SymbolSearch"

const POPULAR = ["RELIANCE", "HDFCBANK", "TCS", "INFY", "ICICIBANK", "SBIN", "BHARTIARTL", "ITC", "LT", "TATAMOTORS", "BAJFINANCE", "MARUTI"]

function QuoteGrid({ symbols }) {
  const quotes = useQuotes(symbols)
  return (
    <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-4">
      {symbols.map((s) => {
        const q = quotes.data?.[s]
        return (
          <Link key={s} to={`/stock/${s}`} className="rounded-xl border border-border bg-surface px-3 py-2.5 hover:border-accent/40">
            <p className="font-mono text-sm font-semibold text-white">{s}</p>
            <p className="truncate text-xs text-muted">{q?.company_name || ""}</p>
            <div className="mt-1 flex items-baseline justify-between">
              <span className="font-mono text-sm">{inr(q?.current_price)}</span>
              <Change value={q?.change_percent} className="text-xs" />
            </div>
          </Link>
        )
      })}
    </div>
  )
}

export default function ResearchHome() {
  const watch = useWatchlist()
  const indexes = useQuery({ queryKey: ["indexes"], queryFn: () => api.get("/indexes"), staleTime: 3600_000 })
  const watched = (watch.data || []).map((w) => w.symbol).slice(0, 12)
  return (
    <>
      <PageHeader eyebrow="Research" title="Stock research" subtitle="Charts, technicals, an AI read and the latest headlines for any NSE stock." />
      <Card className="mb-6">
        <SymbolSearch autoFocus placeholder="Search by symbol or company name…" />
        {indexes.data && <p className="mt-2 text-xs text-muted">Covers {Object.keys(indexes.data.indexes).length} NSE indices: {Object.keys(indexes.data.indexes).join(" · ")}</p>}
      </Card>
      {watched.length > 0 && (
        <Card className="mb-6"><CardHeader title="From your watchlist" /><QuoteGrid symbols={watched} /></Card>
      )}
      <Card><CardHeader title="Most traded" /><QuoteGrid symbols={POPULAR} /></Card>
    </>
  )
}
