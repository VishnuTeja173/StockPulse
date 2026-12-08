import { useState } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Database, Play, PlugZap, Server, Users, Workflow } from "lucide-react"
import { api } from "../../lib/api"
import { useAuth } from "../../lib/authContext"
import { dateTime } from "../../lib/format"
import { Badge, Button, Card, CardHeader, ErrorState, Input, KeyValue, LoadingBlock, Modal, Notice, PageHeader, Table, Tabs } from "../../ui"

const Json = ({ value }) => (
  <pre className="max-h-[420px] overflow-auto rounded-xl bg-surface p-3 font-mono text-xs text-gray-300">{JSON.stringify(value, null, 2)}</pre>
)

const CALENDAR_TONE = { official: "up", tentative: "warn", missing: "down" }
function CalendarBadge({ status, verified }) {
  const value = status || (verified ? "official" : "missing")
  return <Badge tone={CALENDAR_TONE[value] || "neutral"}>{value}</Badge>
}

function Status() {
  const q = useQuery({ queryKey: ["admin", "status"], queryFn: () => api.get("/api/v1/admin/status"), refetchInterval: 60_000 })
  if (q.isLoading) return <LoadingBlock rows={2} />
  if (q.isError) return <ErrorState error={q.error} />
  const s = q.data
  const flag = (on) => <Badge tone={on ? "up" : "neutral"}>{on ? "on" : "off"}</Badge>
  return (
    <Card>
      <CardHeader icon={Server} title="System" />
      <KeyValue cols={3} items={[
        ["Environment", s.environment], ["Database", s.database], ["Scheduler", flag(s.scheduler_enabled)],
        ["Gemini AI", flag(s.gemini_configured)], ["Web Push", flag(s.push_configured)], ["NSE", s.market.state],
        ["Users", s.counts.users], ["IPO companies", s.counts.ipo_companies], ["Open paper trades", s.counts.open_paper_trades],
        ["Active alerts", s.counts.active_alerts], ["NSE calendar", <CalendarBadge key="cal" status={s.market.calendar_status} verified={s.market.calendar_verified} />],
      ]} />
    </Card>
  )
}

function Jobs() {
  const qc = useQueryClient()
  const q = useQuery({ queryKey: ["admin", "jobs"], queryFn: () => api.get("/api/v1/admin/jobs"), refetchInterval: 30_000 })
  const [runsFor, setRunsFor] = useState(null)
  const runs = useQuery({ queryKey: ["admin", "runs", runsFor], queryFn: () => api.get(`/api/v1/admin/jobs/${runsFor}/runs`), enabled: Boolean(runsFor) })
  const run = useMutation({ mutationFn: (name) => api.post(`/api/v1/admin/jobs/${name}/run`), onSuccess: () => qc.invalidateQueries({ queryKey: ["admin"] }) })
  return (
    <Card>
      <CardHeader icon={Workflow} title="Background jobs" subtitle="Frequent jobs only record runs that did something or failed." />
      {run.data && <Notice tone={run.data.status === "OK" ? "up" : "down"} className="mb-3 text-xs">{run.data.name}: {run.data.status} {run.data.message}</Notice>}
      {q.isLoading ? <LoadingBlock /> : q.isError ? <ErrorState error={q.error} /> : (
        <Table rows={q.data.jobs} rowKey={(j) => j.id} columns={[
          { key: "id", label: "Job", render: (j) => <div><span className="font-mono text-white">{j.id}</span><span className="block text-xs text-muted">{j.description}</span></div> },
          { key: "next", label: "Next run", render: (j) => <span className="text-xs">{j.next_run ? dateTime(j.next_run) : "—"}</span> },
          { key: "last", label: "Last run", render: (j) => j.last_run
            ? <button className="text-left" onClick={() => setRunsFor(j.id)}><Badge tone={j.last_run.status === "OK" ? "up" : "down"}>{j.last_run.status}</Badge> <span className="text-xs text-muted">{dateTime(j.last_run.started_at)}</span></button>
            : <span className="text-xs text-muted">never</span> },
          { key: "run", label: "", render: (j) => <Button size="sm" icon={Play} loading={run.isPending && run.variables === j.id} onClick={() => run.mutate(j.id)}>Run now</Button> },
        ]} />
      )}
      <Modal open={Boolean(runsFor)} onClose={() => setRunsFor(null)} title={`Runs · ${runsFor}`} wide>
        {runs.isLoading ? <LoadingBlock /> : runs.data && (
          <Table rows={runs.data.runs} rowKey={(r) => r.started_at} dense columns={[
            { key: "started_at", label: "Started", render: (r) => dateTime(r.started_at, { second: "2-digit" }) },
            { key: "status", label: "Status", render: (r) => <Badge tone={r.status === "OK" ? "up" : "down"}>{r.status}</Badge> },
            { key: "message", label: "Result", render: (r) => <span className="block max-w-[520px] whitespace-normal break-words font-mono text-[11px] text-gray-300">{r.message}</span> },
          ]} />
        )}
      </Modal>
    </Card>
  )
}

function IpoData() {
  const qc = useQueryClient()
  const [result, setResult] = useState(null)
  const action = useMutation({
    mutationFn: ({ path }) => api.post(path),
    onSuccess: (data, vars) => { setResult({ label: vars.label, data }); qc.invalidateQueries({ queryKey: ["ipo"] }) },
  })
  const summary = useQuery({ queryKey: ["admin", "dataset-summary"], queryFn: () => api.get("/api/ipo/dataset/summary") })
  const config = useQuery({ queryKey: ["admin", "scoring-config"], queryFn: () => api.get("/api/ipo/scoring/config") })
  const [record, setRecord] = useState("")
  const lookup = useMutation({ mutationFn: () => api.get(`/api/ipo/dataset/companies/${encodeURIComponent(record)}`) })
  const ACTIONS = [
    { label: "Sync universe", path: "/api/ipo/sync-universe", hint: "Dataset CSV + curated SME and upcoming issues" },
    { label: "Sync live IPOs", path: "/api/ipo/sync-live", hint: "NSE + InvestorGain feeds, then refresh Buy %" },
    { label: "Analyze active slate", path: "/api/ipo/analyze-active", hint: "Live price, technicals and Buy % for recent IPOs" },
    { label: "Train dataset features", path: "/api/ipo/dataset/train", hint: "Recompute model features into data/ipo_dataset/derived" },
  ]
  return (
    <div className="space-y-4">
      <Card>
        <CardHeader icon={Database} title="IPO data pipeline" />
        <div className="grid gap-3 sm:grid-cols-2">
          {ACTIONS.map((a) => (
            <div key={a.path} className="flex items-center justify-between gap-3 rounded-xl border border-border bg-surface p-3">
              <div><p className="text-sm text-white">{a.label}</p><p className="text-xs text-muted">{a.hint}</p></div>
              <Button size="sm" loading={action.isPending && action.variables?.path === a.path} onClick={() => action.mutate(a)}>Run</Button>
            </div>
          ))}
        </div>
        {action.isError && <Notice tone="down" className="mt-3">{action.error.message}</Notice>}
        {result && <div className="mt-3"><p className="mb-1 text-xs text-muted">{result.label}</p><Json value={result.data} /></div>}
      </Card>
      <Card>
        <CardHeader title="Training dataset" subtitle="2024–2026 evidence-first research dataset (v5)." />
        {summary.isLoading ? <LoadingBlock rows={1} /> : summary.isError ? <ErrorState error={summary.error} /> : <Json value={summary.data} />}
        <div className="mt-4 flex flex-wrap gap-2">
          <Input className="max-w-xs" placeholder="Record id (IPO2024_026) or company name" value={record} onChange={(e) => setRecord(e.target.value)} />
          <Button disabled={!record} loading={lookup.isPending} onClick={() => lookup.mutate()}>Assess</Button>
        </div>
        {lookup.isError && <Notice tone="down" className="mt-3">{lookup.error.message}</Notice>}
        {lookup.data && <div className="mt-3"><Json value={lookup.data} /></div>}
      </Card>
      <Card>
        <CardHeader title="Scoring configuration" subtitle="Active Engine A weights and thresholds (config/scoring.yaml)." />
        {config.isLoading ? <LoadingBlock rows={1} /> : config.isError ? <ErrorState error={config.error} /> : <Json value={config.data} />}
      </Card>
    </div>
  )
}

function UsersPanel() {
  const { user: me } = useAuth()
  const qc = useQueryClient()
  const q = useQuery({ queryKey: ["admin", "users"], queryFn: () => api.get("/api/v1/admin/users") })
  const setRole = useMutation({
    mutationFn: ({ id, role }) => api.patch(`/api/v1/admin/users/${id}/role`, { role }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["admin", "users"] }),
  })
  return (
    <Card>
      <CardHeader icon={Users} title="Users" />
      {setRole.isError && <Notice tone="down" className="mb-3">{setRole.error.message}</Notice>}
      {q.isLoading ? <LoadingBlock /> : q.isError ? <ErrorState error={q.error} /> : (
        <Table rows={q.data.users} rowKey={(u) => u.id} columns={[
          { key: "email", label: "Email", render: (u) => <div><span className="text-white">{u.email}</span>{u.display_name && <span className="block text-xs text-muted">{u.display_name}</span>}</div> },
          { key: "role", label: "Role", render: (u) => <Badge tone={u.role === "admin" ? "info" : "neutral"}>{u.role}</Badge> },
          { key: "created_at", label: "Joined", render: (u) => <span className="text-xs">{dateTime(u.created_at)}</span> },
          { key: "last_login_at", label: "Last login", render: (u) => <span className="text-xs">{dateTime(u.last_login_at)}</span> },
          { key: "x", label: "", render: (u) => u.id !== me?.id && (
            <Button size="sm" onClick={() => setRole.mutate({ id: u.id, role: u.role === "admin" ? "user" : "admin" })}>
              {u.role === "admin" ? "Make user" : "Make admin"}</Button>) },
        ]} />
      )}
    </Card>
  )
}

function DevTools() {
  const q = useQuery({ queryKey: ["admin", "cdp"], queryFn: () => api.get("/api/v1/admin/tradingview/cdp-status") })
  return (
    <Card>
      <CardHeader icon={PlugZap} title="TradingView Desktop (development)" subtitle="Detects a local TradingView Desktop exposing Chrome DevTools on port 9222. Disabled in production." />
      {q.isLoading ? <LoadingBlock rows={1} /> : q.data && <Json value={q.data} />}
    </Card>
  )
}

export default function Admin() {
  const [tab, setTab] = useState("system")
  return (
    <>
      <PageHeader eyebrow="Admin" title="Admin console" subtitle="Jobs, data pipelines, model tooling and users." />
      <Tabs className="mb-4 w-fit" value={tab} onChange={setTab} tabs={[
        { value: "system", label: "System & jobs" }, { value: "ipo", label: "IPO data" }, { value: "users", label: "Users" }, { value: "dev", label: "Dev tools" }]} />
      {tab === "system" && <div className="space-y-4"><Status /><Jobs /></div>}
      {tab === "ipo" && <IpoData />}
      {tab === "users" && <UsersPanel />}
      {tab === "dev" && <DevTools />}
    </>
  )
}
