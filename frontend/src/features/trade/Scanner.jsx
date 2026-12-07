import { useState } from "react"
import { useNavigate } from "react-router-dom"
import { useQuery } from "@tanstack/react-query"
import { RefreshCw } from "lucide-react"
import { api } from "../../lib/api"
import { dateTime, inr, num } from "../../lib/format"
import { SETUP_STATUS_TONE, SIGNAL_TONE } from "../../lib/constants"
import { Badge, Button, Card, Change, EmptyState, ErrorState, LoadingBlock, Notice, PageHeader, Select, Table, Tabs } from "../../ui"
import SessionBanner from "./components/SessionBanner"
import PaperTrades from "./components/PaperTrades"
import WatchedSetups from "./components/WatchedSetups"

function useIndexes() {
  return useQuery({ queryKey: ["trading", "universe"], queryFn: () => api.get("/api/trading/universe", { limit: 1 }), staleTime: 3600_000 })
}

function LiveRanking({ index }) {
  const navigate = useNavigate()
  const [force, setForce] = useState(0)
  const q = useQuery({
    queryKey: ["live-scan", index, force],
    queryFn: () => api.get("/api/trading/live-scan", { index, top: 25, force: force ? true : undefined }),
    refetchInterval: (query) => (query.state.data?.market?.state === "OPEN" ? 60_000 : false),
  })
  if (q.isLoading) return <LoadingBlock rows={5} />
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />
  const d = q.data
  return (
    <>
      <div className="mb-3 flex flex-wrap items-center gap-2 text-xs text-muted">
        <span>{d.symbols_with_data}/{d.symbols_scanned} stocks · as of {dateTime(d.as_of)}</span>
        <Badge tone="up">{d.strong_count} strong</Badge><Badge tone="down">{d.weak_count} weak</Badge>
        {d.data_status !== "complete" && <Badge tone="warn">data {d.data_status}</Badge>}
        <Button size="sm" variant="ghost" icon={RefreshCw} className="ml-auto" loading={q.isFetching} onClick={() => setForce((n) => n + 1)}>Rescan</Button>
      </div>
      <Table rows={d.top} rowKey={(r) => r.symbol} onRowClick={(r) => navigate(`/trade/planner?symbol=${r.symbol}`)}
        empty={<EmptyState title="No data" body="Live data is unavailable right now." />}
        columns={[
          { key: "symbol", label: "Stock", render: (r) => <div><span className="font-mono font-semibold text-white">{r.symbol}</span><span className="block max-w-[180px] truncate text-xs text-muted">{r.name}</span></div> },
          { key: "signal", label: "Signal", render: (r) => <Badge tone={SIGNAL_TONE[r.signal]}>{r.signal}</Badge> },
          { key: "score", label: "Score", align: "right" },
          { key: "price", label: "Price", align: "right", render: (r) => inr(r.price) },
          { key: "change_percent", label: "Day", align: "right", render: (r) => <Change value={r.change_percent} /> },
          { key: "vwap", label: "VWAP", align: "right", render: (r) => inr(r.vwap) },
          { key: "orh", label: "OR high", align: "right", render: (r) => inr(r.opening_range_high) },
          { key: "volume_ratio", label: "Vol ×", align: "right", render: (r) => num(r.volume_ratio) },
          { key: "reasons", label: "Why", render: (r) => <span className="text-xs text-muted">{(r.reasons || []).slice(0, 2).join(" · ")}</span> },
        ]} />
      <p className="mt-3 text-xs text-muted">{d.disclaimer}</p>
    </>
  )
}

function OrbScan({ index }) {
  const navigate = useNavigate()
  const [run, setRun] = useState(0)
  const q = useQuery({ queryKey: ["orb-scan", index, run], queryFn: () => api.get("/api/trading/scan", { strategy: "orb", index }), enabled: run > 0, staleTime: 60_000 })
  if (!run) return <EmptyState title="Opening-range breakout scan" body="Finds stocks whose completed 5-minute bar closed above the opening range, inside the entry window."
    action={<Button variant="primary" onClick={() => setRun(1)}>Run ORB scan</Button>} />
  if (q.isLoading) return <LoadingBlock rows={5} />
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />
  const d = q.data
  if (d.refused) return <Notice tone="warn">{d.reason}</Notice>
  const rows = [...d.matches, ...d.watching]
  return (
    <>
      <div className="mb-3 flex flex-wrap items-center gap-2 text-xs text-muted">
        <span>{d.symbols_scanned} scanned · {d.stage1_candidates} stage-1 candidates · {d.matches.length} triggered</span>
        {d.partial && <Badge tone="warn">partial: {d.incomplete_charts} incomplete charts skipped</Badge>}
        <Button size="sm" variant="ghost" icon={RefreshCw} className="ml-auto" loading={q.isFetching} onClick={() => setRun((n) => n + 1)}>Rescan</Button>
      </div>
      <Table rows={rows} rowKey={(r) => r.symbol} onRowClick={(r) => navigate(`/trade/planner?symbol=${r.symbol}`)}
        empty={<EmptyState title="No breakouts yet" body="No stock has closed a completed bar above its opening range." />}
        columns={[
          { key: "symbol", label: "Stock", render: (r) => <span className="font-mono font-semibold text-white">{r.symbol}</span> },
          { key: "status", label: "State", render: (r) => <Badge tone={SETUP_STATUS_TONE[r.status]}>{r.status}</Badge> },
          { key: "entry", label: "Entry", align: "right", render: (r) => inr(r.entry_price ?? r.current_price) },
          { key: "stop", label: "Stop", align: "right", render: (r) => inr(r.stop_price) },
          { key: "target", label: "Target", align: "right", render: (r) => inr(r.target_price) },
          { key: "vol", label: "Vol ×", align: "right", render: (r) => num(r.volume_x) },
          { key: "msg", label: "", render: (r) => <span className="text-xs text-muted">{r.plan_error || ""}</span> },
        ]} />
    </>
  )
}

function DailyScan({ index }) {
  const navigate = useNavigate()
  const q = useQuery({ queryKey: ["daily-scan", index], queryFn: () => api.get("/api/trading/scan", { strategy: "daily", index }), staleTime: 15 * 60_000 })
  if (q.isLoading) return <LoadingBlock rows={5} />
  if (q.isError) return <ErrorState error={q.error} onRetry={() => q.refetch()} />
  const d = q.data
  return (
    <>
      <p className="mb-3 text-xs text-muted">{d.symbols_scanned} scanned · {d.illiquid_skipped} skipped as illiquid (under ₹{d.filters.min_price} or ₹{d.filters.min_traded_value_cr} Cr/day traded) · {d.matches.length} setups</p>
      <Table rows={d.matches} rowKey={(r) => r.symbol} onRowClick={(r) => navigate(`/stock/${r.symbol}`)}
        empty={<EmptyState title="No daily setups" body="Nothing matched the breakout, bull-flag, MA20 reclaim or oversold rules on the last close." />}
        columns={[
          { key: "symbol", label: "Stock", render: (r) => <div><span className="font-mono font-semibold text-white">{r.symbol}</span><span className="block max-w-[180px] truncate text-xs text-muted">{r.name}</span></div> },
          { key: "labels", label: "Setups", render: (r) => <div className="flex flex-wrap gap-1">{r.labels.map((l) => <Badge key={l} tone="info">{l}</Badge>)}</div> },
          { key: "close", label: "Close", align: "right", render: (r) => inr(r.close) },
          { key: "change_pct", label: "Day", align: "right", render: (r) => <Change value={r.change_pct} /> },
          { key: "rsi", label: "RSI", align: "right", render: (r) => num(r.rsi14 ?? r.numbers?.rsi14, 1) },
          { key: "avg_traded_value_cr", label: "Avg ₹ Cr/day", align: "right", render: (r) => num(r.avg_traded_value_cr, 1) },
        ]} />
    </>
  )
}

export default function Scanner() {
  const [tab, setTab] = useState("live")
  const [index, setIndex] = useState("NIFTY 200")
  const indexes = useIndexes()
  return (
    <>
      <PageHeader eyebrow="Trade" title="Scanner" subtitle="Find today's candidates. Click a row to plan it: stop, target, size, risk check and time-machine replay." />
      <SessionBanner />
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <Tabs value={tab} onChange={setTab} tabs={[
          { value: "live", label: "Live ranking" }, { value: "orb", label: "ORB breakouts" }, { value: "daily", label: "Daily setups" }]} />
        <Select className="ml-auto w-auto" value={index} onChange={(e) => setIndex(e.target.value)}
          options={indexes.data?.indexes || ["NIFTY 200"]} />
      </div>
      <Card className="mb-6">
        {tab === "live" && <LiveRanking index={index} />}
        {tab === "orb" && <OrbScan index={index} />}
        {tab === "daily" && <DailyScan index={index} />}
      </Card>
      <div className="space-y-6">
        <PaperTrades />
        <WatchedSetups />
      </div>
    </>
  )
}
