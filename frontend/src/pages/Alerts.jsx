import { useCallback, useEffect, useState } from "react"
import { Bell, Plus, Trash2, BellOff } from "lucide-react"
import { usePortfolio } from "../context/PortfolioContext"
import { useAuth } from "../context/AuthContext"

const apiBase = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000"

const ALERT_TYPES = [
  { value: "price_above", label: "Price goes above ₹" },
  { value: "price_below", label: "Price drops below ₹" },
  { value: "pnl_percent", label: "P&L crosses %" },
]

export default function Alerts() {
  const { portfolio } = usePortfolio()
  const { token } = useAuth()
  const [alerts, setAlerts] = useState([])
  const [message, setMessage] = useState("")
  const [busy, setBusy] = useState(false)
  const [form, setForm] = useState({ symbol: "", type: "price_above", value: "" })
  const [showForm, setShowForm] = useState(false)

  const refreshAlerts = useCallback(async () => {
    const res = await fetch(`${apiBase}/user/alerts`, { headers: { Authorization: `Bearer ${token}` } })
    if (!res.ok) throw new Error("Could not load alerts")
    setAlerts((await res.json()).alerts || [])
  }, [token])

  useEffect(() => { if (token) refreshAlerts().catch(err => setMessage(err.message)) }, [token])

  const handleAdd = async () => {
    if (!form.symbol || !form.value) return
    setBusy(true)
    try {
      const res = await fetch(`${apiBase}/user/alerts`, {
        method: "POST", headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
        body: JSON.stringify({ symbol: form.symbol, alert_type: form.type, target_value: Number(form.value) }),
      })
      const data = await res.json()
      if (!res.ok) throw new Error(data.detail || "Could not create alert")
      await refreshAlerts()
      setMessage("Alert saved")
      setForm({ symbol: "", type: "price_above", value: "" })
      setShowForm(false)
    } catch (err) { setMessage(err.message) }
    finally { setBusy(false) }
  }

  const toggleAlert = async (id, active) => {
    const res = await fetch(`${apiBase}/user/alerts/${id}?active=${!active}`, { method: "PATCH", headers: { Authorization: `Bearer ${token}` } })
    if (!res.ok) throw new Error("Could not update alert")
    await refreshAlerts()
  }

  const removeAlert = async (id) => {
    const res = await fetch(`${apiBase}/user/alerts/${id}`, { method: "DELETE", headers: { Authorization: `Bearer ${token}` } })
    if (!res.ok) throw new Error("Could not delete alert")
    await refreshAlerts()
  }

  const checkAlerts = useCallback(async () => {
    setBusy(true)
    try {
      const res = await fetch(`${apiBase}/user/alerts/check`, { method: "POST", headers: { Authorization: `Bearer ${token}` } })
      const data = await res.json()
      if (!res.ok) throw new Error(data.detail || "Alert check failed")
      await refreshAlerts()
      setMessage(data.triggered.length
        ? `Triggered: ${data.triggered.map(item => `${item.symbol} at ₹${item.price}`).join(", ")}`
        : `Checked ${data.checked} active alert(s); none triggered${data.errors.length ? ` (${data.errors.length} quote error(s))` : ""}.`)
    } catch (err) { setMessage(err.message) }
    finally { setBusy(false) }
  }, [token, refreshAlerts])

  useEffect(() => {
    if (!token || !alerts.some(alert => alert.active)) return undefined
    const timer = window.setInterval(() => checkAlerts(), 5 * 60 * 1000)
    return () => window.clearInterval(timer)
  }, [token, alerts, checkAlerts])

  return (
    <div className="max-w-3xl mx-auto px-4 py-8">
      <div className="flex items-center justify-between mb-8 fade-up">
        <div>
          <h1 className="font-display text-3xl font-bold text-white">
            Price <span className="gradient-text">Alerts</span>
          </h1>
          <p className="text-sm mt-1" style={{ color: "var(--muted)" }}>
            Get notified when your stocks hit your targets
          </p>
        </div>
        <div className="flex gap-2">
        <button onClick={checkAlerts} disabled={busy}
          className="px-4 py-2.5 rounded-xl text-sm font-medium disabled:opacity-50"
          style={{ background: "var(--surface)", color: "#e5e7eb", border: "1px solid var(--border)" }}>Check now</button>
        <button onClick={() => setShowForm(!showForm)}
          className="flex items-center gap-2 px-4 py-2.5 rounded-xl text-sm font-medium"
          style={{ background: "linear-gradient(135deg, #6ee7b7, #60a5fa)", color: "#000", fontWeight: 600 }}>
          <Plus size={16} /> New Alert
        </button>
        </div>
      </div>

      {message && <div className="card p-3 mb-4 text-sm text-white" role="status">{message}</div>}

      <div className="card p-4 mb-6 text-sm" style={{ color: "var(--muted)" }}>Alerts are stored in your account. Select “Check now” to evaluate live prices; triggered alerts appear here and pause automatically. Push/email delivery is not configured.</div>

      {/* Add form */}
      {showForm && (
        <div className="card p-5 mb-6 fade-up" style={{ borderColor: "rgba(110,231,183,0.3)" }}>
          <h3 className="font-display font-semibold text-white mb-4">Create Alert</h3>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3 mb-4">
            <div>
              <label className="block text-xs mb-1.5" style={{ color: "var(--muted)" }}>Stock</label>
              <select value={form.symbol} onChange={e => setForm(p => ({ ...p, symbol: e.target.value }))}
                className="w-full px-3 py-2 rounded-lg text-sm outline-none"
                style={{ background: "var(--surface)", border: "1px solid var(--border)", color: "#e5e7eb" }}>
                <option value="">Select stock</option>
                {portfolio.map(s => (
                  <option key={s.symbol} value={s.symbol}>{s.symbol}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs mb-1.5" style={{ color: "var(--muted)" }}>Alert Type</label>
              <select value={form.type} onChange={e => setForm(p => ({ ...p, type: e.target.value }))}
                className="w-full px-3 py-2 rounded-lg text-sm outline-none"
                style={{ background: "var(--surface)", border: "1px solid var(--border)", color: "#e5e7eb" }}>
                {ALERT_TYPES.map(t => <option key={t.value} value={t.value}>{t.label}</option>)}
              </select>
            </div>
            <div>
              <label className="block text-xs mb-1.5" style={{ color: "var(--muted)" }}>Target Value</label>
              <input type="number" value={form.value} onChange={e => setForm(p => ({ ...p, value: e.target.value }))}
                placeholder="e.g. 2500"
                className="w-full px-3 py-2 rounded-lg text-sm outline-none"
                style={{ background: "var(--surface)", border: "1px solid var(--border)", color: "#e5e7eb" }} />
            </div>
          </div>
          <div className="flex gap-3">
            <button onClick={handleAdd} disabled={busy}
              className="px-5 py-2 rounded-lg text-sm font-semibold"
              style={{ background: "linear-gradient(135deg, #6ee7b7, #60a5fa)", color: "#000" }}>
              Create Alert
            </button>
            <button onClick={() => setShowForm(false)}
              className="px-5 py-2 rounded-lg text-sm"
              style={{ background: "var(--surface)", color: "var(--muted)", border: "1px solid var(--border)" }}>
              Cancel
            </button>
          </div>
        </div>
      )}

      {/* Alerts list */}
      <div className="space-y-3">
        {alerts.length === 0 && (
          <div className="card p-12 text-center fade-up">
            <div className="w-12 h-12 rounded-2xl flex items-center justify-center mx-auto mb-4"
              style={{ background: "rgba(251,191,36,0.1)" }}>
              <Bell size={22} style={{ color: "#fbbf24" }} />
            </div>
            <p className="font-display font-semibold text-white mb-2">No alerts yet</p>
            <p className="text-sm" style={{ color: "var(--muted)" }}>Set price targets for your stocks</p>
          </div>
        )}

        {alerts.map((alert, i) => {
          const type = ALERT_TYPES.find(t => t.value === alert.type)
          return (
            <div key={alert.id} className="card p-4 flex items-center gap-4 fade-up"
              style={{ animationDelay: `${i * 0.05}s`, opacity: alert.active ? 1 : 0.5 }}>
              <div className="w-9 h-9 rounded-xl flex items-center justify-center flex-shrink-0"
                style={{ background: alert.active ? "rgba(251,191,36,0.15)" : "var(--surface)" }}>
                {alert.active ? <Bell size={16} style={{ color: "#fbbf24" }} /> : <BellOff size={16} style={{ color: "var(--muted)" }} />}
              </div>
              <div className="flex-1 min-w-0">
                <span className="font-mono font-semibold text-white text-sm">{alert.symbol}</span>
                <p className="text-xs mt-0.5" style={{ color: "var(--muted)" }}>
                  {type?.label}{alert.value}
                </p>
              </div>
              <div className="flex items-center gap-2 flex-shrink-0">
                <button onClick={() => toggleAlert(alert.id, alert.active).catch(err => setMessage(err.message))}
                  className="text-xs px-3 py-1.5 rounded-lg transition-all"
                  style={{
                    background: alert.active ? "rgba(110,231,183,0.1)" : "var(--surface)",
                    color: alert.active ? "#6ee7b7" : "var(--muted)",
                    border: `1px solid ${alert.active ? "rgba(110,231,183,0.25)" : "var(--border)"}`
                  }}>
                  {alert.active ? "Active" : alert.triggered_at ? "Triggered" : "Paused"}
                </button>
                <button onClick={() => removeAlert(alert.id).catch(err => setMessage(err.message))}
                  className="w-8 h-8 rounded-lg flex items-center justify-center transition-all hover:bg-red-500/20"
                  style={{ color: "var(--muted)" }}>
                  <Trash2 size={14} />
                </button>
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}
