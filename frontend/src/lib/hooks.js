import { useQuery } from "@tanstack/react-query"
import { api } from "./api"

/** Live quotes for many symbols in one call (server fans out and caches 60 s). */
export function useQuotes(symbols, { refetchInterval = 60_000 } = {}) {
  const list = [...new Set((symbols || []).filter(Boolean))].sort()
  return useQuery({
    queryKey: ["quotes", list],
    queryFn: () => api.post("/stock/batch", { symbols: list }),
    enabled: list.length > 0,
    refetchInterval,
    staleTime: 30_000,
  })
}

export const useHoldings = () =>
  useQuery({ queryKey: ["portfolio"], queryFn: () => api.get("/user/portfolio"), select: (d) => d.holdings })

export const useWatchlist = () =>
  useQuery({ queryKey: ["watchlist"], queryFn: () => api.get("/user/watchlist/"), select: (d) => d.items })

export const useSession = () =>
  useQuery({ queryKey: ["trading", "session"], queryFn: () => api.get("/api/trading/session"), refetchInterval: 60_000 })
