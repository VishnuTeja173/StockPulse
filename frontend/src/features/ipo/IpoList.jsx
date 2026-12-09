import { useEffect, useState } from "react"
import { Link, useNavigate } from "react-router-dom"
import { useQuery } from "@tanstack/react-query"
import { Building2, Rocket } from "lucide-react"
import { api } from "../../lib/api"
import { crore, date, inr, num, pct } from "../../lib/format"
import { Button, Card, EmptyState, ErrorState, Input, LoadingBlock, PageHeader, Select, Stat, Table, Tabs } from "../../ui"
import { BuyPct, PhaseBadge, StatusBadge } from "./ipoUi"
import IpoOutlook from "./IpoOutlook"

export default function IpoList() {
  const navigate = useNavigate()
  const [phase, setPhase] = useState("all")
  const [segment, setSegment] = useState("all")
  const [search, setSearch] = useState("")
  const [debounced, setDebounced] = useState("")
  const [sort, setSort] = useState("listing_date:desc")
  useEffect(() => { const t = setTimeout(() => setDebounced(search), 300); return () => clearTimeout(t) }, [search])
  const [sortBy, order] = sort.split(":")

  const list = useQuery({
    queryKey: ["ipo", "list", { phase, segment, debounced, sortBy, order }],
    queryFn: () => api.get("/api/ipo/companies", { phase, segment, search: debounced || undefined, sort_by: sortBy, order }),
    placeholderData: (prev) => prev,
  })
  const c = list.data?.counts

  return (
    <>
      <PageHeader eyebrow="Research" title="IPO research"
        subtitle="Mainboard and SME issues with fundamentals scoring (Engine A), Buy % for subscribing or buying after listing, and news sentiment."
        actions={<Link to="/ipo/momentum"><Button icon={Rocket}>Listing momentum</Button></Link>} />
      <IpoOutlook />
      {c && (
        <div className="mb-6 grid grid-cols-2 gap-3 md:grid-cols-5">
          <Stat label="Tracked" value={c.total} />
          <Stat label="Open now" value={c.running} tone={c.running ? "up" : undefined} />
          <Stat label="Upcoming" value={c.upcoming} />
          <Stat label="Mainboard" value={c.mainboard} />
          <Stat label="SME" value={c.sme} />
        </div>
      )}
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <Tabs value={phase} onChange={setPhase} tabs={[
          { value: "all", label: "All" }, { value: "OPEN", label: "Open" }, { value: "UPCOMING", label: "Upcoming" },
          { value: "LISTING_TODAY", label: "Listing today" }, { value: "LISTED", label: "Listed" }]} />
        <Select className="w-auto" value={segment} onChange={(e) => setSegment(e.target.value)} options={[
          { value: "all", label: "All segments" }, { value: "Mainboard", label: "Mainboard" }, { value: "SME", label: "SME" }]} />
        <Select className="w-auto" value={sort} onChange={(e) => setSort(e.target.value)} options={[
          { value: "listing_date:desc", label: "Newest first" }, { value: "listing_date:asc", label: "Oldest first" },
          { value: "company_name:asc", label: "Name A–Z" }, { value: "market_cap:desc", label: "Largest" }]} />
        <Input className="max-w-xs" placeholder="Search name, sector…" value={search} onChange={(e) => setSearch(e.target.value)} />
      </div>
      {list.isLoading && <LoadingBlock rows={6} />}
      {list.isError && <ErrorState error={list.error} onRetry={() => list.refetch()} />}
      {list.data && (
        <Card padded={false} className="p-2">
          <Table rows={list.data.companies} rowKey={(r) => r.id} onRowClick={(r) => navigate(`/ipo/${r.id}`)}
            empty={<EmptyState icon={Building2} title="No IPOs match" body="Try another phase or clear the search." />}
            columns={[
              { key: "company_name", label: "Company", render: (r) => (
                <div className="max-w-[260px]"><span className="block truncate font-medium text-white">{r.company_name}</span>
                  <span className="text-xs text-muted">{r.segment} · {r.sector || "—"}</span></div>) },
              { key: "phase", label: "Phase", render: (r) => <PhaseBadge phase={r.ipo_phase} /> },
              { key: "dates", label: "Listing", render: (r) => <span className="text-xs">{date(r.listing_date || r.ipo_summary?.issue_open_date)}</span> },
              { key: "price", label: "Issue price", align: "right", render: (r) => inr(r.ipo_summary?.issue_price || r.ipo_summary?.price_band_high) },
              { key: "size", label: "Size", align: "right", render: (r) => crore(r.ipo_summary?.issue_size_cr) },
              { key: "sub", label: "Subs.", align: "right", render: (r) => (r.ipo_summary?.subscription_total ? `${num(r.ipo_summary.subscription_total, 1)}×` : "—") },
              { key: "gain", label: "Listing gain", align: "right", render: (r) => pct(r.ipo_summary?.listing_gain_loss_pct) },
              { key: "score", label: "Score", align: "right", render: (r) => num(r.score?.final_research_score, 0) },
              { key: "status", label: "Research", render: (r) => <StatusBadge status={r.score?.status} /> },
              { key: "buy", label: "Buy %", align: "right", render: (r) => <BuyPct value={r.buy_analysis?.buy_percentage} live={r.buy_analysis?.is_live_refreshed} /> },
            ]} />
        </Card>
      )}
    </>
  )
}
