import { createElement, useState } from "react"
import { Link, NavLink, Outlet } from "react-router-dom"
import {
  Activity, BarChart2, Bell, Bot, Briefcase, Building2, CandlestickChart, Eye, FlaskConical, Home, LogOut, Menu,
  NotebookPen, Radar, Rocket, Settings, Shield, TrendingUp, Wallet, X,
} from "lucide-react"
import { useAuth } from "../lib/authContext"
import { cx } from "../lib/cx"
import MarketStatusPill from "./MarketStatusPill"
import NotificationBell from "./NotificationBell"
import SymbolSearch from "./SymbolSearch"

const NAV = [
  { group: "Home", items: [{ to: "/", label: "Dashboard", icon: Home, end: true }] },
  {
    group: "Invest", items: [
      { to: "/portfolio", label: "Portfolio", icon: Briefcase },
      { to: "/watchlist", label: "Watchlist", icon: Eye },
      { to: "/alerts", label: "Alerts", icon: Bell },
    ],
  },
  {
    group: "Trade", items: [
      { to: "/practice", label: "Practice account", icon: Wallet },
      { to: "/trade/agent", label: "AI Agent", icon: Bot },
      { to: "/trade", label: "Scanner", icon: Radar, end: true },
      { to: "/trade/planner", label: "Planner", icon: CandlestickChart },
      { to: "/trade/timemachine", label: "Time Machine", icon: FlaskConical },
      { to: "/trade/journal", label: "Journal", icon: NotebookPen },
    ],
  },
  {
    group: "Research", items: [
      { to: "/research", label: "Stocks", icon: TrendingUp, end: true },
      { to: "/research/screener", label: "Screener", icon: Activity },
      { to: "/ipo", label: "IPOs", icon: Building2, end: true },
      { to: "/ipo/momentum", label: "IPO Momentum", icon: Rocket },
    ],
  },
]

function NavItems({ onNavigate, isAdmin }) {
  const groups = isAdmin
    ? [...NAV, { group: "Admin", items: [{ to: "/admin", label: "Admin", icon: Shield }] }]
    : NAV
  return (
    <nav className="space-y-5">
      {groups.map(({ group, items }) => (
        <div key={group}>
          <p className="mb-1.5 px-3 text-[10px] font-semibold uppercase tracking-[0.14em] text-muted/80">{group}</p>
          <ul className="space-y-0.5">
            {items.map(({ to, label, icon, end }) => (
              <li key={to}>
                <NavLink to={to} end={end} onClick={onNavigate}
                  className={({ isActive }) => cx("flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm transition-colors",
                    isActive ? "bg-accent/10 font-medium text-accent" : "text-gray-400 hover:bg-white/5 hover:text-white")}>
                  {createElement(icon, { size: 16 })}
                  {label}
                </NavLink>
              </li>
            ))}
          </ul>
        </div>
      ))}
    </nav>
  )
}

function Brand() {
  return (
    <Link to="/" className="flex items-center gap-2">
      <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-accent to-info">
        <BarChart2 size={16} className="text-night" />
      </span>
      <span className="gradient-text font-display text-lg font-bold">StockPulse</span>
    </Link>
  )
}

function UserFooter({ onNavigate }) {
  const { user, logout } = useAuth()
  return (
    <div className="border-t border-border pt-3">
      <NavLink to="/settings" onClick={onNavigate}
        className={({ isActive }) => cx("flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm",
          isActive ? "bg-accent/10 text-accent" : "text-gray-400 hover:bg-white/5 hover:text-white")}>
        <Settings size={16} /> Settings
      </NavLink>
      <button onClick={logout}
        className="flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-sm text-gray-400 hover:bg-down/10 hover:text-down">
        <LogOut size={16} /> Log out
      </button>
      <p className="truncate px-3 pt-2 text-xs text-muted" title={user?.email}>{user?.display_name || user?.email}</p>
    </div>
  )
}

export default function AppShell() {
  const { user } = useAuth()
  const [drawer, setDrawer] = useState(false)

  const sidebar = (onNavigate) => (
    <div className="flex h-full flex-col gap-6 px-3 py-5">
      <div className="px-2"><Brand /></div>
      <div className="flex-1 overflow-y-auto"><NavItems onNavigate={onNavigate} isAdmin={user?.is_admin} /></div>
      <UserFooter onNavigate={onNavigate} />
    </div>
  )

  return (
    <div className="min-h-screen bg-night">
      <aside className="fixed inset-y-0 left-0 z-40 hidden w-60 border-r border-border bg-surface lg:block">
        {sidebar()}
      </aside>

      {drawer && (
        <div className="fixed inset-0 z-50 lg:hidden">
          <div className="absolute inset-0 bg-black/60" onClick={() => setDrawer(false)} />
          <aside className="absolute inset-y-0 left-0 w-72 border-r border-border bg-surface">
            <button onClick={() => setDrawer(false)} aria-label="Close menu"
              className="absolute right-3 top-5 rounded-lg p-1 text-muted hover:text-white"><X size={18} /></button>
            {sidebar(() => setDrawer(false))}
          </aside>
        </div>
      )}

      <div className="lg:pl-60">
        <header className="sticky top-0 z-30 flex items-center gap-3 border-b border-border bg-night/90 px-4 py-3 backdrop-blur sm:px-6">
          <button onClick={() => setDrawer(true)} aria-label="Open menu"
            className="rounded-lg p-2 text-muted hover:bg-white/5 hover:text-white lg:hidden"><Menu size={18} /></button>
          <div className="lg:hidden"><Brand /></div>
          <SymbolSearch className="ml-auto w-full max-w-sm lg:ml-0" />
          <div className="ml-auto flex items-center gap-2">
            <MarketStatusPill />
            <NotificationBell />
          </div>
        </header>
        <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6">
          <Outlet />
        </main>
        <footer className="mx-auto max-w-7xl px-4 pb-8 text-xs text-muted sm:px-6">
          Research and paper trading only. Market data from Yahoo Finance may be delayed; nothing here is investment advice.
        </footer>
      </div>
    </div>
  )
}
