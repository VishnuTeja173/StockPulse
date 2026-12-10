import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import App from "../App"
import fx from "./fixtures.json"

// URL path (+ method) -> captured backend response
const ROUTES = [
  ["GET", /\/auth\/me$/, "me"], ["GET", /\/api\/v1\/market\/status/, "status"], ["GET", /\/api\/v1\/market\/pulse/, "pulse"],
  ["GET", /\/api\/v1\/market\/search/, "search"], ["GET", /\/api\/v1\/notifications\/unread-count/, "unread"],
  ["GET", /\/api\/v1\/notifications\/push\/config/, "push_config"], ["GET", /\/api\/v1\/notifications/, "notifications"],
  ["GET", /\/api\/v1\/digest/, "digest"], ["GET", /\/user\/portfolio$/, "portfolio"], ["GET", /\/user\/watchlist\/$/, "watchlist"],
  ["POST", /\/stock\/batch/, "batch"], ["GET", /\/user\/alerts$/, "alerts"], ["GET", /\/indexes$/, "indexes"],
  ["GET", /\/stock\/chart\//, "chart"], ["GET", /\/api\/v1\/research\//, "research"],
  ["GET", /\/api\/trading\/session/, "session"], ["GET", /\/api\/trading\/universe/, "universe"],
  ["GET", /\/api\/trading\/settings/, "settings"], ["GET", /\/api\/trading\/live-scan/, "live_scan"],
  ["GET", /\/api\/trading\/scan.*strategy=daily/, "daily_scan"], ["GET", /\/api\/trading\/scan/, "orb_scan"],
  ["GET", /\/api\/trading\/analyze\//, "analyze"], ["POST", /\/api\/trading\/size/, "size"],
  ["POST", /\/api\/trading\/risk-check/, "risk"], ["POST", /\/api\/trading\/timemachine/, "timemachine"],
  ["GET", /\/api\/trading\/paper-trades/, "paper_trades"], ["GET", /\/api\/trading\/journal$/, "journal"],
  ["GET", /\/api\/trading\/watch$/, "watch"], ["GET", /\/api\/ipo\/companies\/\d+\/financials/, "ipo_fin"],
  ["GET", /\/api\/ipo\/companies\/\d+$/, "ipo_detail"], ["GET", /\/api\/ipo\/companies/, "ipo_list"],
  ["GET", /\/api\/ipo\/momentum\/active/, "ipo_momentum"], ["GET", /\/api\/ipo\/momentum\/benchmark/, "ipo_benchmark"],
  ["GET", /\/api\/v1\/admin\/status/, "admin_status"], ["GET", /\/api\/v1\/admin\/jobs$/, "admin_jobs"],
  ["GET", /\/api\/v1\/admin\/users/, "admin_users"], ["GET", /\/api\/ipo\/dataset\/summary/, "dataset_summary"],
  ["GET", /\/api\/ipo\/scoring\/config/, "scoring_config"], ["GET", /\/screener\/ma-convergence/, "screener"],
  ["GET", /\/api\/agent\/today/, "agent_today"], ["GET", /\/api\/agent\/alerts/, "agent_alerts"],
  ["GET", /\/api\/agent\/track-record/, "agent_record"], ["GET", /\/api\/practice\/account/, "practice_account"],
  ["GET", /\/api\/practice\/orders/, "practice_orders"], ["GET", /\/api\/practice\/history/, "practice_history"], ["GET", /\/api\/ipo\/outlook$/, "ipo_outlook"],
]

const unmatched = []
function mockFetch(url, init = {}) {
  const method = (init.method || "GET").toUpperCase()
  const route = ROUTES.find(([m, re]) => m === method && re.test(url))
  if (!route) unmatched.push(`${method} ${url}`)
  const body = route ? fx[route[2]] : { detail: "not mocked" }
  return Promise.resolve(new Response(JSON.stringify(body), {
    status: route ? 200 : 404, headers: { "content-type": "application/json" },
  }))
}

function renderAt(path) {
  window.history.pushState({}, "", path)
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(<QueryClientProvider client={client}><App /></QueryClientProvider>)
}

let consoleErrors
beforeEach(() => {
  localStorage.setItem("token", "test-token")
  vi.stubGlobal("fetch", vi.fn(mockFetch))
  unmatched.length = 0
  consoleErrors = []
  vi.spyOn(console, "error").mockImplementation((...args) => consoleErrors.push(args.map(String).join(" ")))
})
afterEach(() => { cleanup(); vi.restoreAllMocks(); vi.unstubAllGlobals(); localStorage.clear() })

const PAGES = [
  ["/", /Good (morning|afternoon|evening)/, "Reliance"],
  ["/portfolio", "Portfolio", "RELIANCE"],
  ["/watchlist", "Watchlist", "INFY"],
  ["/alerts", "Alerts", "Price rises above"],
  ["/trade", "Scanner", "Live ranking"],
  ["/trade/planner?symbol=RELIANCE", "Planner", "Size & risk gate"],
  ["/trade/timemachine?symbol=RELIANCE&entry=100&stop=99&target=102", "Time machine", "Run 10,000 replays"],
  ["/trade/journal", "Journal", "No closed trades yet"],
  ["/trade/agent", "AI trading agent", "Range breakout with volume, daily uptrend intact"],
  ["/practice", "Practice account", "DIXON"],
  ["/research", "Stock research", "Most traded"],
  ["/research/screener", "MA convergence screener", "Run screener"],
  ["/stock/RELIANCE", "Price chart", "Technicals"],
  ["/ipo", "IPO research", "Strong institutional demand: 134x QIB"],
  [`/ipo/${fx.ipo_detail.id}`, fx.ipo_detail.company_name, "Buy %"],
  ["/ipo/momentum", "IPO listing momentum", "Evaluated"],
  ["/notifications", "Notifications", "RELIANCE"],
  ["/settings", "Settings", "Paper-trading risk rules"],
  ["/admin", "Admin console", "Background jobs"],
  ["/does-not-exist", "Page not found", "Back to dashboard"],
]

describe("every page renders against real API payloads", () => {
  it.each(PAGES)("%s", async (path, heading, content) => {
    renderAt(path)
    await waitFor(() => expect(screen.getAllByText(heading).length).toBeGreaterThan(0), { timeout: 4000 })
    await waitFor(() => expect(screen.getAllByText(content, { exact: false }).length).toBeGreaterThan(0), { timeout: 4000 })
    expect(screen.queryByText("Something went wrong")).toBeNull()
    expect(unmatched).toEqual([])
    expect(consoleErrors.filter((e) => !e.includes("act("))).toEqual([])
  })
})

describe("agent learns from losses", () => {
  it("shows when it stands aside and what it has learned", async () => {
    renderAt("/trade/agent")
    await waitFor(() => expect(screen.getByText("Standing aside: no new trades right now")).toBeTruthy(), { timeout: 4000 })
    fireEvent.click(screen.getByText("Lessons learned"))
    await waitFor(() => expect(screen.getByText("Don't buy while NIFTY is below its VWAP")).toBeTruthy())
    expect(screen.getAllByText("Enforced").length).toBe(5)
    expect(screen.getAllByText("Watching").length).toBe(2)
  })
})

describe("screener explains each match", () => {
  it("ranks matches by verdict and shows the exit level", async () => {
    renderAt("/research/screener")
    fireEvent.click(await screen.findByText("Run screener"))
    await waitFor(() => expect(screen.getByText("GRASIM")).toBeTruthy(), { timeout: 4000 })
    expect(screen.getAllByText("Consider").length).toBeGreaterThan(0)
    fireEvent.click(screen.getAllByText("Why")[0])
    await waitFor(() => expect(screen.getByText(/If you buy: exit on a daily close below/)).toBeTruthy())
    expect(screen.getByText(/What happened after/)).toBeTruthy()
  })
})

describe("auth", () => {
  it("redirects to login without a token", async () => {
    localStorage.clear()
    renderAt("/portfolio")
    await waitFor(() => expect(screen.getByText("Welcome back")).toBeTruthy())
  })
  it("logs out on 401", async () => {
    vi.stubGlobal("fetch", vi.fn(() => Promise.resolve(new Response(JSON.stringify({ detail: "expired" }), { status: 401, headers: { "content-type": "application/json" } }))))
    renderAt("/")
    await waitFor(() => expect(screen.getByText("Welcome back")).toBeTruthy())
    expect(localStorage.getItem("token")).toBeNull()
  })
})
