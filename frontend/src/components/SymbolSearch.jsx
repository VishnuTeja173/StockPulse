import { useEffect, useRef, useState } from "react"
import { useNavigate } from "react-router-dom"
import { useQuery } from "@tanstack/react-query"
import { Search } from "lucide-react"
import { api } from "../lib/api"
import {  } from "../ui"
import { cx } from "../lib/cx"

/** Global NSE symbol search. `onSelect(symbol, item)` overrides the default "open stock page". */
export default function SymbolSearch({ onSelect, placeholder = "Search NSE stocks…", className, autoFocus }) {
  const navigate = useNavigate()
  const [q, setQ] = useState("")
  const [debounced, setDebounced] = useState("")
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(0)
  const box = useRef(null)

  useEffect(() => {
    const t = setTimeout(() => setDebounced(q.trim()), 200)
    return () => clearTimeout(t)
  }, [q])

  useEffect(() => {
    const close = (e) => box.current && !box.current.contains(e.target) && setOpen(false)
    document.addEventListener("mousedown", close)
    return () => document.removeEventListener("mousedown", close)
  }, [])

  const { data } = useQuery({
    queryKey: ["search", debounced],
    queryFn: () => api.get("/api/v1/market/search", { q: debounced, limit: 8 }),
    enabled: debounced.length >= 1,
    staleTime: 5 * 60_000,
  })
  const results = data?.results || []

  const choose = (item) => {
    setQ("")
    setOpen(false)
    if (onSelect) onSelect(item.symbol, item)
    else navigate(`/stock/${item.symbol}`)
  }

  const onKey = (e) => {
    if (!results.length) {
      if (e.key === "Enter" && q.trim()) choose({ symbol: q.trim().toUpperCase() })
      return
    }
    if (e.key === "ArrowDown") { e.preventDefault(); setActive((a) => Math.min(a + 1, results.length - 1)) }
    if (e.key === "ArrowUp") { e.preventDefault(); setActive((a) => Math.max(a - 1, 0)) }
    if (e.key === "Enter") { e.preventDefault(); choose(results[active] || results[0]) }
    if (e.key === "Escape") setOpen(false)
  }

  return (
    <div ref={box} className={cx("relative", className)}>
      <Search size={14} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-muted" />
      <input value={q} autoFocus={autoFocus} placeholder={placeholder} onKeyDown={onKey}
        onChange={(e) => { setQ(e.target.value); setOpen(true); setActive(0) }} onFocus={() => setOpen(true)}
        className="w-full rounded-lg border border-border bg-surface py-2 pl-9 pr-3 text-sm text-white placeholder:text-muted focus:border-accent/60 focus:outline-none" />
      {open && results.length > 0 && (
        <ul className="absolute z-50 mt-1 max-h-80 w-full min-w-[260px] overflow-y-auto rounded-xl border border-border bg-card py-1 shadow-xl">
          {results.map((r, i) => (
            <li key={r.symbol}>
              <button onMouseDown={(e) => { e.preventDefault(); choose(r) }} onMouseEnter={() => setActive(i)}
                className={cx("flex w-full items-center justify-between gap-3 px-3 py-2 text-left text-sm",
                  i === active ? "bg-white/5" : "")}>
                <span className="font-mono font-semibold text-white">{r.symbol}</span>
                <span className="truncate text-xs text-muted">{r.name}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
