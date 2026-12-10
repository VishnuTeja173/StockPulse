import { lazy, Suspense } from "react"
import { BrowserRouter, Navigate, Route, Routes, useLocation, useParams } from "react-router-dom"
import AppShell from "./components/AppShell"
import { AuthProvider } from "./lib/auth"
import { useAuth } from "./lib/authContext"
import { LoadingBlock } from "./ui"
import Login from "./features/auth/Login"
import Register from "./features/auth/Register"
import NotFound from "./features/NotFound"

const Dashboard = lazy(() => import("./features/home/Dashboard"))
const Portfolio = lazy(() => import("./features/invest/Portfolio"))
const Watchlist = lazy(() => import("./features/invest/Watchlist"))
const Alerts = lazy(() => import("./features/invest/Alerts"))
const Scanner = lazy(() => import("./features/trade/Scanner"))
const Planner = lazy(() => import("./features/trade/Planner"))
const TimeMachine = lazy(() => import("./features/trade/TimeMachine"))
const Journal = lazy(() => import("./features/trade/Journal"))
const Agent = lazy(() => import("./features/trade/Agent"))
const Practice = lazy(() => import("./features/trade/Practice"))
const ResearchHome = lazy(() => import("./features/research/ResearchHome"))
const StockDetail = lazy(() => import("./features/research/StockDetail"))
const Screener = lazy(() => import("./features/research/Screener"))
const IpoList = lazy(() => import("./features/ipo/IpoList"))
const IpoDetail = lazy(() => import("./features/ipo/IpoDetail"))
const IpoMomentum = lazy(() => import("./features/ipo/IpoMomentum"))
const Notifications = lazy(() => import("./features/notifications/Notifications"))
const Settings = lazy(() => import("./features/settings/Settings"))
const Admin = lazy(() => import("./features/admin/Admin"))

function RequireAuth({ children, admin }) {
  const { user, loading } = useAuth()
  const location = useLocation()
  if (loading) return <div className="p-8"><LoadingBlock /></div>
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />
  if (admin && !user.is_admin) return <Navigate to="/" replace />
  return children
}

function PublicOnly({ children }) {
  const { user, loading } = useAuth()
  const location = useLocation()
  if (loading) return null
  return user ? <Navigate to={location.state?.from || "/"} replace /> : children
}

function LegacyStockRedirect() {
  const { symbol } = useParams()
  return <Navigate to={symbol ? `/stock/${symbol.replace(/^(NSE|BSE):/, "")}` : "/research"} replace />
}

const page = (el) => <Suspense fallback={<LoadingBlock rows={4} />}>{el}</Suspense>

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<PublicOnly><Login /></PublicOnly>} />
          <Route path="/register" element={<PublicOnly><Register /></PublicOnly>} />
          <Route element={<RequireAuth><AppShell /></RequireAuth>}>
            <Route index element={page(<Dashboard />)} />
            <Route path="portfolio" element={page(<Portfolio />)} />
            <Route path="watchlist" element={page(<Watchlist />)} />
            <Route path="alerts" element={page(<Alerts />)} />
            <Route path="trade" element={page(<Scanner />)} />
            <Route path="trade/planner" element={page(<Planner />)} />
            <Route path="trade/timemachine" element={page(<TimeMachine />)} />
            <Route path="trade/journal" element={page(<Journal />)} />
            <Route path="trade/agent" element={page(<Agent />)} />
            <Route path="practice" element={page(<Practice />)} />
            <Route path="research" element={page(<ResearchHome />)} />
            <Route path="research/screener" element={page(<Screener />)} />
            <Route path="stock/:symbol" element={page(<StockDetail />)} />
            <Route path="ipo" element={page(<IpoList />)} />
            <Route path="ipo/momentum" element={page(<IpoMomentum />)} />
            <Route path="ipo/:id" element={page(<IpoDetail />)} />
            <Route path="notifications" element={page(<Notifications />)} />
            <Route path="settings" element={page(<Settings />)} />
            <Route path="admin" element={<RequireAuth admin>{page(<Admin />)}</RequireAuth>} />
            {/* Old URLs */}
            <Route path="screener" element={<Navigate to="/research/screener" replace />} />
            <Route path="trading-desk" element={<Navigate to="/trade" replace />} />
            <Route path="ipo-research" element={<Navigate to="/ipo" replace />} />
            <Route path="tradingview" element={<LegacyStockRedirect />} />
            <Route path="tradingview/:symbol" element={<LegacyStockRedirect />} />
            <Route path="*" element={<NotFound />} />
          </Route>
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  )
}
