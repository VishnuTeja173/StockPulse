import { createContext, useContext, useState, useEffect } from "react"
import { useAuth } from "./AuthContext"

const PortfolioContext = createContext(null)

export function PortfolioProvider({ children }) {
  const { token, user } = useAuth()
  const [portfolio, setPortfolio] = useState([])

  const [digest, setDigest] = useState(null)
  const [loading, setLoading] = useState(false)
  const [lastUpdated, setLastUpdated] = useState(null)
  const [watchlist, setWatchlist] = useState([])
  const [apiBase] = useState(import.meta.env.VITE_API_URL || "http://localhost:8000")

  const authHeaders = () => ({ Authorization: `Bearer ${token}` })

  const fetchUserData = async () => {
    if (!token) return
    try {
      const [holdingsRes, watchlistRes] = await Promise.all([
        fetch(`${apiBase}/user/portfolio`, { headers: authHeaders() }),
        fetch(`${apiBase}/user/watchlist/`, { headers: authHeaders() }),
      ])
      if (!holdingsRes.ok || !watchlistRes.ok) throw new Error("Could not load your saved stocks")
      const [holdingsData, watchlistData] = await Promise.all([holdingsRes.json(), watchlistRes.json()])
      setPortfolio(holdingsData.holdings || [])
      setWatchlist(watchlistData.items || [])
    } catch (err) {
      console.error("Failed to fetch user stock data:", err)
    }
  }

  useEffect(() => {
    if (user) {
      fetchUserData()
    } else {
      setPortfolio([])
      setWatchlist([])
      setDigest(null)
    }
  }, [user])

  const addStock = async (stock) => {
    if (!token) return
    const res = await fetch(`${apiBase}/user/portfolio/${encodeURIComponent(stock.symbol)}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json", ...authHeaders() },
      body: JSON.stringify(stock),
    })
    if (!res.ok) throw new Error((await res.json()).detail || "Could not save holding")
    await fetchUserData()
  }

  const removeStock = async (symbol) => {
    if (!token) return
    const res = await fetch(`${apiBase}/user/portfolio/${encodeURIComponent(symbol)}`, {
      method: "DELETE", headers: authHeaders()
    })
    if (!res.ok) throw new Error((await res.json()).detail || "Could not remove holding")
    await fetchUserData()
  }

  const updateStock = async (symbol, updates) => {
    const current = portfolio.find(s => s.symbol === symbol)
    if (!current) return
    const res = await fetch(`${apiBase}/user/portfolio/${encodeURIComponent(symbol)}`, {
      method: "PUT",
      headers: { ...authHeaders(), "Content-Type": "application/json" },
      body: JSON.stringify({ ...current, ...updates }),
    })
    if (!res.ok) throw new Error((await res.json()).detail || "Could not update holding")
    await fetchUserData()
  }

  const saveWatchlistItem = async (item) => {
    const res = await fetch(`${apiBase}/user/watchlist/`, {
      method: "POST", headers: { ...authHeaders(), "Content-Type": "application/json" },
      body: JSON.stringify({ symbol: item.symbol, company_name: item.name || "", note: item.note || "" }),
    })
    if (!res.ok) throw new Error((await res.json()).detail || "Could not save watchlist item")
    await fetchUserData()
  }

  const removeWatchlistItem = async (symbol) => {
    const res = await fetch(`${apiBase}/user/watchlist/${encodeURIComponent(symbol)}`, { method: "DELETE", headers: authHeaders() })
    if (!res.ok) throw new Error((await res.json()).detail || "Could not remove watchlist item")
    await fetchUserData()
  }

  const fetchDigest = async () => {
    if (portfolio.length === 0) return
    setLoading(true)
    try {
      const res = await fetch(`${apiBase}/digest`, {
        method: "POST",
        headers: { 
          "Content-Type": "application/json",
          "Authorization": `Bearer ${token}`
        },
        body: JSON.stringify({ stocks: portfolio })
      })
      const data = await res.json()
      setDigest(data.digest)
      setLastUpdated(new Date())
    } catch (err) {
      console.error("Failed to fetch digest:", err)
    } finally {
      setLoading(false)
    }
  }

  return (
    <PortfolioContext.Provider value={{
      portfolio, setPortfolio, watchlist,
      addStock, removeStock, updateStock,
      saveWatchlistItem, removeWatchlistItem,
      digest, fetchDigest, loading, lastUpdated,
      apiBase
    }}>
      {children}
    </PortfolioContext.Provider>
  )
}

export const usePortfolio = () => useContext(PortfolioContext)
