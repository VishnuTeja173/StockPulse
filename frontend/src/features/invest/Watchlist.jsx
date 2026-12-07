import { useState } from "react"
import { Link } from "react-router-dom"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Bell, Eye, Trash2 } from "lucide-react"
import { api } from "../../lib/api"
import { useQuotes, useWatchlist } from "../../lib/hooks"
import { inr } from "../../lib/format"
import { Badge, Button, Card, Change, EmptyState, ErrorState, Input, LoadingBlock, PageHeader, Table } from "../../ui"
import SymbolSearch from "../../components/SymbolSearch"

function NoteCell({ item }) {
  const qc = useQueryClient()
  const [note, setNote] = useState(item.note)
  const save = useMutation({
    mutationFn: () => api.post("/user/watchlist/", { symbol: item.symbol, company_name: item.name, note }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["watchlist"] }),
  })
  return (
    <Input value={note} placeholder="Add a note…" className="min-w-[180px] py-1 text-xs"
      onChange={(e) => setNote(e.target.value)} onBlur={() => note !== item.note && save.mutate()} />
  )
}

export default function Watchlist() {
  const qc = useQueryClient()
  const list = useWatchlist()
  const quotes = useQuotes(list.data?.map((i) => i.symbol))
  const add = useMutation({
    mutationFn: ({ symbol, name }) => api.post("/user/watchlist/", { symbol, company_name: name || "" }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["watchlist"] }),
  })
  const remove = useMutation({
    mutationFn: (symbol) => api.del(`/user/watchlist/${encodeURIComponent(symbol)}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["watchlist"] }),
  })

  return (
    <>
      <PageHeader eyebrow="Invest" title="Watchlist" subtitle="Stocks you're tracking, with live prices refreshed every minute." />
      <Card className="mb-4">
        <SymbolSearch placeholder="Add a stock to your watchlist…" onSelect={(symbol, item) => add.mutate({ symbol, name: item?.name })} />
        {add.isError && <p className="mt-2 text-xs text-down">{add.error.message}</p>}
      </Card>
      {list.isLoading && <LoadingBlock />}
      {list.isError && <ErrorState error={list.error} onRetry={() => list.refetch()} />}
      {list.data && !list.data.length && <EmptyState icon={Eye} title="Your watchlist is empty" body="Search above to add stocks you want to keep an eye on." />}
      {list.data?.length > 0 && (
        <Card padded={false} className="p-2">
          <Table rowKey={(r) => r.symbol} rows={list.data} columns={[
            { key: "symbol", label: "Stock", render: (r) => (
              <Link to={`/stock/${r.symbol}`} className="hover:text-accent">
                <span className="font-mono font-semibold text-white">{r.symbol}</span>
                <span className="block max-w-[220px] truncate text-xs text-muted">{r.name}</span>
              </Link>) },
            { key: "price", label: "LTP", align: "right", render: (r) => inr(quotes.data?.[r.symbol]?.current_price) },
            { key: "chg", label: "Day", align: "right", render: (r) => (
              <span><Change value={quotes.data?.[r.symbol]?.change_percent} />
                {Math.abs(quotes.data?.[r.symbol]?.change_percent || 0) >= 3 && <Badge tone="warn" className="ml-1">MOVING</Badge>}</span>) },
            { key: "range", label: "52W range", align: "right", render: (r) => {
              const q = quotes.data?.[r.symbol]
              return q?.week52_high ? <span className="text-xs">{inr(q.week52_low)} – {inr(q.week52_high)}</span> : "—"
            } },
            { key: "note", label: "Note", render: (r) => <NoteCell item={r} /> },
            { key: "actions", label: "", render: (r) => (
              <div className="flex justify-end gap-1">
                <Link to={`/alerts?symbol=${r.symbol}`}><Button size="sm" variant="ghost" icon={Bell} aria-label="Create alert" /></Link>
                <Button size="sm" variant="ghost" icon={Trash2} aria-label="Remove" onClick={() => remove.mutate(r.symbol)} />
              </div>) },
          ]} />
        </Card>
      )}
    </>
  )
}
