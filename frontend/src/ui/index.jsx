// StockPulse UI kit: one visual language for every page (tokens live in tailwind.config.js).
import { createElement, useEffect } from "react"
import { AlertTriangle, Inbox, Loader2, RefreshCw, X } from "lucide-react"
import { cx } from "../lib/cx"


export function Card({ className, children, padded = true, ...rest }) {
  return (
    <div className={cx("rounded-2xl border border-border bg-card", padded && "p-4 sm:p-5", className)} {...rest}>
      {children}
    </div>
  )
}

export function CardHeader({ title, subtitle, actions, icon }) {
  return (
    <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
      <div className="flex items-start gap-2">
        {icon && <span className="mt-0.5 text-accent">{createElement(icon, { size: 16 })}</span>}
        <div>
          <h3 className="font-display text-base font-semibold text-white">{title}</h3>
          {subtitle && <p className="mt-0.5 text-xs text-muted">{subtitle}</p>}
        </div>
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  )
}

export function PageHeader({ title, subtitle, actions, eyebrow }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        {eyebrow && <p className="mb-1 text-xs font-medium uppercase tracking-wider text-accent">{eyebrow}</p>}
        <h1 className="font-display text-2xl font-bold text-white sm:text-3xl">{title}</h1>
        {subtitle && <p className="mt-1 max-w-2xl text-sm text-muted">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  )
}

const BUTTON = {
  primary: "bg-accent text-night hover:bg-accent/90",
  secondary: "border border-border bg-surface text-gray-200 hover:border-accent/40 hover:text-white",
  ghost: "text-muted hover:bg-white/5 hover:text-white",
  danger: "border border-down/30 bg-down/10 text-down hover:bg-down/20",
}

export function Button({ variant = "secondary", size = "md", loading, icon, children, className, disabled, ...rest }) {
  return (
    <button
      className={cx(
        "inline-flex items-center justify-center gap-2 rounded-lg font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50",
        size === "sm" ? "px-2.5 py-1.5 text-xs" : "px-3.5 py-2 text-sm",
        BUTTON[variant], className)}
      disabled={disabled || loading}
      {...rest}
    >
      {loading ? <Loader2 size={14} className="animate-spin" /> : icon && createElement(icon, { size: 14 })}
      {children}
    </button>
  )
}

const BADGE = {
  up: "border-up/25 bg-up/10 text-up",
  down: "border-down/25 bg-down/10 text-down",
  warn: "border-warn/25 bg-warn/10 text-warn",
  info: "border-info/25 bg-info/10 text-info",
  neutral: "border-border bg-surface text-gray-300",
}

export function Badge({ tone = "neutral", children, className }) {
  return (
    <span className={cx("inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-semibold",
      BADGE[tone] || BADGE.neutral, className)}>
      {children}
    </span>
  )
}

export function Change({ value, suffix = "%", className }) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return <span className="text-muted">—</span>
  const n = Number(value)
  return (
    <span className={cx("font-mono", n > 0 ? "text-up" : n < 0 ? "text-down" : "text-gray-300", className)}>
      {n > 0 ? "+" : ""}{n.toFixed(2)}{suffix}
    </span>
  )
}

export function Stat({ label, value, sub, tone, className }) {
  return (
    <div className={cx("rounded-xl border border-border bg-surface px-4 py-3", className)}>
      <p className="text-[11px] font-medium uppercase tracking-wider text-muted">{label}</p>
      <p className={cx("mt-1 font-mono text-lg font-semibold",
        tone === "up" ? "text-up" : tone === "down" ? "text-down" : "text-white")}>{value}</p>
      {sub && <p className="mt-0.5 text-xs text-muted">{sub}</p>}
    </div>
  )
}

export function Skeleton({ className }) {
  return <div className={cx("shimmer rounded-lg", className)} />
}

export function LoadingBlock({ rows = 3 }) {
  return (
    <div className="space-y-3">
      {Array.from({ length: rows }).map((_, i) => <Skeleton key={i} className="h-16 w-full" />)}
    </div>
  )
}

export function EmptyState({ icon = Inbox, title, body, action }) {
  return (
    <div className="flex flex-col items-center justify-center rounded-2xl border border-dashed border-border px-6 py-12 text-center">
      <span className="mb-3 text-muted">{createElement(icon, { size: 28 })}</span>
      <p className="font-display font-semibold text-white">{title}</p>
      {body && <p className="mt-1 max-w-md text-sm text-muted">{body}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  )
}

export function ErrorState({ error, onRetry, title = "Something went wrong" }) {
  return (
    <div className="rounded-2xl border border-down/30 bg-down/5 px-5 py-4">
      <div className="flex items-start gap-3">
        <AlertTriangle size={18} className="mt-0.5 shrink-0 text-down" />
        <div className="min-w-0 flex-1">
          <p className="font-medium text-white">{title}</p>
          <p className="mt-0.5 break-words text-sm text-gray-300">{error?.message || String(error || "")}</p>
          {error?.requestId && <p className="mt-1 font-mono text-[11px] text-muted">ref {error.requestId}</p>}
        </div>
        {onRetry && <Button size="sm" icon={RefreshCw} onClick={onRetry}>Retry</Button>}
      </div>
    </div>
  )
}

export function Notice({ tone = "info", children, className }) {
  return <div className={cx("rounded-xl border px-4 py-3 text-sm", BADGE[tone], className)}>{children}</div>
}

/** Query wrapper: loading → skeleton, error → ErrorState with retry, else children(data). */
export function QueryState({ query, children, loading, empty, isEmpty }) {
  if (query.isLoading) return loading || <LoadingBlock />
  if (query.isError) return <ErrorState error={query.error} onRetry={() => query.refetch()} />
  if (isEmpty && isEmpty(query.data)) return empty || <EmptyState title="Nothing here yet" />
  return children(query.data)
}

export function Tabs({ tabs, value, onChange, className }) {
  return (
    <div className={cx("flex gap-1 overflow-x-auto rounded-xl border border-border bg-surface p-1", className)}>
      {tabs.map((t) => (
        <button key={t.value} onClick={() => onChange(t.value)}
          className={cx("whitespace-nowrap rounded-lg px-3 py-1.5 text-sm font-medium transition-colors",
            value === t.value ? "bg-card text-white shadow" : "text-muted hover:text-white")}>
          {t.label}{t.count !== undefined && <span className="ml-1.5 text-xs text-muted">{t.count}</span>}
        </button>
      ))}
    </div>
  )
}

export function Field({ label, hint, error, children, className }) {
  return (
    <label className={cx("block", className)}>
      {label && <span className="mb-1 block text-xs font-medium text-gray-300">{label}</span>}
      {children}
      {error ? <span className="mt-1 block text-xs text-down">{error}</span>
        : hint && <span className="mt-1 block text-xs text-muted">{hint}</span>}
    </label>
  )
}

const INPUT = "w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-white placeholder:text-muted focus:border-accent/60 focus:outline-none"

export function Input({ className, ...rest }) {
  return <input className={cx(INPUT, className)} {...rest} />
}

export function Select({ className, options, children, ...rest }) {
  return (
    <select className={cx(INPUT, "pr-8", className)} {...rest}>
      {options ? options.map((o) => (
        <option key={o.value ?? o} value={o.value ?? o}>{o.label ?? o}</option>
      )) : children}
    </select>
  )
}

export function Textarea({ className, ...rest }) {
  return <textarea className={cx(INPUT, "min-h-[80px]", className)} {...rest} />
}

export function Toggle({ checked, onChange, label }) {
  return (
    <label className="inline-flex cursor-pointer items-center gap-2 text-sm text-gray-300">
      <span onClick={() => onChange(!checked)}
        className={cx("relative h-5 w-9 rounded-full transition-colors", checked ? "bg-accent" : "bg-border")}>
        <span className={cx("absolute top-0.5 h-4 w-4 rounded-full bg-white transition-all", checked ? "left-[18px]" : "left-0.5")} />
      </span>
      {label}
    </label>
  )
}

export function Table({ columns, rows, rowKey, onRowClick, empty, dense }) {
  if (!rows?.length) return empty || <EmptyState title="No rows" />
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-border text-left text-[11px] uppercase tracking-wider text-muted">
            {columns.map((c) => (
              <th key={c.key} className={cx("whitespace-nowrap px-3 py-2 font-medium", c.align === "right" && "text-right")}>
                {c.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={rowKey ? rowKey(row) : i} onClick={onRowClick ? () => onRowClick(row) : undefined}
              className={cx("border-b border-border/50 last:border-0", onRowClick && "cursor-pointer hover:bg-white/[0.03]")}>
              {columns.map((c) => (
                <td key={c.key} className={cx("whitespace-nowrap px-3", dense ? "py-1.5" : "py-2.5",
                  c.align === "right" && "text-right font-mono")}>
                  {c.render ? c.render(row) : row[c.key] ?? "—"}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function Modal({ open, onClose, title, children, footer, wide }) {
  useEffect(() => {
    if (!open) return undefined
    const onKey = (e) => e.key === "Escape" && onClose?.()
    window.addEventListener("keydown", onKey)
    return () => window.removeEventListener("keydown", onKey)
  }, [open, onClose])
  if (!open) return null
  return (
    <div className="fixed inset-0 z-[60] flex items-end justify-center bg-black/60 p-0 sm:items-center sm:p-4" onClick={onClose}>
      <div onClick={(e) => e.stopPropagation()}
        className={cx("max-h-[92vh] w-full overflow-y-auto rounded-t-2xl border border-border bg-card sm:rounded-2xl",
          wide ? "sm:max-w-4xl" : "sm:max-w-lg")}>
        <div className="sticky top-0 flex items-center justify-between border-b border-border bg-card px-5 py-3">
          <h3 className="font-display font-semibold text-white">{title}</h3>
          <button onClick={onClose} className="text-muted hover:text-white" aria-label="Close"><X size={18} /></button>
        </div>
        <div className="p-5">{children}</div>
        {footer && <div className="flex justify-end gap-2 border-t border-border px-5 py-3">{footer}</div>}
      </div>
    </div>
  )
}

export function KeyValue({ items, cols = 2 }) {
  return (
    <dl className={cx("grid gap-x-6 gap-y-2 text-sm", cols === 3 ? "sm:grid-cols-3" : cols === 4 ? "grid-cols-2 sm:grid-cols-4" : "sm:grid-cols-2")}>
      {items.filter(Boolean).map(([k, v]) => (
        <div key={k} className="flex items-baseline justify-between gap-3 border-b border-border/40 py-1">
          <dt className="text-muted">{k}</dt>
          <dd className="text-right font-mono text-gray-100">{v ?? "—"}</dd>
        </div>
      ))}
    </dl>
  )
}

export function ScoreBar({ value, max = 100 }) {
  const v = Math.max(0, Math.min(100, ((Number(value) || 0) / max) * 100))
  const color = v >= 65 ? "bg-up" : v >= 45 ? "bg-warn" : "bg-down"
  return (
    <div className="h-1.5 w-full overflow-hidden rounded-full bg-border">
      <div className={cx("h-full rounded-full", color)} style={{ width: `${v}%` }} />
    </div>
  )
}
