const inrFmt = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 2 })
const inr0 = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 })
const numFmt = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 2 })

const isNum = (v) => v !== null && v !== undefined && v !== "" && !Number.isNaN(Number(v))

export const inr = (v, { whole = false } = {}) => (isNum(v) ? (whole ? inr0 : inrFmt).format(Number(v)) : "—")
export const num = (v, digits = 2) =>
  isNum(v) ? Number(v).toLocaleString("en-IN", { maximumFractionDigits: digits }) : "—"
export const int = (v) => (isNum(v) ? Math.round(Number(v)).toLocaleString("en-IN") : "—")
export const pct = (v, { sign = true, digits = 2 } = {}) =>
  isNum(v) ? `${sign && Number(v) > 0 ? "+" : ""}${Number(v).toFixed(digits)}%` : "—"
export const ratio = (v, digits = 1) => (isNum(v) ? `${(Number(v) * 100).toFixed(digits)}%` : "—")
export const crore = (v) => (isNum(v) ? `₹${numFmt.format(Number(v))} Cr` : "—")
export const signed = (v) => (isNum(v) ? `${Number(v) > 0 ? "+" : ""}${inrFmt.format(Number(v))}` : "—")
export const tone = (v) => (!isNum(v) || Number(v) === 0 ? "neutral" : Number(v) > 0 ? "up" : "down")

export function dateTime(iso, opts = {}) {
  if (!iso) return "—"
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return String(iso)
  return d.toLocaleString("en-IN", { timeZone: "Asia/Kolkata", day: "2-digit", month: "short", hour: "2-digit",
    minute: "2-digit", ...opts })
}

export function date(iso) {
  if (!iso) return "—"
  const d = new Date(iso.length === 10 ? `${iso}T00:00:00+05:30` : iso)
  if (Number.isNaN(d.getTime())) return String(iso)
  return d.toLocaleDateString("en-IN", { timeZone: "Asia/Kolkata", day: "2-digit", month: "short", year: "numeric" })
}

export function timeAgo(iso) {
  if (!iso) return ""
  const secs = Math.round((Date.now() - new Date(iso).getTime()) / 1000)
  if (secs < 60) return "just now"
  if (secs < 3600) return `${Math.floor(secs / 60)}m ago`
  if (secs < 86400) return `${Math.floor(secs / 3600)}h ago`
  return `${Math.floor(secs / 86400)}d ago`
}
