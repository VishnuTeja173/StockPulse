import { useState, useEffect, useMemo } from "react"
import {
  Search, Filter, TrendingUp, TrendingDown, Minus, ChevronDown,
  Building2, Calendar, DollarSign, BarChart3, Shield, AlertTriangle,
  RefreshCw, History, CheckCircle2, XCircle, HelpCircle, Layers,
  Compass, ArrowUpRight, Gauge, Clock, Zap, Target,
  MessageSquare, Newspaper, Radio, Activity
} from "lucide-react"

const apiBase = import.meta.env.VITE_API_URL || "http://127.0.0.1:8000"

const STATUS_COLORS = {
  "STRONG RESEARCH CANDIDATE": { bg: "rgba(34,197,94,0.15)", text: "#22c55e", border: "rgba(34,197,94,0.3)" },
  "RESEARCH CANDIDATE": { bg: "rgba(59,130,246,0.15)", text: "#3b82f6", border: "rgba(59,130,246,0.3)" },
  "STRONG MOMENTUM PATTERN": { bg: "rgba(34,197,94,0.15)", text: "#22c55e", border: "rgba(34,197,94,0.3)" },
  "MOMENTUM PATTERN": { bg: "rgba(6,182,212,0.15)", text: "#06b6d4", border: "rgba(6,182,212,0.3)" },
  "WATCH": { bg: "rgba(234,179,8,0.15)", text: "#eab308", border: "rgba(234,179,8,0.3)" },
  "NEUTRAL": { bg: "rgba(148,163,184,0.15)", text: "#94a3b8", border: "rgba(148,163,184,0.3)" },
  "HIGH RISK": { bg: "rgba(239,68,68,0.15)", text: "#ef4444", border: "rgba(239,68,68,0.3)" },
  "INSUFFICIENT DATA": { bg: "rgba(168,85,247,0.15)", text: "#a855f7", border: "rgba(168,85,247,0.3)" },
}

function StatusPill({ status }) {
  const colors = STATUS_COLORS[status] || STATUS_COLORS["NEUTRAL"]
  return (
    <span
      className="px-2.5 py-1 rounded-full text-xs font-bold tracking-wide uppercase inline-flex items-center gap-1.5"
      style={{ background: colors.bg, color: colors.text, border: `1px solid ${colors.border}` }}
    >
      <span className="w-1.5 h-1.5 rounded-full" style={{ background: colors.text }}></span>
      {status || "UNSCORED"}
    </span>
  )
}

const DECISION_COLORS = {
  "STRONG SETUP": { bg: "rgba(34,197,94,0.15)", text: "#22c55e", border: "rgba(34,197,94,0.4)", label: "DAY 1 BUY SETUP" },
  "MOMENTUM TRADE": { bg: "rgba(6,182,212,0.15)", text: "#06b6d4", border: "rgba(6,182,212,0.4)", label: "MOMENTUM TRADE" },
  "WAIT FOR DIP": { bg: "rgba(245,158,11,0.15)", text: "#f59e0b", border: "rgba(245,158,11,0.4)", label: "WAIT FOR DIP" },
  "AVOID / HIGH RISK": { bg: "rgba(239,68,68,0.15)", text: "#ef4444", border: "rgba(239,68,68,0.4)", label: "AVOID ON LISTING" },
  "WATCH / NEUTRAL": { bg: "rgba(148,163,184,0.15)", text: "#94a3b8", border: "rgba(148,163,184,0.3)", label: "WATCH / NEUTRAL" },
}

function ListingDayDecisionPill({ decision }) {
  if (!decision) return null
  const cfg = DECISION_COLORS[decision] || DECISION_COLORS["WATCH / NEUTRAL"]
  return (
    <span
      className="px-2 py-0.5 rounded-md text-[10px] font-extrabold tracking-wider uppercase inline-flex items-center gap-1 shadow-sm"
      style={{ background: cfg.bg, color: cfg.text, border: `1px solid ${cfg.border}` }}
      title={`Listing Day Model Evaluation: ${decision}`}
    >
      <Zap size={10} className="shrink-0" />
      <span>{cfg.label}</span>
    </span>
  )
}


function ScoreProgressBar({ label, score, weight, color }) {
  if (score == null) return null
  const displayScore = Math.round(score)
  const barColor = color || (score >= 75 ? "#22c55e" : score >= 50 ? "#eab308" : "#ef4444")
  return (
    <div className="space-y-1">
      <div className="flex justify-between items-center text-xs">
        <span className="text-white/80 font-medium flex items-center gap-1.5">
          {label}
          {weight && <span className="text-[10px] text-white/40">({weight})</span>}
        </span>
        <span className="font-bold font-mono" style={{ color: barColor }}>{displayScore}/100</span>
      </div>
      <div className="w-full h-1.5 rounded-full bg-white/10 overflow-hidden">
        <div
          className="h-full rounded-full transition-all duration-500"
          style={{ width: `${Math.min(100, Math.max(0, displayScore))}%`, background: barColor }}
        />
      </div>
    </div>
  )
}

function ListingBadge({ pct }) {
  if (pct == null) return null
  const positive = pct >= 0
  const Icon = positive ? TrendingUp : TrendingDown
  const color = positive ? "#22c55e" : "#ef4444"
  return (
    <span className="inline-flex items-center gap-1 text-xs font-bold" style={{ color }}>
      <Icon size={12} /> {positive ? "+" : ""}{pct.toFixed(1)}%
    </span>
  )
}

export default function IpoResearch() {
  const [companies, setCompanies] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState("")
  const [searchTerm, setSearchTerm] = useState("")
  const [sectorFilter, setSectorFilter] = useState("")
  const [statusFilter, setStatusFilter] = useState("")
  const [segmentFilter, setSegmentFilter] = useState("all") // "all", "Mainboard", "SME"
  const [phaseFilter, setPhaseFilter] = useState("all") // "all", "OPEN", "UPCOMING", "LISTED"
  const [sectors, setSectors] = useState({})
  const [sortBy, setSortBy] = useState("listing_date") // default to listing_date so upcoming/recent are at the top
  const [expandedId, setExpandedId] = useState(null)
  const [activeTab, setActiveTab] = useState("buy_sentiment") // "buy_sentiment", "listing_day", "scores", "financials", "ipo", "backtest"
  const [financials, setFinancials] = useState({})
  const [recalculatingId, setRecalculatingId] = useState(null)
  const [analyzingId, setAnalyzingId] = useState(null)
  const [syncingLive, setSyncingLive] = useState(false)
  const [liveSyncNotice, setLiveSyncNotice] = useState(null)
  const [scoreHistories, setScoreHistories] = useState({})
  const [backtestDate, setBacktestDate] = useState("2025-03-31")
  const [backtestResults, setBacktestResults] = useState({})
  const [backtestingLoading, setBacktestingLoading] = useState(false)


  useEffect(() => {
    fetchCompanies()
    fetchSectors()
  }, [])

  const fetchCompanies = async () => {
    try {
      setLoading(true)
      const res = await fetch(`${apiBase}/api/ipo/companies`)
      if (!res.ok) throw new Error("Failed to fetch companies")
      const data = await res.json()
      setCompanies(data.companies || [])
    } catch (err) {
      setError(err.message)
    } finally {
      setLoading(false)
    }
  }

  const fetchSectors = async () => {
    try {
      const res = await fetch(`${apiBase}/api/ipo/sectors`)
      if (res.ok) {
        const data = await res.json()
        setSectors(data.sectors || {})
      }
    } catch { }
  }

  const fetchFinancials = async (companyId) => {
    if (financials[companyId]) return
    try {
      const res = await fetch(`${apiBase}/api/ipo/companies/${companyId}/financials`)
      if (res.ok) {
        const data = await res.json()
        setFinancials(prev => ({ ...prev, [companyId]: data }))
      }
    } catch { }
  }

  const fetchScoreHistory = async (companyId) => {
    try {
      const res = await fetch(`${apiBase}/api/ipo/companies/${companyId}/score-history`)
      if (res.ok) {
        const data = await res.json()
        setScoreHistories(prev => ({ ...prev, [companyId]: data.history || [] }))
      }
    } catch { }
  }

  const handleRecalculate = async (e, companyId) => {
    e.stopPropagation()
    try {
      setRecalculatingId(companyId)
      const res = await fetch(`${apiBase}/api/ipo/companies/${companyId}/recalculate-score`, { method: "POST" })
      if (res.ok) {
        await fetchCompanies()
        await fetchScoreHistory(companyId)
      }
    } catch (err) {
      console.error(err)
    } finally {
      setRecalculatingId(null)
    }
  }

  const handleAnalyzeCompany = async (e, companyId) => {
    e.stopPropagation()
    try {
      setAnalyzingId(companyId)
      const res = await fetch(`${apiBase}/api/ipo/companies/${companyId}/analyze?force_sentiment=true`, { method: "POST" })
      if (res.ok) {
        await fetchCompanies()
      }
    } catch (err) {
      console.error(err)
    } finally {
      setAnalyzingId(null)
    }
  }

  const handleSyncLiveIpos = async () => {
    try {
      setSyncingLive(true)
      setLiveSyncNotice(null)
      const res = await fetch(`${apiBase}/api/ipo/sync-live?analyze_top=15`, { method: "POST" })
      if (res.ok) {
        const data = await res.json()
        const ls = data.live_sync || {}
        const ba = data.buy_analysis_batch || {}
        setLiveSyncNotice(
          `Synced ${ls.live_fetched ?? 0} live feed IPOs (${ls.running_open ?? 0} open, ${ls.upcoming ?? 0} upcoming) & refreshed ${ba.processed ?? 0} secondary market Buy-% profiles.`
        )
        await fetchCompanies()
        if (momentumBenchmark) {
          await fetchMomentumBenchmark()
        }
      }
    } catch (err) {
      console.error(err)
    } finally {
      setSyncingLive(false)
    }
  }

  const handleRunBacktest = async (companyId) => {
    try {
      setBacktestingLoading(true)
      const res = await fetch(`${apiBase}/api/ipo/companies/${companyId}/backtest?decision_date=${backtestDate}`, { method: "POST" })
      if (res.ok) {
        const data = await res.json()
        setBacktestResults(prev => ({ ...prev, [companyId]: data }))
      }
    } catch (err) {
      console.error(err)
    } finally {
      setBacktestingLoading(false)
    }
  }

  const toggleExpand = (id) => {
    if (expandedId === id) {
      setExpandedId(null)
    } else {
      setExpandedId(id)
      fetchFinancials(id)
      fetchScoreHistory(id)
    }
  }

  // Active Slate Only: Stocks going to list (OPEN/UPCOMING/LISTING_TODAY) + Last 3 Listed stocks
  const activeSlateCompanies = useMemo(() => {
    const goingToList = companies
      .filter(c => c.is_upcoming)
      .sort((a, b) => new Date(b.listing_date) - new Date(a.listing_date))
    const last3Listed = companies
      .filter(c => !c.is_upcoming)
      .sort((a, b) => new Date(b.listing_date) - new Date(a.listing_date))
      .slice(0, 3)
    return [...goingToList, ...last3Listed]
  }, [companies])

  const segmentCounts = {
    total: activeSlateCompanies.length,
    mainboard: activeSlateCompanies.filter(c => (c.segment || "Mainboard").toUpperCase() !== "SME").length,
    sme: activeSlateCompanies.filter(c => (c.segment || "").toUpperCase() === "SME").length,
  }

  const isSearching = Boolean(searchTerm.trim())

  const sortedAndFiltered = useMemo(() => {
    return activeSlateCompanies
      .filter(c => {
        const q = searchTerm.toLowerCase().trim()
        const matchesSearch = !q ||
          c.company_name?.toLowerCase().includes(q) ||
          c.ticker?.toLowerCase().includes(q) ||
          c.sector?.toLowerCase().includes(q) ||
          c.industry?.toLowerCase().includes(q)
        const matchesSector = !sectorFilter || c.sector === sectorFilter
        const matchesStatus = !statusFilter || c.score?.status === statusFilter
        const isSme = (c.segment || "").toUpperCase() === "SME"
        const matchesSegment = !segmentFilter || segmentFilter === "all" ||
          (segmentFilter === "Mainboard" && !isSme) ||
          (segmentFilter === "SME" && isSme)
        const matchesPhase = !phaseFilter || phaseFilter === "all" ||
          (phaseFilter === "UPCOMING"
            ? (c.ipo_phase === "UPCOMING" || c.ipo_phase === "LISTING_TODAY")
            : c.ipo_phase === phaseFilter)
        return matchesSearch && matchesSector && matchesStatus && matchesSegment && matchesPhase
      })
      .sort((a, b) => {
        if (sortBy === "buy_pct") {
          return (b.buy_analysis?.buy_percentage || 0) - (a.buy_analysis?.buy_percentage || 0)
        }
        if (sortBy === "secondary_buy_pct") {
          return (b.buy_analysis?.secondary_buy_pct || 0) - (a.buy_analysis?.secondary_buy_pct || 0)
        }
        if (sortBy === "score") {
          return (b.score?.final_research_score || 0) - (a.score?.final_research_score || 0)
        }
        if (sortBy === "market_cap") {
          return (b.market_cap || 0) - (a.market_cap || 0)
        }
        return new Date(b.listing_date) - new Date(a.listing_date)
      })
  }, [activeSlateCompanies, searchTerm, sectorFilter, statusFilter, segmentFilter, phaseFilter, sortBy])

  const displayedCompanies = sortedAndFiltered

  const runningCount = useMemo(() => activeSlateCompanies.filter(c => c.is_running).length, [activeSlateCompanies])
  const upcomingCount = useMemo(() => activeSlateCompanies.filter(c => c.is_upcoming).length, [activeSlateCompanies])
  const recentCount = useMemo(() => activeSlateCompanies.filter(c => !c.is_upcoming).length, [activeSlateCompanies])

  const formatCr = (v) => v != null ? `₹${v.toLocaleString("en-IN")} Cr` : "—"
  const formatNum = (v, suffix = "") => v != null ? `${v.toFixed(2)}${suffix}` : "N/A"

  const [showDatasetModal, setShowDatasetModal] = useState(false)
  const [datasetSummary, setDatasetSummary] = useState(null)
  const [datasetQuery, setDatasetQuery] = useState("IPO2024_026")
  const [datasetAssessment, setDatasetAssessment] = useState(null)
  const [datasetLoading, setDatasetLoading] = useState(false)
  const [activeDatasetTab, setActiveDatasetTab] = useState("cards")
  const [trainingInProgress, setTrainingInProgress] = useState(false)
  const [trainingResult, setTrainingResult] = useState(null)

  // Engine B: Short-Term Momentum State (Going to List + Last 3 Listed)
  const [activeEngine, setActiveEngine] = useState("fundamental") // "fundamental" or "momentum"
  const [momentumBenchmark, setMomentumBenchmark] = useState(null)
  const [momentumLoading, setMomentumLoading] = useState(false)
  const [selectedMomentumIpo, setSelectedMomentumIpo] = useState(null)

  const fetchMomentumBenchmark = async () => {
    try {
      setMomentumLoading(true)
      const res = await fetch(`${apiBase}/api/ipo/momentum/active?last_listed=3`)
      if (res.ok) {
        const data = await res.json()
        setMomentumBenchmark(data)
        if (data.evaluations?.length > 0) {
          setSelectedMomentumIpo(data.evaluations[0])
        } else {
          setSelectedMomentumIpo(null)
        }
      }
    } catch (e) {
      console.error(e)
    } finally {
      setMomentumLoading(false)
    }
  }

  const openDatasetModal = async () => {
    setShowDatasetModal(true)
    try {
      const res = await fetch(`${apiBase}/api/ipo/dataset/summary`)
      if (res.ok) {
        const data = await res.json()
        setDatasetSummary(data)
      }
      fetchDatasetCompany("IPO2024_026")
    } catch { }
  }

  const fetchDatasetCompany = async (query) => {
    if (!query) return
    try {
      setDatasetLoading(true)
      const res = await fetch(`${apiBase}/api/ipo/dataset/companies/${query}`)
      if (res.ok) {
        const data = await res.json()
        setDatasetAssessment(data)
      } else {
        setDatasetAssessment(null)
      }
    } catch {
      setDatasetAssessment(null)
    } finally {
      setDatasetLoading(false)
    }
  }

  const handleTrainDataset = async () => {
    try {
      setTrainingInProgress(true)
      const res = await fetch(`${apiBase}/api/ipo/dataset/train`, { method: "POST" })
      if (res.ok) {
        const data = await res.json()
        setTrainingResult(data)
        if (datasetQuery) fetchDatasetCompany(datasetQuery)
      }
    } catch (e) {
      console.error(e)
    } finally {
      setTrainingInProgress(false)
    }
  }

  return (
    <div className="p-6 max-w-7xl mx-auto fade-up space-y-6">
      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-display font-bold text-white flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl flex items-center justify-center bg-gradient-to-br from-purple-500 to-indigo-600 shadow-lg shadow-purple-500/20">
              <Building2 size={22} className="text-white" />
            </div>
            IPO Long-Term Research Platform
          </h1>
          <p className="text-sm mt-1 text-white/60">
            Deterministic, explainable scoring engine evaluating fundamental quality, cash flow integrity, governance, and valuation.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            onClick={handleSyncLiveIpos}
            disabled={syncingLive}
            className="px-3.5 py-2 rounded-xl text-xs font-bold bg-gradient-to-r from-emerald-600/30 to-cyan-600/30 hover:from-emerald-600/40 hover:to-cyan-600/40 text-emerald-300 border border-emerald-500/40 flex items-center gap-1.5 transition-all shadow-md shadow-emerald-900/20 cursor-pointer"
          >
            <Radio size={13} className={syncingLive ? "animate-pulse" : ""} />
            {syncingLive ? "Syncing Live IPOs..." : "Sync Running IPOs & Buy %"}
          </button>
          <button
            onClick={openDatasetModal}
            className="px-3.5 py-2 rounded-xl text-xs font-semibold bg-purple-600/20 hover:bg-purple-600/30 text-purple-300 border border-purple-500/30 flex items-center gap-1.5 transition-all shadow-md shadow-purple-900/10"
          >
            <Layers size={13} /> Training Dataset v5 (211 IPOs)
          </button>
          <button
            onClick={fetchCompanies}
            className="px-3.5 py-2 rounded-xl text-xs font-semibold bg-white/5 hover:bg-white/10 text-white/80 border border-white/10 flex items-center gap-1.5 transition-all"
          >
            <RefreshCw size={13} className={loading ? "animate-spin" : ""} /> Refresh Universe
          </button>
        </div>
      </div>

      {liveSyncNotice && (
        <div className="p-3 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-emerald-300 text-xs flex items-center justify-between gap-2">
          <span className="flex items-center gap-2">
            <CheckCircle2 size={14} className="shrink-0" />
            {liveSyncNotice}
          </span>
          <button onClick={() => setLiveSyncNotice(null)} className="text-white/50 hover:text-white">✕</button>
        </div>
      )}

      {/* Dual Engine Primary Navigation Switcher */}
      <div className="flex flex-wrap items-center justify-between gap-3 p-2 rounded-2xl bg-white/[0.03] border border-white/10 backdrop-blur-md">
        <div className="flex items-center gap-2">
          <button
            onClick={() => setActiveEngine("fundamental")}
            className={`px-4 py-2.5 rounded-xl text-xs font-bold transition-all flex items-center gap-2 ${activeEngine === "fundamental"
                ? "bg-gradient-to-r from-purple-600 to-indigo-600 text-white shadow-lg shadow-purple-600/30 border border-purple-400/30"
                : "bg-white/5 hover:bg-white/10 text-white/60 hover:text-white border border-transparent"
              }`}
          >
            <Building2 size={15} className={activeEngine === "fundamental" ? "text-purple-200" : "text-white/40"} />
            <span>Engine A: Fundamental Quality (Long-Term 3–10Y)</span>
          </button>

          <button
            onClick={() => {
              setActiveEngine("momentum")
              if (!momentumBenchmark) fetchMomentumBenchmark()
            }}
            className={`px-4 py-2.5 rounded-xl text-xs font-bold transition-all flex items-center gap-2 ${activeEngine === "momentum"
                ? "bg-gradient-to-r from-cyan-600 to-blue-600 text-white shadow-lg shadow-cyan-600/30 border border-cyan-400/30"
                : "bg-white/5 hover:bg-white/10 text-white/60 hover:text-white border border-transparent"
              }`}
          >
            <Zap size={15} className={activeEngine === "momentum" ? "text-cyan-200" : "text-white/40"} />
            <span>Engine B: Short-Term Momentum & Opportunity (5–30 Days)</span>
            <span className="px-1.5 py-0.5 rounded text-[10px] font-extrabold bg-cyan-400/20 text-cyan-300 border border-cyan-400/30">
              NEW
            </span>
          </button>
        </div>

        {activeEngine === "momentum" && (
          <div className="flex items-center gap-2 text-xs">
            <span className="text-white/40 text-[11px] font-mono">
              {momentumBenchmark?.cohort_rule || "Going to List + Last 3 Listed"}
            </span>
            <button
              onClick={fetchMomentumBenchmark}
              disabled={momentumLoading}
              className="px-3 py-1.5 rounded-lg text-xs font-semibold bg-cyan-600/20 hover:bg-cyan-600/30 text-cyan-300 border border-cyan-500/30 flex items-center gap-1.5 transition-all"
            >
              <RefreshCw size={12} className={momentumLoading ? "animate-spin" : ""} />
              {momentumLoading ? "Evaluating..." : "Refresh Model Signals"}
            </button>
          </div>
        )}
      </div>

      {activeEngine === "fundamental" ? (
        <>
          {/* Stats Summary Strip */}
          <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
            {[
              { label: "Active + Last 3 IPOs", value: activeSlateCompanies.length, icon: Building2, color: "#6366f1" },
              { label: "Strong Candidates", value: activeSlateCompanies.filter(c => c.score?.status === "STRONG RESEARCH CANDIDATE").length, icon: TrendingUp, color: "#22c55e" },
              { label: "Research Candidates", value: activeSlateCompanies.filter(c => c.score?.status === "RESEARCH CANDIDATE").length, icon: Compass, color: "#3b82f6" },
              { label: "Watch / Neutral", value: activeSlateCompanies.filter(c => c.score?.status === "WATCH" || c.score?.status === "NEUTRAL").length, icon: Minus, color: "#eab308" },
              { label: "High Risk Overrides", value: activeSlateCompanies.filter(c => c.score?.status === "HIGH RISK").length, icon: AlertTriangle, color: "#ef4444" },
            ].map(({ label, value, icon: Icon, color }) => (
              <div
                key={label}
                className="p-4 rounded-2xl flex items-center gap-3 backdrop-blur-md"
                style={{ border: "1px solid rgba(255,255,255,0.06)", background: "rgba(18, 18, 26, 0.7)" }}
              >
                <div className="w-10 h-10 rounded-xl flex items-center justify-center shrink-0" style={{ background: `${color}15`, border: `1px solid ${color}30` }}>
                  <Icon size={18} style={{ color }} />
                </div>
                <div>
                  <div className="text-xl font-bold font-display text-white">{value}</div>
                  <div className="text-[11px] text-white/50">{label}</div>
                </div>
              </div>
            ))}
          </div>

          {/* Global Search & Filters Command Center */}
          <div className="space-y-3 p-4 rounded-2xl border border-white/10 bg-gradient-to-b from-white/[0.04] to-white/[0.01] backdrop-blur-xl shadow-2xl">
            {/* Chittorgarh-Style Segment Switcher: Mainboard vs SME vs All */}
            <div className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-white/5">
              <div className="flex items-center gap-2 p-1 rounded-2xl bg-black/40 border border-white/10 shadow-inner">
                <button
                  onClick={() => setSegmentFilter("all")}
                  className={`px-3.5 py-2 rounded-xl text-xs font-bold transition-all flex items-center gap-2 cursor-pointer ${segmentFilter === "all"
                      ? "bg-white/15 text-white shadow-md border border-white/20"
                      : "text-white/50 hover:text-white hover:bg-white/5 border border-transparent"
                    }`}
                >
                  <Layers size={14} />
                  <span>All Segments</span>
                  <span className="px-2 py-0.5 rounded-full text-[10px] bg-white/10 text-white/70 font-mono">
                    {segmentCounts.total}
                  </span>
                </button>

                <button
                  onClick={() => setSegmentFilter("Mainboard")}
                  className={`px-4 py-2 rounded-xl text-xs font-bold transition-all flex items-center gap-2 cursor-pointer ${segmentFilter === "Mainboard"
                      ? "bg-gradient-to-r from-purple-600 to-indigo-600 text-white shadow-lg shadow-purple-600/30 border border-purple-400/30"
                      : "text-white/60 hover:text-white hover:bg-white/5 border border-transparent"
                    }`}
                >
                  <Building2 size={14} className={segmentFilter === "Mainboard" ? "text-white" : "text-purple-400"} />
                  <span>Mainboard IPOs</span>
                  <span className="px-2 py-0.5 rounded-full text-[10px] bg-white/20 text-white font-mono">
                    {segmentCounts.mainboard}
                  </span>
                </button>

                <button
                  onClick={() => setSegmentFilter("SME")}
                  className={`px-4 py-2 rounded-xl text-xs font-bold transition-all flex items-center gap-2 cursor-pointer ${segmentFilter === "SME"
                      ? "bg-gradient-to-r from-emerald-600 to-teal-600 text-white shadow-lg shadow-emerald-600/30 border border-emerald-400/30"
                      : "text-white/60 hover:text-white hover:bg-white/5 border border-transparent"
                    }`}
                >
                  <Target size={14} className={segmentFilter === "SME" ? "text-white" : "text-emerald-400"} />
                  <span>SME IPOs</span>
                  <span className="px-2 py-0.5 rounded-full text-[10px] bg-emerald-400/20 text-emerald-300 border border-emerald-400/30 font-mono">
                    {segmentCounts.sme}
                  </span>
                </button>
              </div>

              <div className="flex items-center gap-2 text-xs text-white/50 font-mono">
                <span className="hidden sm:inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-white/[0.02] border border-white/5">
                  <span className="w-2 h-2 rounded-full bg-purple-400"></span> Mainboard: NSE/BSE
                </span>
                <span className="hidden sm:inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-white/[0.02] border border-white/5">
                  <span className="w-2 h-2 rounded-full bg-emerald-400"></span> SME: NSE Emerge / BSE SME
                </span>
              </div>
            </div>

            {/* Main Search Input (Full Width - Auto Synced) */}
            <div className="flex items-center gap-3">
              <div className="relative flex-1">
                <Search size={18} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-purple-400" />
                <input
                  id="ipo-search-input"
                  value={searchTerm}
                  onChange={e => setSearchTerm(e.target.value)}
                  placeholder="Search any Indian IPO by company name (e.g. Waaree, Swiggy, NTPC, Afcons, Premier, Hyundai) or ticker / sector..."
                  className="w-full bg-[#0d0d14]/80 rounded-xl py-3 pl-11 pr-10 text-sm text-white placeholder-white/40 border border-purple-500/20 focus:outline-none focus:border-purple-400 focus:ring-2 focus:ring-purple-500/20 transition-all font-medium"
                />
                {searchTerm && (
                  <button
                    onClick={() => setSearchTerm("")}
                    className="absolute right-3.5 top-1/2 -translate-y-1/2 text-white/40 hover:text-white transition-colors"
                    title="Clear search"
                  >
                    <XCircle size={16} />
                  </button>
                )}
              </div>
            </div>

            {/* Secondary Filter Row: Auto-Sync Status, Sector, Status, Sort & Reset */}
            <div className="flex flex-wrap items-center justify-between gap-3 pt-1 border-t border-white/5">
              {/* Auto-Sync Live Pipeline Indicator */}
              <div className="flex items-center gap-2 text-xs font-mono">
                <span className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-emerald-400 font-semibold shadow-sm">
                  <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse"></span>
                  <span>Auto-Synced Live Dates</span>
                </span>
                {!isSearching && (
                  <span className="text-white/60 hidden md:inline text-[11px]">
                    Showing <strong className="text-amber-300 font-bold">{upcomingCount}</strong> Going to List &bull; <strong className="text-white font-bold">{recentCount}</strong> Recently Listed
                  </span>
                )}
              </div>

              {/* Dropdown Filters */}
              <div className="flex flex-wrap items-center gap-2">
                <select
                  value={phaseFilter}
                  onChange={e => setPhaseFilter(e.target.value)}
                  className="bg-[#12121a] rounded-xl py-1.5 px-3 text-xs text-white border border-emerald-500/30 focus:outline-none cursor-pointer"
                >
                  <option value="all">Going to List + Last 3 Listed ({activeSlateCompanies.length})</option>
                  <option value="OPEN">Running Now (OPEN: {runningCount})</option>
                  <option value="UPCOMING">Going to List ({upcomingCount})</option>
                  <option value="LISTED">Last 3 Listed ({recentCount})</option>
                </select>

                <select
                  value={sectorFilter}
                  onChange={e => setSectorFilter(e.target.value)}
                  className="bg-[#12121a] rounded-xl py-1.5 px-3 text-xs text-white border border-white/10 focus:outline-none cursor-pointer"
                >
                  <option value="">All Sectors</option>
                  {Object.keys(sectors).map(s => (
                    <option key={s} value={s}>{s}</option>
                  ))}
                </select>

                <select
                  value={statusFilter}
                  onChange={e => setStatusFilter(e.target.value)}
                  className="bg-[#12121a] rounded-xl py-1.5 px-3 text-xs text-white border border-white/10 focus:outline-none cursor-pointer"
                >
                  <option value="">All Research Statuses</option>
                  <option value="STRONG RESEARCH CANDIDATE">Strong Research Candidate</option>
                  <option value="RESEARCH CANDIDATE">Research Candidate</option>
                  <option value="WATCH">Watch</option>
                  <option value="NEUTRAL">Neutral</option>
                  <option value="HIGH RISK">High Risk</option>
                  <option value="INSUFFICIENT DATA">Insufficient Data</option>
                </select>

                <select
                  value={sortBy}
                  onChange={e => setSortBy(e.target.value)}
                  className="bg-[#12121a] rounded-xl py-1.5 px-3 text-xs text-white border border-white/10 focus:outline-none cursor-pointer"
                >
                  <option value="listing_date">Sort: Listing Date (Latest First)</option>
                  <option value="buy_pct">Sort: Buy Conviction %</option>
                  <option value="secondary_buy_pct">Sort: Secondary Market Buy %</option>
                  <option value="score">Sort: Research Score</option>
                  <option value="market_cap">Sort: Issue Size / Cap</option>
                </select>

                {(searchTerm || sectorFilter || statusFilter || phaseFilter !== "all") && (
                  <button
                    onClick={() => {
                      setSearchTerm("")
                      setSectorFilter("")
                      setStatusFilter("")
                      setPhaseFilter("all")
                    }}
                    className="px-2.5 py-1.5 rounded-lg text-xs font-semibold text-rose-400 hover:text-rose-300 hover:bg-rose-500/10 transition-all border border-rose-500/20"
                  >
                    Reset Filters
                  </button>
                )}
              </div>
            </div>

            {/* Live Filter Indicator */}
            <div className="flex flex-wrap items-center justify-between text-xs text-white/50 px-1 pt-1 font-mono gap-2">
              <div className="flex items-center gap-2">
                {isSearching ? (
                  <span className="text-purple-300 flex items-center gap-1.5">
                    <Search size={13} className="text-purple-400" />
                    Found <strong className="text-white font-bold">{displayedCompanies.length}</strong> active/recent IPOs matching &ldquo;{searchTerm}&rdquo;
                  </span>
                ) : (
                  <span>
                    Showing only <strong className="text-amber-300 font-bold">{upcomingCount} Going to List</strong> &amp; <strong className="text-white font-bold">Last {recentCount} Listed</strong> IPOs (older stocks hidden).
                  </span>
                )}
              </div>
              <div className="text-[11px] text-white/40 hidden sm:block">
                NSE &bull; BSE &bull; NSE Emerge &bull; BSE SME &bull; Chittorgarh Standard
              </div>
            </div>
          </div>

          {/* Main Companies List */}
          {loading ? (
            <div className="text-center py-20 text-white/50 animate-pulse text-sm">Evaluating company fundamentals and computing 10-score models...</div>
          ) : error ? (
            <div className="p-6 rounded-2xl bg-red-500/10 border border-red-500/30 text-red-400 text-sm">{error}</div>
          ) : displayedCompanies.length === 0 ? (
            <div className="text-center py-20 text-white/40 text-sm">
              {isSearching ? `No IPO companies matching "${searchTerm}".` : "No IPO companies matching your filter criteria."}
            </div>
          ) : (
            <div className="space-y-4">
              {displayedCompanies.map(company => {
                const sc = company.score || {}
                const isExpanded = expandedId === company.id
                const finalScore = sc.final_research_score != null ? Math.round(sc.final_research_score) : null
                const scoreColor = finalScore >= 80 ? "#22c55e" : finalScore >= 65 ? "#3b82f6" : finalScore >= 50 ? "#eab308" : "#ef4444"

                return (
                  <div
                    key={company.id}
                    className="rounded-2xl transition-all duration-300 overflow-hidden backdrop-blur-md"
                    style={{
                      border: isExpanded ? "1px solid rgba(168,85,247,0.3)" : "1px solid rgba(255,255,255,0.06)",
                      background: isExpanded ? "rgba(18, 18, 28, 0.9)" : "rgba(18, 18, 26, 0.65)"
                    }}
                  >
                    {/* Header Row */}
                    <div
                      className="p-5 flex flex-wrap lg:flex-nowrap items-center gap-4 cursor-pointer hover:bg-white/[0.02] transition-colors"
                      onClick={() => toggleExpand(company.id)}
                    >
                      {/* Master Score Dial */}
                      <div className="flex items-center gap-3 shrink-0">
                        <div
                          className="w-14 h-14 rounded-2xl flex flex-col items-center justify-center font-mono font-bold shadow-inner relative"
                          style={{
                            background: `linear-gradient(135deg, ${scoreColor}15, ${scoreColor}05)`,
                            border: `1.5px solid ${scoreColor}40`,
                            color: scoreColor
                          }}
                        >
                          <span className="text-xl leading-none">{finalScore != null ? finalScore : "—"}</span>
                          <span className="text-[9px] uppercase tracking-wider opacity-60">Score</span>
                        </div>
                      </div>

                      {/* Company Identity */}
                      <div className="flex-1 min-w-[200px]">
                        <div className="flex flex-wrap items-center gap-2 mb-1">
                          <span className="text-white font-bold text-base hover:text-purple-400 transition-colors">
                            {company.company_name}
                          </span>
                          {company.segment === "SME" ? (
                            <span className="px-2 py-0.5 rounded text-[10px] font-extrabold bg-emerald-500/20 text-emerald-300 border border-emerald-500/40 tracking-wider">
                              SME • {company.exchange || "NSE Emerge"}
                            </span>
                          ) : (
                            <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-purple-500/15 text-purple-300 border border-purple-500/30 tracking-wider">
                              MAINBOARD
                            </span>
                          )}
                          {company.is_running ? (
                            <span className="px-2 py-0.5 rounded text-[10px] font-extrabold bg-emerald-500/20 text-emerald-300 border border-emerald-500/40 tracking-wider flex items-center gap-1 animate-pulse">
                              <Radio size={11} /> RUNNING NOW
                            </span>
                          ) : company.is_upcoming ? (
                            <span className="px-2 py-0.5 rounded text-[10px] font-extrabold bg-amber-500/20 text-amber-300 border border-amber-500/40 tracking-wider flex items-center gap-1 animate-pulse">
                              <Clock size={11} /> GOING TO LIST
                            </span>
                          ) : null}
                          <StatusPill status={sc.status} />
                          <ListingDayDecisionPill decision={company.ipo_summary?.listing_day_decision} />
                          {company.buy_analysis?.buy_percentage != null && (
                            <span
                              className="px-2 py-0.5 rounded-md text-[10px] font-extrabold tracking-wider uppercase inline-flex items-center gap-1 font-mono"
                              style={{
                                background: company.buy_analysis.buy_percentage >= 65 ? "rgba(34,197,94,0.16)" : company.buy_analysis.buy_percentage >= 50 ? "rgba(234,179,8,0.16)" : "rgba(239,68,68,0.16)",
                                color: company.buy_analysis.buy_percentage >= 65 ? "#22c55e" : company.buy_analysis.buy_percentage >= 50 ? "#eab308" : "#ef4444",
                                border: `1px solid ${company.buy_analysis.buy_percentage >= 65 ? "rgba(34,197,94,0.35)" : company.buy_analysis.buy_percentage >= 50 ? "rgba(234,179,8,0.35)" : "rgba(239,68,68,0.35)"}`,
                              }}
                              title={`Primary IPO Buy: ${company.buy_analysis.primary_buy_pct}% | Secondary Market Buy: ${company.buy_analysis.secondary_buy_pct}%`}
                            >
                              <Target size={10} />
                              <span>{Math.round(company.buy_analysis.buy_percentage)}% BUY • {company.buy_analysis.action_label}</span>
                            </span>
                          )}
                          {sc.is_critical_override && (
                            <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-red-500/20 text-red-400 border border-red-500/40">
                              OVERRIDE
                            </span>
                          )}
                        </div>
                        <div className="flex flex-wrap items-center gap-2.5 text-xs text-white/50">
                          <span className="font-mono text-purple-400 font-medium">{company.ticker}</span>
                          <span>•</span>
                          <span>{company.sector} ({company.industry})</span>
                          <span>•</span>
                          <span className="flex items-center gap-1">
                            <Calendar size={12} />
                            {company.is_upcoming ? `Listing Date: ${company.listing_date}` : `Listed: ${company.listing_date}`}
                          </span>
                          {company.is_upcoming && company.ipo_summary?.issue_open_date && (
                            <>
                              <span>•</span>
                              <span className="text-amber-300/80 font-mono text-[11px]">
                                Bidding: {company.ipo_summary.issue_open_date} to {company.ipo_summary.issue_close_date}
                              </span>
                            </>
                          )}
                          {company.ipo_summary?.lot_size && (
                            <>
                              <span>•</span>
                              <span className="text-emerald-400 font-mono font-semibold">
                                Lot: {company.ipo_summary.lot_size.toLocaleString("en-IN")} Shares
                              </span>
                            </>
                          )}
                        </div>
                      </div>

                      {/* Market Snapshot */}
                      <div className="hidden sm:block text-right px-3 border-l border-white/5">
                        <div className="text-white font-bold text-sm">₹{company.current_price?.toLocaleString("en-IN")}</div>
                        <div className="text-xs text-white/50">{company.is_upcoming ? `Issue Size: ${formatCr(company.ipo_summary?.issue_size_cr || company.market_cap)}` : formatCr(company.market_cap)}</div>
                      </div>

                      {/* IPO Listing Gain */}
                      <div className="hidden md:block text-center px-3 border-l border-white/5" style={{ minWidth: 90 }}>
                        <div className="text-[11px] text-white/40 mb-0.5">
                          {company.is_upcoming ? "Expected Pop / GMP" : "Listing Gain"}
                        </div>
                        <ListingBadge pct={company.ipo_summary?.listing_gain_loss_pct} />
                      </div>

                      {/* Key Scores Snapshot Strip */}
                      <div className="hidden lg:grid grid-cols-5 gap-2.5 px-4 py-2 rounded-xl bg-white/[0.02] border border-white/5 text-center min-w-[390px]">
                        <div>
                          <div className="text-[10px] text-white/40 uppercase">Sec. Buy %</div>
                          <div
                            className="text-xs font-bold font-mono"
                            style={{
                              color: (company.buy_analysis?.secondary_buy_pct || 0) >= 65 ? "#22c55e" : (company.buy_analysis?.secondary_buy_pct || 0) >= 50 ? "#eab308" : "#ef4444"
                            }}
                          >
                            {company.buy_analysis?.secondary_buy_pct != null ? `${Math.round(company.buy_analysis.secondary_buy_pct)}%` : "—"}
                          </div>
                        </div>
                        <div>
                          <div className="text-[10px] text-white/40 uppercase">Fund. (50%)</div>
                          <div className="text-xs font-bold text-white font-mono">{sc.fundamental_quality != null ? Math.round(sc.fundamental_quality) : "—"}</div>
                        </div>
                        <div>
                          <div className="text-[10px] text-white/40 uppercase">Val. (15%)</div>
                          <div className="text-xs font-bold text-white font-mono">{sc.valuation != null ? Math.round(sc.valuation) : "—"}</div>
                        </div>
                        <div>
                          <div className="text-[10px] text-white/40 uppercase">Risk</div>
                          <div
                            className="text-xs font-bold font-mono"
                            style={{ color: sc.risk <= 25 ? "#22c55e" : sc.risk <= 45 ? "#eab308" : "#ef4444" }}
                          >
                            {sc.risk != null ? Math.round(sc.risk) : "—"}
                          </div>
                        </div>
                        <div>
                          <div className="text-[10px] text-white/40 uppercase">Social/News</div>
                          <div className="text-xs font-bold text-cyan-400 font-mono">
                            {company.sentiment?.overall_sentiment_score != null ? `${Math.round(company.sentiment.overall_sentiment_score)}/100` : "—"}
                          </div>
                        </div>
                      </div>

                      {/* Expand Chevron */}
                      <div className="p-2 rounded-lg bg-white/5 text-white/60 ml-auto">
                        <ChevronDown
                          size={16}
                          className="transition-transform duration-300"
                          style={{ transform: isExpanded ? "rotate(180deg)" : "rotate(0deg)" }}
                        />
                      </div>
                    </div>

                    {/* Expanded Details Panel */}
                    {isExpanded && (
                      <div className="border-t border-white/10 p-5 space-y-6 bg-black/20">
                        {/* Listing Day Decision & Strategy Alert Banner */}
                        <div
                          className="p-4 rounded-2xl flex flex-col md:flex-row items-start md:items-center justify-between gap-4 backdrop-blur-md"
                          style={{
                            background: company.ipo_summary?.listing_day_decision === "STRONG SETUP"
                              ? "linear-gradient(135deg, rgba(34,197,94,0.12), rgba(16,185,129,0.04))"
                              : company.ipo_summary?.listing_day_decision === "MOMENTUM TRADE"
                                ? "linear-gradient(135deg, rgba(6,182,212,0.12), rgba(59,130,246,0.04))"
                                : company.ipo_summary?.listing_day_decision === "WAIT FOR DIP"
                                  ? "linear-gradient(135deg, rgba(245,158,11,0.12), rgba(217,119,6,0.04))"
                                  : "linear-gradient(135deg, rgba(239,68,68,0.12), rgba(185,28,28,0.04))",
                            border: "1px solid rgba(255,255,255,0.1)"
                          }}
                        >
                          <div className="space-y-1">
                            <div className="flex items-center gap-2">
                              <span className="text-[11px] font-mono text-white/50 uppercase tracking-wider">Listing Day Model Recommendation</span>
                              <ListingDayDecisionPill decision={company.ipo_summary?.listing_day_decision} />
                            </div>
                            <div className="text-white font-bold text-sm">
                              {company.ipo_summary?.listing_day_decision === "STRONG SETUP"
                                ? "Favorable Listing Day Entry: Balanced Valuation & Strong Institutional Demand."
                                : company.ipo_summary?.listing_day_decision === "WAIT FOR DIP"
                                  ? "High Business Quality, but Stretched Listing Pop (+60%+): Wait for Initial Profit Booking / Dip."
                                  : company.ipo_summary?.listing_day_decision === "MOMENTUM TRADE"
                                    ? "High Subscription Euphoria: Suitable only for tight-trailing momentum trades, avoid long-term buy at open."
                                    : "High Risk Setup: Heavy OFS Supply Overhang or Subdued Institutional Demand. Avoid Day 1 entry."}
                            </div>
                          </div>

                          <div className="flex items-center gap-3 shrink-0">
                            <div className="text-right">
                              <div className="text-[10px] text-white/40 uppercase">Listing Pop</div>
                              <ListingBadge pct={company.ipo_summary?.listing_gain_loss_pct} />
                            </div>
                            {company.ipo_summary?.lot_size && (
                              <div className="text-right pl-3 border-l border-white/10">
                                <div className="text-[10px] text-white/40 uppercase">Min Capital (1 Lot)</div>
                                <div className="text-xs font-mono font-bold text-emerald-300">
                                  ₹{((company.ipo_summary?.issue_price || 0) * company.ipo_summary.lot_size).toLocaleString("en-IN")}
                                </div>
                              </div>
                            )}
                          </div>
                        </div>

                        {/* Navigation Tabs */}
                        <div className="flex flex-wrap items-center gap-2 pb-2 border-b border-white/10">
                          {[
                            { id: "buy_sentiment", label: "Buy % (Primary & Secondary) + Social", icon: Target },
                            { id: "listing_day", label: "Listing Day Action & Strategy", icon: Zap },
                            { id: "scores", label: "Scoring Breakdown & Explainability", icon: Gauge },
                            { id: "financials", label: "Financial Statements & Calculated Ratios", icon: BarChart3 },
                            { id: "ipo", label: "IPO Details & Shareholding", icon: DollarSign },
                            { id: "backtest", label: "Point-in-Time Backtest", icon: Clock },
                          ].map(tab => {
                            const Icon = tab.icon
                            const active = activeTab === tab.id
                            return (
                              <button
                                key={tab.id}
                                onClick={() => setActiveTab(tab.id)}
                                className={`px-3.5 py-1.5 rounded-xl text-xs font-semibold flex items-center gap-2 transition-all ${active
                                    ? "bg-purple-600 text-white shadow-md shadow-purple-600/20"
                                    : "text-white/60 hover:text-white hover:bg-white/5"
                                  }`}
                              >
                                <Icon size={14} /> {tab.label}
                              </button>
                            )
                          })}

                          <div className="ml-auto flex items-center gap-2">
                            <button
                              onClick={(e) => handleAnalyzeCompany(e, company.id)}
                              disabled={analyzingId === company.id}
                              className="px-3 py-1.5 rounded-xl text-xs font-bold bg-gradient-to-r from-emerald-600/30 to-cyan-600/30 hover:from-emerald-600/40 hover:to-cyan-600/40 text-emerald-300 border border-emerald-500/40 flex items-center gap-1.5 transition-all cursor-pointer"
                            >
                              <Activity size={12} className={analyzingId === company.id ? "animate-spin" : ""} />
                              {analyzingId === company.id ? "Fetching Live Data..." : "Refresh Live Price & Social"}
                            </button>
                            <button
                              onClick={(e) => handleRecalculate(e, company.id)}
                              disabled={recalculatingId === company.id}
                              className="px-3 py-1.5 rounded-xl text-xs font-semibold bg-white/5 hover:bg-white/10 text-white/80 border border-white/10 flex items-center gap-1.5 transition-all"
                            >
                              <RefreshCw size={12} className={recalculatingId === company.id ? "animate-spin" : ""} />
                              Recalculate Scores
                            </button>
                          </div>
                        </div>

                        {/* Tab -1: Primary & Secondary Market Buy % + News & Social Media Sentiment */}
                        {activeTab === "buy_sentiment" && (() => {
                          const ba = company.buy_analysis || {}
                          const sent = company.sentiment || {}
                          const buyPct = ba.buy_percentage ?? 50
                          const secPct = ba.secondary_buy_pct ?? 50
                          const priPct = ba.primary_buy_pct ?? 50
                          const pctColor = (v) => v >= 65 ? "#22c55e" : v >= 50 ? "#eab308" : "#ef4444"

                          return (
                            <div className="space-y-5">
                              {/* Top Row: Primary vs Secondary Buy % + Live Market Metrics */}
                              <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
                                {/* Col 1: Buy Percentage Gauges */}
                                <div className="p-5 rounded-2xl border border-white/10 bg-white/[0.02] space-y-4">
                                  <div className="flex items-center justify-between">
                                    <span className="text-xs font-bold text-emerald-400 uppercase tracking-wider font-mono flex items-center gap-1.5">
                                      <Target size={14} /> Buy Conviction (%)
                                    </span>
                                    <span className="px-2 py-0.5 rounded text-[10px] font-mono bg-white/5 text-white/60 border border-white/10">
                                      Phase: {company.ipo_phase || ba.ipo_phase || "LISTED"}
                                    </span>
                                  </div>

                                  <div className="grid grid-cols-2 gap-3 font-mono">
                                    <div className="p-3 rounded-xl bg-black/40 border border-white/10 text-center">
                                      <span className="text-[10px] text-white/50 uppercase font-sans block">Secondary Market</span>
                                      <span className="text-3xl font-extrabold" style={{ color: pctColor(secPct) }}>
                                        {Math.round(secPct)}%
                                      </span>
                                      <span className="text-[10px] font-bold block mt-1 text-white/80 font-sans">
                                        {ba.secondary_action || "WATCH"}
                                      </span>
                                    </div>
                                    <div className="p-3 rounded-xl bg-black/40 border border-white/10 text-center">
                                      <span className="text-[10px] text-white/50 uppercase font-sans block">Primary IPO Apply</span>
                                      <span className="text-3xl font-extrabold" style={{ color: pctColor(priPct) }}>
                                        {Math.round(priPct)}%
                                      </span>
                                      <span className="text-[10px] font-bold block mt-1 text-white/80 font-sans">
                                        {ba.primary_action || ba.action_label || "WATCH"}
                                      </span>
                                    </div>
                                  </div>

                                  <div className="p-3 rounded-xl bg-emerald-950/20 border border-emerald-500/20 text-xs space-y-1.5">
                                    <div className="flex justify-between">
                                      <span className="text-white/60">Suggested Portfolio Allocation:</span>
                                      <span className="font-mono font-bold text-emerald-300">
                                        {ba.suggested_allocation_pct != null ? `${ba.suggested_allocation_pct}% max` : "0%"}
                                      </span>
                                    </div>
                                    <p className="text-[11px] text-white/80 leading-relaxed">{ba.entry_strategy}</p>
                                  </div>
                                </div>

                                {/* Col 2: Component Weights & Live Secondary Price/TA */}
                                <div className="p-5 rounded-2xl border border-white/10 bg-white/[0.02] space-y-4">
                                  <span className="text-xs font-bold text-purple-400 uppercase tracking-wider font-mono flex items-center gap-1.5">
                                    <Activity size={14} /> Secondary Market Drivers
                                  </span>

                                  <div className="space-y-2.5">
                                    <ScoreProgressBar label="Fundamentals & Governance" score={ba.fundamental_component} weight="40%" />
                                    <ScoreProgressBar label="Live Valuation & Margin of Safety" score={ba.valuation_component} weight="25%" />
                                    <ScoreProgressBar label="Technicals & Demand Momentum" score={ba.momentum_component} weight="20%" />
                                    <ScoreProgressBar label="News & Social Media Sentiment" score={ba.sentiment_component} weight="15%" />
                                  </div>

                                  <div className="grid grid-cols-3 gap-2 pt-2 border-t border-white/5 text-center font-mono text-[11px]">
                                    <div className="p-2 rounded-lg bg-black/30">
                                      <span className="text-[9px] text-white/40 block font-sans">LIVE PRICE</span>
                                      <span className="font-bold text-white">
                                        {ba.live_price ? `₹${ba.live_price.toLocaleString("en-IN")}` : `₹${company.current_price ?? "—"}`}
                                      </span>
                                    </div>
                                    <div className="p-2 rounded-lg bg-black/30">
                                      <span className="text-[9px] text-white/40 block font-sans">VS ISSUE</span>
                                      <span className={`font-bold ${(ba.return_vs_issue_pct || 0) >= 0 ? "text-emerald-400" : "text-rose-400"}`}>
                                        {ba.return_vs_issue_pct != null ? `${ba.return_vs_issue_pct > 0 ? "+" : ""}${ba.return_vs_issue_pct}%` : "—"}
                                      </span>
                                    </div>
                                    <div className="p-2 rounded-lg bg-black/30">
                                      <span className="text-[9px] text-white/40 block font-sans">LIVE P/E / RSI</span>
                                      <span className="font-bold text-cyan-300">
                                        {ba.live_pe ? `${ba.live_pe}x` : "N/A"} {ba.rsi_14 ? `/ ${ba.rsi_14}` : ""}
                                      </span>
                                    </div>
                                  </div>
                                </div>

                                {/* Col 3: News & Social Media Sentiment Summary */}
                                <div className="p-5 rounded-2xl border border-white/10 bg-white/[0.02] space-y-4">
                                  <div className="flex items-center justify-between">
                                    <span className="text-xs font-bold text-cyan-400 uppercase tracking-wider font-mono flex items-center gap-1.5">
                                      <MessageSquare size={14} /> News & Social Sentiment
                                    </span>
                                    {sent.buzz_level && (
                                      <span className="px-2 py-0.5 rounded text-[10px] font-mono bg-cyan-500/15 text-cyan-300 border border-cyan-500/30">
                                        BUZZ: {sent.buzz_level}
                                      </span>
                                    )}
                                  </div>

                                  {sent.overall_sentiment_score != null ? (
                                    <>
                                      <div className="grid grid-cols-3 gap-2 font-mono text-center">
                                        <div className="p-2.5 rounded-xl bg-black/40 border border-white/10">
                                          <span className="text-[9px] text-white/40 block font-sans">OVERALL</span>
                                          <span className="text-lg font-bold" style={{ color: pctColor(sent.overall_sentiment_score) }}>
                                            {Math.round(sent.overall_sentiment_score)}
                                          </span>
                                        </div>
                                        <div className="p-2.5 rounded-xl bg-black/40 border border-white/10">
                                          <span className="text-[9px] text-white/40 block font-sans">NEWS ({sent.news_count ?? 0})</span>
                                          <span className="text-lg font-bold text-white">
                                            {sent.news_sentiment_score != null ? Math.round(sent.news_sentiment_score) : "—"}
                                          </span>
                                        </div>
                                        <div className="p-2.5 rounded-xl bg-black/40 border border-white/10">
                                          <span className="text-[9px] text-white/40 block font-sans">SOCIAL ({sent.social_count ?? 0})</span>
                                          <span className="text-lg font-bold text-white">
                                            {sent.social_sentiment_score != null ? Math.round(sent.social_sentiment_score) : "—"}
                                          </span>
                                        </div>
                                      </div>

                                      <p className="text-[11px] text-white/80 leading-relaxed bg-black/30 p-2.5 rounded-xl border border-white/5">
                                        {sent.summary}
                                      </p>

                                      {sent.sources_used?.length > 0 && (
                                        <div className="flex flex-wrap gap-1">
                                          {sent.sources_used.map((src, idx) => (
                                            <span key={idx} className="px-2 py-0.5 rounded bg-white/5 text-[10px] text-white/60 font-mono">
                                              {src}
                                            </span>
                                          ))}
                                        </div>
                                      )}
                                    </>
                                  ) : (
                                    <div className="p-4 rounded-xl bg-black/30 border border-white/5 text-center space-y-2">
                                      <p className="text-xs text-white/60">
                                        Live Google News &amp; Reddit/Stocktwits sentiment has not been fetched for this IPO yet.
                                      </p>
                                      <button
                                        onClick={(e) => handleAnalyzeCompany(e, company.id)}
                                        disabled={analyzingId === company.id}
                                        className="px-3 py-1.5 rounded-lg text-xs font-semibold bg-cyan-600/25 hover:bg-cyan-600/40 text-cyan-300 border border-cyan-500/30 inline-flex items-center gap-1.5 cursor-pointer"
                                      >
                                        <Newspaper size={12} /> Fetch Live News, Social &amp; Secondary Price
                                      </button>
                                    </div>
                                  )}
                                </div>
                              </div>

                              {/* Bottom Row: Drivers & Sample News/Social Feed */}
                              <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                                <div className="p-4 rounded-xl border border-white/10 bg-white/[0.02] space-y-2">
                                  <span className="text-[11px] font-mono uppercase text-white/50 block">Buy-% Signal Drivers</span>
                                  {ba.reasons_for?.map((r, i) => (
                                    <div key={`for-${i}`} className="text-xs text-emerald-300 bg-emerald-950/20 px-2.5 py-1.5 rounded-lg border border-emerald-500/20">
                                      + {r}
                                    </div>
                                  ))}
                                  {ba.reasons_against?.map((r, i) => (
                                    <div key={`ag-${i}`} className="text-xs text-rose-300 bg-rose-950/20 px-2.5 py-1.5 rounded-lg border border-rose-500/20">
                                      - {r}
                                    </div>
                                  ))}
                                </div>

                                <div className="p-4 rounded-xl border border-white/10 bg-white/[0.02] space-y-2">
                                  <span className="text-[11px] font-mono uppercase text-white/50 block">
                                    Recent News &amp; Social Media Posts ({sent.sample_items?.length || 0})
                                  </span>
                                  {sent.sample_items?.length > 0 ? (
                                    <div className="space-y-1.5 max-h-48 overflow-y-auto pr-1">
                                      {sent.sample_items.map((item, i) => (
                                        <a
                                          key={i}
                                          href={item.link || "#"}
                                          target="_blank"
                                          rel="noreferrer"
                                          className="block p-2 rounded-lg bg-black/30 hover:bg-white/5 border border-white/5 transition-colors"
                                        >
                                          <div className="flex items-center justify-between gap-2 text-[10px] font-mono mb-0.5">
                                            <span className={item.channel === "social" ? "text-cyan-400" : "text-purple-400"}>
                                              [{item.channel === "social" ? "SOCIAL" : "NEWS"}] {item.source}
                                            </span>
                                            {item.sentiment_score != null && (
                                              <span style={{ color: pctColor(item.sentiment_score) }}>
                                                {Math.round(item.sentiment_score)}/100
                                              </span>
                                            )}
                                          </div>
                                          <div className="text-xs text-white/85 line-clamp-2">{item.title}</div>
                                        </a>
                                      ))}
                                    </div>
                                  ) : (
                                    <div className="text-xs text-white/40 py-4 text-center">
                                      Click &ldquo;Refresh Live Price &amp; Social&rdquo; above to pull live Google News RSS &amp; Reddit chatter.
                                    </div>
                                  )}
                                </div>
                              </div>
                            </div>
                          )
                        })()}

                        {/* Tab 0: Listing Day Decision & Strategy */}
                        {activeTab === "listing_day" && (
                          <div className="space-y-6">
                            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
                              {/* Col 1: Verdict & Action Plan */}
                              <div className="p-5 rounded-2xl border border-white/10 bg-white/[0.02] space-y-4">
                                <div className="flex items-center justify-between">
                                  <span className="text-xs font-bold text-cyan-400 uppercase tracking-wider font-mono flex items-center gap-1.5">
                                    <Zap size={14} /> Listing Day Strategy Verdict
                                  </span>
                                  <ListingDayDecisionPill decision={company.ipo_summary?.listing_day_decision} />
                                </div>

                                <div className="p-4 rounded-xl bg-black/40 border border-white/5 space-y-2">
                                  <span className="text-[11px] text-white/40 uppercase font-mono block">Recommended Action</span>
                                  <p className="text-white font-bold text-sm leading-relaxed">
                                    {company.ipo_summary?.listing_day_decision === "STRONG SETUP"
                                      ? "BUY / ACCUMULATE ON DAY 1: Company exhibits sound fundamental strength, institutional subscription dominance, and clean float structure without extreme overheating."
                                      : company.ipo_summary?.listing_day_decision === "WAIT FOR DIP"
                                        ? "WAIT FOR DIP / POST-LISTING COOLING: Business fundamentals are attractive, but extreme opening premium (>60%) exposes fresh buyers to institutional profit taking. Wait for 5-10 day base formation."
                                        : company.ipo_summary?.listing_day_decision === "MOMENTUM TRADE"
                                          ? "MOMENTUM TRADE ONLY (STRICT STOP-LOSS): Driven by speculative frenzy or high retail demand. Not an investment buy; only trade with a strict stop-loss and trailing profit targets."
                                          : "AVOID ON LISTING DAY: High supply overhang (promoter/PE exit via OFS) or weak cash conversion poses high capital impairment risk."}
                                  </p>
                                </div>

                                <div className="space-y-2 text-xs">
                                  <span className="text-[10px] uppercase font-mono text-white/40 block">Key Listing Day Drivers</span>
                                  <div className="flex items-center justify-between p-2 rounded-lg bg-white/[0.02] border border-white/5">
                                    <span className="text-white/70">Segment & Exchange:</span>
                                    <span className="font-bold text-white font-mono">{company.segment || "Mainboard"} ({company.exchange})</span>
                                  </div>
                                  <div className="flex items-center justify-between p-2 rounded-lg bg-white/[0.02] border border-white/5">
                                    <span className="text-white/70">Issue Price:</span>
                                    <span className="font-bold text-white font-mono">₹{company.ipo_summary?.issue_price}</span>
                                  </div>
                                  <div className="flex items-center justify-between p-2 rounded-lg bg-white/[0.02] border border-white/5">
                                    <span className="text-white/70">Listing Day Return:</span>
                                    <ListingBadge pct={company.ipo_summary?.listing_gain_loss_pct} />
                                  </div>
                                  {company.ipo_summary?.lot_size && (
                                    <div className="flex items-center justify-between p-2 rounded-lg bg-white/[0.02] border border-white/5">
                                      <span className="text-white/70">Lot Size (Min 1 Lot):</span>
                                      <span className="font-bold text-emerald-400 font-mono">{company.ipo_summary.lot_size.toLocaleString("en-IN")} Shares (~₹{((company.ipo_summary?.issue_price || 0) * company.ipo_summary.lot_size).toLocaleString("en-IN")})</span>
                                    </div>
                                  )}
                                </div>
                              </div>

                              {/* Col 2: Demand & Float Overhang Audit */}
                              <div className="p-5 rounded-2xl border border-white/10 bg-white/[0.02] space-y-4">
                                <span className="text-xs font-bold text-purple-400 uppercase tracking-wider font-mono flex items-center gap-1.5">
                                  <BarChart3 size={14} /> Subscription & Float Overhang
                                </span>

                                <div className="space-y-3">
                                  <div>
                                    <div className="flex justify-between text-xs mb-1">
                                      <span className="text-white/70">Total Subscription</span>
                                      <span className="font-bold text-white font-mono">{company.ipo_summary?.subscription_total ? `${company.ipo_summary.subscription_total.toFixed(1)}x` : "N/A"}</span>
                                    </div>
                                    <div className="w-full h-1.5 rounded-full bg-white/10 overflow-hidden">
                                      <div className="h-full bg-purple-500 rounded-full" style={{ width: `${Math.min(100, (company.ipo_summary?.subscription_total || 0) / 2)}%` }} />
                                    </div>
                                  </div>

                                  <div>
                                    <div className="flex justify-between text-xs mb-1">
                                      <span className="text-white/70">QIB Institutional</span>
                                      <span className="font-bold text-indigo-400 font-mono">{company.ipo_summary?.subscription_qib ? `${company.ipo_summary.subscription_qib.toFixed(1)}x` : "N/A"}</span>
                                    </div>
                                    <div className="w-full h-1.5 rounded-full bg-white/10 overflow-hidden">
                                      <div className="h-full bg-indigo-500 rounded-full" style={{ width: `${Math.min(100, (company.ipo_summary?.subscription_qib || 0) / 2)}%` }} />
                                    </div>
                                  </div>

                                  <div>
                                    <div className="flex justify-between text-xs mb-1">
                                      <span className="text-white/70">NII / HNI</span>
                                      <span className="font-bold text-cyan-400 font-mono">{company.ipo_summary?.subscription_nii ? `${company.ipo_summary.subscription_nii.toFixed(1)}x` : "N/A"}</span>
                                    </div>
                                    <div className="w-full h-1.5 rounded-full bg-white/10 overflow-hidden">
                                      <div className="h-full bg-cyan-500 rounded-full" style={{ width: `${Math.min(100, (company.ipo_summary?.subscription_nii || 0) / 2)}%` }} />
                                    </div>
                                  </div>

                                  <div>
                                    <div className="flex justify-between text-xs mb-1">
                                      <span className="text-white/70">Retail Public</span>
                                      <span className="font-bold text-amber-400 font-mono">{company.ipo_summary?.subscription_retail ? `${company.ipo_summary.subscription_retail.toFixed(1)}x` : "N/A"}</span>
                                    </div>
                                    <div className="w-full h-1.5 rounded-full bg-white/10 overflow-hidden">
                                      <div className="h-full bg-amber-500 rounded-full" style={{ width: `${Math.min(100, (company.ipo_summary?.subscription_retail || 0) / 2)}%` }} />
                                    </div>
                                  </div>
                                </div>

                                <div className="pt-2 border-t border-white/5 space-y-1 text-xs">
                                  <div className="flex justify-between">
                                    <span className="text-white/50">Fresh Capital Infusion:</span>
                                    <span className="font-mono text-emerald-400 font-semibold">{company.ipo_summary?.fresh_issue_cr ? `₹${company.ipo_summary.fresh_issue_cr} Cr` : "—"}</span>
                                  </div>
                                  <div className="flex justify-between">
                                    <span className="text-white/50">OFS Promoter Exit:</span>
                                    <span className="font-mono text-rose-400 font-semibold">{company.ipo_summary?.ofs_cr ? `₹${company.ipo_summary.ofs_cr} Cr` : "—"}</span>
                                  </div>
                                </div>
                              </div>

                              {/* Col 3: Dual Engine Score Convergence */}
                              <div className="p-5 rounded-2xl border border-white/10 bg-white/[0.02] space-y-4">
                                <span className="text-xs font-bold text-emerald-400 uppercase tracking-wider font-mono flex items-center gap-1.5">
                                  <Shield size={14} /> Dual-Engine Research Check
                                </span>

                                <div className="p-3 rounded-xl bg-black/30 border border-white/5 space-y-2">
                                  <div className="flex justify-between items-center text-xs">
                                    <span className="text-white/70">Engine A: Fundamental Quality</span>
                                    <span className="font-mono font-bold text-purple-400">{sc.fundamental_quality != null ? `${Math.round(sc.fundamental_quality)}/100` : "N/A"}</span>
                                  </div>
                                  <div className="flex justify-between items-center text-xs">
                                    <span className="text-white/70">Valuation Score</span>
                                    <span className="font-mono font-bold text-indigo-400">{sc.valuation != null ? `${Math.round(sc.valuation)}/100` : "N/A"}</span>
                                  </div>
                                  <div className="flex justify-between items-center text-xs">
                                    <span className="text-white/70">Risk Score</span>
                                    <span className="font-mono font-bold" style={{ color: sc.risk <= 25 ? "#22c55e" : sc.risk <= 45 ? "#eab308" : "#ef4444" }}>
                                      {sc.risk != null ? `${Math.round(sc.risk)}/100` : "N/A"}
                                    </span>
                                  </div>
                                  <div className="flex justify-between items-center text-xs">
                                    <span className="text-white/70">Data Confidence</span>
                                    <span className="font-mono font-bold text-cyan-400">{sc.confidence != null ? `${Math.round(sc.confidence)}/100` : "N/A"}</span>
                                  </div>
                                </div>

                                <div className="p-3 rounded-xl bg-purple-950/20 border border-purple-500/20 text-xs space-y-1">
                                  <span className="text-[10px] text-purple-300 uppercase font-mono block">Chittorgarh-Style Takeaway</span>
                                  <p className="text-white/80 leading-relaxed text-[11px]">
                                    {company.segment === "SME"
                                      ? "SME IPOs exhibit 100%+ swings and circuit lock-ins with high lot sizes. Only participate if retail allocation matches your risk appetite and the issue is not 100% OFS."
                                      : "Mainboard IPO listing day decisions should balance initial listing gains against long-term fundamental quality to avoid getting trapped in post-pop selloffs."}
                                  </p>
                                </div>
                              </div>
                            </div>
                          </div>
                        )}

                        {/* Tab 1: Scoring Breakdown & Explainability */}
                        {activeTab === "scores" && (
                          <div className="space-y-6">
                            {/* Section 43 Dashboard View */}
                            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
                              {/* Left Column: 10 Independent Scores */}
                              <div className="p-4 rounded-xl border border-white/10 bg-white/[0.02] space-y-3">
                                <h4 className="text-xs font-bold text-purple-400 uppercase tracking-wider flex items-center gap-2">
                                  <Gauge size={14} /> Core 10 Independent Scores
                                </h4>

                                <div className="space-y-2.5 pt-1">
                                  <ScoreProgressBar label="Final Research Score" score={sc.final_research_score} color={scoreColor} />
                                  <ScoreProgressBar label="Fundamental Quality" score={sc.fundamental_quality} weight="50%" />
                                  <ScoreProgressBar label="Business Quality" score={sc.business_quality} weight="15%" />
                                  <ScoreProgressBar label="Valuation Score" score={sc.valuation} weight="15%" />
                                  <ScoreProgressBar label="Governance Score" score={sc.governance} weight="10%" />
                                  <ScoreProgressBar label="IPO Quality Score" score={sc.ipo_quality} weight="10%" />

                                  <div className="pt-2 border-t border-white/10 space-y-2.5">
                                    <ScoreProgressBar
                                      label="Risk Score (Higher = More Risk)"
                                      score={sc.risk}
                                      color={sc.risk > 50 ? "#ef4444" : sc.risk > 30 ? "#eab308" : "#22c55e"}
                                    />
                                    <ScoreProgressBar label="Confidence Score" score={sc.confidence} color="#818cf8" />
                                    <ScoreProgressBar label="Investment Setup Score" score={sc.investment_setup} color="#06b6d4" />
                                    <ScoreProgressBar label="Score Stability" score={sc.stability} color="#94a3b8" />
                                  </div>
                                </div>
                              </div>

                              {/* Middle Column: Fundamental Sub-Components */}
                              <div className="p-4 rounded-xl border border-white/10 bg-white/[0.02] space-y-3">
                                <h4 className="text-xs font-bold text-indigo-400 uppercase tracking-wider flex items-center gap-2">
                                  <Layers size={14} /> Fundamental Breakdown
                                </h4>
                                <p className="text-[11px] text-white/50">
                                  Normalized sub-scores feeding the 50% Fundamental Quality Score:
                                </p>

                                <div className="space-y-2.5 pt-1">
                                  <ScoreProgressBar label="Growth Score" score={sc.growth} weight="30%" />
                                  <ScoreProgressBar label="Profitability Score" score={sc.profitability} weight="30%" />
                                  <ScoreProgressBar label="Cash Flow Quality" score={sc.cash_flow} weight="20%" />
                                  <ScoreProgressBar label="Balance Sheet Strength" score={sc.balance_sheet} weight="20%" />
                                  <ScoreProgressBar label="Moat Assessment" score={sc.moat} weight="Internal" color="#ec4899" />
                                </div>

                                <div className="p-3 rounded-lg bg-white/[0.03] border border-white/5 text-xs space-y-1.5 mt-3">
                                  <div className="flex justify-between text-white/60">
                                    <span>Investment Setup:</span>
                                    <span className="font-bold text-white font-mono">{sc.investment_setup}/100</span>
                                  </div>
                                  <div className="text-[10px] text-white/40">
                                    Combines fundamentals (35%), business (20%), valuation (25%), governance (10%), and risk quality (10%).
                                  </div>
                                </div>
                              </div>

                              {/* Right Column: Score History Trajectory */}
                              <div className="p-4 rounded-xl border border-white/10 bg-white/[0.02] space-y-3">
                                <h4 className="text-xs font-bold text-cyan-400 uppercase tracking-wider flex items-center gap-2">
                                  <History size={14} /> Score Trajectory & Audit Log
                                </h4>

                                {scoreHistories[company.id]?.length > 0 ? (
                                  <div className="space-y-2 max-h-[220px] overflow-y-auto pr-1">
                                    {scoreHistories[company.id].map(hist => (
                                      <div key={hist.id} className="p-2.5 rounded-lg bg-white/[0.03] border border-white/5 text-xs space-y-1">
                                        <div className="flex justify-between items-center">
                                          <span className="font-mono text-purple-400 font-bold">{hist.final_score} / 100</span>
                                          <span className="text-[10px] text-white/40">{new Date(hist.recorded_at).toLocaleDateString()}</span>
                                        </div>
                                        <div className="text-[11px] text-white/60 flex items-center gap-1.5">
                                          <span>Change:</span>
                                          <span className={hist.change >= 0 ? "text-green-400 font-bold" : "text-red-400 font-bold"}>
                                            {hist.change >= 0 ? `+${hist.change}` : hist.change}
                                          </span>
                                          <span className="text-[10px] text-white/40 ml-auto">v{hist.scoring_model_version}</span>
                                        </div>
                                      </div>
                                    ))}
                                  </div>
                                ) : (
                                  <div className="text-xs text-white/40 py-8 text-center">Initial baseline score snapshot recorded.</div>
                                )}
                              </div>
                            </div>

                            {/* Explainability Factors & Warnings */}
                            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                              {/* Positive Factors */}
                              <div className="p-4 rounded-xl border border-green-500/20 bg-green-500/[0.02] space-y-3">
                                <h4 className="text-xs font-bold text-green-400 uppercase tracking-wider flex items-center gap-1.5">
                                  <CheckCircle2 size={14} /> Identified Positive Strengths
                                </h4>
                                {sc.positive_factors?.length > 0 ? (
                                  <ul className="space-y-1.5 text-xs text-white/80">
                                    {sc.positive_factors.map((f, i) => (
                                      <li key={i} className="flex items-start gap-2">
                                        <span className="text-green-400 font-bold leading-none mt-1">+</span>
                                        <span>{f}</span>
                                      </li>
                                    ))}
                                  </ul>
                                ) : (
                                  <div className="text-xs text-white/40">No prominent strengths identified.</div>
                                )}
                              </div>

                              {/* Warnings & Risk Flags */}
                              <div className="p-4 rounded-xl border border-amber-500/20 bg-amber-500/[0.02] space-y-3">
                                <h4 className="text-xs font-bold text-amber-400 uppercase tracking-wider flex items-center gap-1.5">
                                  <AlertTriangle size={14} /> Critical Warnings & Risk Factors
                                </h4>
                                {sc.warnings?.length > 0 || sc.negative_factors?.length > 0 ? (
                                  <ul className="space-y-1.5 text-xs text-white/80">
                                    {sc.warnings?.map((w, i) => (
                                      <li key={`w-${i}`} className="flex items-start gap-2 text-amber-300">
                                        <span className="font-bold leading-none mt-1">⚠</span>
                                        <span>{w}</span>
                                      </li>
                                    ))}
                                    {sc.negative_factors?.map((n, i) => (
                                      <li key={`n-${i}`} className="flex items-start gap-2 text-white/70">
                                        <span className="text-red-400 font-bold leading-none mt-1">-</span>
                                        <span>{n}</span>
                                      </li>
                                    ))}
                                  </ul>
                                ) : (
                                  <div className="text-xs text-white/40">No critical risk flags or accounting warnings triggered.</div>
                                )}
                              </div>
                            </div>
                          </div>
                        )}

                        {/* Tab 2: Financial Statements & Ratios */}
                        {activeTab === "financials" && (
                          <div className="space-y-4">
                            {financials[company.id]?.periods?.length > 0 ? (
                              <div className="overflow-x-auto rounded-xl border border-white/10">
                                <table className="w-full text-left text-xs">
                                  <thead className="bg-white/5 text-white/60 font-semibold border-b border-white/10">
                                    <tr>
                                      <th className="p-3">Metric</th>
                                      {financials[company.id].periods.map(p => (
                                        <th key={p.period_end_date} className="p-3 font-mono text-white text-right">
                                          {p.fiscal_year} ({p.period_end_date})
                                        </th>
                                      ))}
                                    </tr>
                                  </thead>
                                  <tbody className="divide-y divide-white/5 font-mono text-white/80">
                                    <tr>
                                      <td className="p-3 text-white font-sans font-medium">Revenue</td>
                                      {financials[company.id].periods.map(p => (
                                        <td key={p.period_end_date} className="p-3 text-right">{formatCr(p.income_statement.revenue)}</td>
                                      ))}
                                    </tr>
                                    <tr>
                                      <td className="p-3 text-white font-sans font-medium">EBITDA</td>
                                      {financials[company.id].periods.map(p => (
                                        <td key={p.period_end_date} className="p-3 text-right">{formatCr(p.income_statement.ebitda)}</td>
                                      ))}
                                    </tr>
                                    <tr>
                                      <td className="p-3 text-white font-sans font-medium">PAT (Net Profit)</td>
                                      {financials[company.id].periods.map(p => (
                                        <td key={p.period_end_date} className="p-3 text-right">{formatCr(p.income_statement.pat)}</td>
                                      ))}
                                    </tr>
                                    <tr>
                                      <td className="p-3 text-white font-sans font-medium">Operating Cash Flow (CFO)</td>
                                      {financials[company.id].periods.map(p => (
                                        <td key={p.period_end_date} className="p-3 text-right">{formatCr(p.cash_flow.cfo)}</td>
                                      ))}
                                    </tr>
                                    <tr>
                                      <td className="p-3 text-white font-sans font-medium">Free Cash Flow (FCF)</td>
                                      {financials[company.id].periods.map(p => (
                                        <td key={p.period_end_date} className="p-3 text-right" style={{ color: p.cash_flow.fcf >= 0 ? "#22c55e" : "#ef4444" }}>
                                          {formatCr(p.cash_flow.fcf)}
                                        </td>
                                      ))}
                                    </tr>
                                    <tr className="bg-white/[0.02]">
                                      <td className="p-3 text-purple-400 font-sans font-semibold">ROCE</td>
                                      {financials[company.id].periods.map(p => (
                                        <td key={p.period_end_date} className="p-3 text-right font-bold text-white">{formatNum(p.ratios.roce, "%")}</td>
                                      ))}
                                    </tr>
                                    <tr className="bg-white/[0.02]">
                                      <td className="p-3 text-purple-400 font-sans font-semibold">ROE</td>
                                      {financials[company.id].periods.map(p => (
                                        <td key={p.period_end_date} className="p-3 text-right font-bold text-white">{formatNum(p.ratios.roe, "%")}</td>
                                      ))}
                                    </tr>
                                    <tr>
                                      <td className="p-3 text-white font-sans font-medium">Debt to Equity</td>
                                      {financials[company.id].periods.map(p => (
                                        <td key={p.period_end_date} className="p-3 text-right">{formatNum(p.ratios.debt_to_equity, "x")}</td>
                                      ))}
                                    </tr>
                                    <tr>
                                      <td className="p-3 text-white font-sans font-medium">CFO / PAT Conversion</td>
                                      {financials[company.id].periods.map(p => (
                                        <td key={p.period_end_date} className="p-3 text-right">{formatNum(p.ratios.cfo_to_pat, "%")}</td>
                                      ))}
                                    </tr>
                                    <tr>
                                      <td className="p-3 text-white font-sans font-medium">Receivable Days (DSO)</td>
                                      {financials[company.id].periods.map(p => (
                                        <td key={p.period_end_date} className="p-3 text-right">{formatNum(p.ratios.receivable_days, "d")}</td>
                                      ))}
                                    </tr>
                                  </tbody>
                                </table>
                              </div>
                            ) : (
                              <div className="text-xs text-white/40 py-8 text-center">Loading period financials...</div>
                            )}
                          </div>
                        )}

                        {/* Tab 3: IPO Details & Shareholding */}
                        {activeTab === "ipo" && (
                          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                            <div className="p-4 rounded-xl border border-white/10 bg-white/[0.02] space-y-3">
                              <h4 className="text-xs font-bold text-white uppercase tracking-wider">Issue Characteristics</h4>
                              <div className="space-y-2 text-xs divide-y divide-white/5">
                                <div className="flex justify-between py-1">
                                  <span className="text-white/60">Issue Price</span>
                                  <span className="text-white font-mono">₹{company.ipo_summary?.issue_price}</span>
                                </div>
                                <div className="flex justify-between py-1">
                                  <span className="text-white/60">Listing Price</span>
                                  <span className="text-white font-mono">₹{company.ipo_summary?.listing_price}</span>
                                </div>
                                <div className="flex justify-between py-1">
                                  <span className="text-white/60">Issue Size</span>
                                  <span className="text-white font-mono">{formatCr(company.ipo_summary?.issue_size_cr)}</span>
                                </div>
                                <div className="flex justify-between py-1">
                                  <span className="text-white/60">Total Subscription</span>
                                  <span className="text-purple-400 font-mono font-bold">{company.ipo_summary?.subscription_total}x</span>
                                </div>
                              </div>
                            </div>

                            <div className="p-4 rounded-xl border border-white/10 bg-white/[0.02] space-y-3">
                              <h4 className="text-xs font-bold text-white uppercase tracking-wider">Business Description</h4>
                              <p className="text-xs text-white/70 leading-relaxed">
                                {company.business_description || "Comprehensive Indian mainboard listed entity with multi-year audited operating track record."}
                              </p>
                            </div>
                          </div>
                        )}

                        {/* Tab 4: Point-in-Time Backtest */}
                        {activeTab === "backtest" && (
                          <div className="p-4 rounded-xl border border-white/10 bg-white/[0.02] space-y-4">
                            <div>
                              <h4 className="text-xs font-bold text-cyan-400 uppercase tracking-wider flex items-center gap-1.5">
                                <Clock size={14} /> Point-in-Time Backtesting Simulator
                              </h4>
                              <p className="text-xs text-white/50 mt-1">
                                Simulate what the scoring engine would have produced on a specific historical decision date.
                                Strictly guarantees zero data leakage from future financial statements or prices.
                              </p>
                            </div>

                            <div className="flex items-center gap-3">
                              <input
                                type="date"
                                value={backtestDate}
                                onChange={e => setBacktestDate(e.target.value)}
                                className="bg-white/5 rounded-xl py-1.5 px-3 text-xs text-white border border-white/10 focus:outline-none"
                              />
                              <button
                                onClick={() => handleRunBacktest(company.id)}
                                disabled={backtestingLoading}
                                className="px-4 py-1.5 rounded-xl text-xs font-semibold bg-cyan-600 hover:bg-cyan-500 text-white transition-all flex items-center gap-1.5"
                              >
                                {backtestingLoading ? "Simulating..." : "Run Backtest"}
                              </button>
                            </div>

                            {backtestResults[company.id] && (
                              <div className="p-4 rounded-xl bg-black/40 border border-cyan-500/30 space-y-3 font-mono text-xs">
                                <div className="flex justify-between items-center text-cyan-300 font-bold border-b border-white/10 pb-2">
                                  <span>Simulated Decision Date: {backtestResults[company.id].decision_date}</span>
                                  <span>Periods Included: {backtestResults[company.id].periods_used_count}</span>
                                </div>
                                <div className="grid grid-cols-2 md:grid-cols-4 gap-3 pt-2">
                                  <div>
                                    <span className="text-white/40 block text-[10px]">HISTORICAL SCORE</span>
                                    <span className="text-base font-bold text-white">
                                      {backtestResults[company.id].scores.final_research_score} / 100
                                    </span>
                                  </div>
                                  <div>
                                    <span className="text-white/40 block text-[10px]">STATUS THEN</span>
                                    <span className="text-xs font-bold text-cyan-400">
                                      {backtestResults[company.id].research_status}
                                    </span>
                                  </div>
                                  <div>
                                    <span className="text-white/40 block text-[10px]">RISK SCORE</span>
                                    <span className="text-xs font-bold text-white">
                                      {backtestResults[company.id].scores.risk_score}
                                    </span>
                                  </div>
                                  <div>
                                    <span className="text-white/40 block text-[10px]">CONFIDENCE</span>
                                    <span className="text-xs font-bold text-white">
                                      {backtestResults[company.id].scores.confidence_score}
                                    </span>
                                  </div>
                                </div>
                              </div>
                            )}
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                )
              })}
            </div>
          )}
        </>
      ) : (
        /* Engine B Momentum & Short-Term Opportunity View (Going to List + Last 3 Listed) */
        <div className="space-y-6">
          {/* Engine B Hero Banner */}
          <div className="p-5 rounded-2xl bg-gradient-to-r from-cyan-950/40 via-blue-950/30 to-purple-950/20 border border-cyan-500/30 space-y-4 shadow-xl">
            <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
              <div>
                <div className="flex items-center gap-2">
                  <span className="px-2.5 py-1 rounded-lg text-xs font-bold bg-cyan-500/20 text-cyan-300 border border-cyan-400/30 flex items-center gap-1.5">
                    <Zap size={13} className="text-cyan-400" /> Engine B • Active &amp; Recent Slate
                  </span>
                  <span className="text-xs text-white/50 font-mono">
                    {momentumBenchmark?.cohort_rule || "Going to List + Last 3 Listed"}
                  </span>
                </div>
                <h2 className="text-xl font-display font-bold text-white mt-1.5">
                  Short-Term Momentum &amp; Opportunity Prediction Engine
                </h2>
                <p className="text-xs text-white/60 mt-1 max-w-3xl">
                  Evaluates strictly IPOs going to list and the last 3 listed IPOs using issue structure, QIB/retail demand, live market/sector regime, Buy %, and point-in-time historical analogues.
                </p>
              </div>

              <div className="flex items-center gap-2 shrink-0">
                <button
                  onClick={fetchMomentumBenchmark}
                  disabled={momentumLoading}
                  className="px-3.5 py-2 rounded-xl text-xs font-semibold bg-cyan-600 hover:bg-cyan-500 text-white flex items-center gap-1.5 transition-all shadow-md shadow-cyan-600/20"
                >
                  <RefreshCw size={13} className={momentumLoading ? "animate-spin" : ""} />
                  {momentumLoading ? "Evaluating..." : "Refresh Active Engine B"}
                </button>
              </div>
            </div>

            {/* Dynamic Active Cohort Strip */}
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3 pt-2 border-t border-white/10">
              <div className="p-3 rounded-xl bg-white/[0.02] border border-white/5">
                <span className="text-white/40 block text-[10px] uppercase font-mono">Going to List / Open</span>
                <span className="text-lg font-bold text-amber-300 font-mono">
                  {momentumBenchmark?.counts?.going_to_list ?? 0}
                  {momentumBenchmark?.counts?.running_open ? ` (${momentumBenchmark.counts.running_open} Open)` : ""}
                </span>
                <span className="text-[10px] text-white/50 block">Plus Last {momentumBenchmark?.counts?.last_listed ?? 3} Listed</span>
              </div>
              <div className="p-3 rounded-xl bg-white/[0.02] border border-white/5">
                <span className="text-white/40 block text-[10px] uppercase font-mono">Avg Momentum Score</span>
                <span className="text-lg font-bold text-cyan-400 font-mono">
                  {momentumBenchmark?.cohort_summary?.avg_momentum_score ?? "—"}/100
                </span>
                <span className="text-[10px] text-white/50 block">
                  {momentumBenchmark?.cohort_summary?.high_momentum_count ?? 0} High Momentum (&ge;65)
                </span>
              </div>
              <div className="p-3 rounded-xl bg-white/[0.02] border border-white/5">
                <span className="text-white/40 block text-[10px] uppercase font-mono">Avg Buy Conviction</span>
                <span className="text-lg font-bold text-emerald-400 font-mono">
                  {momentumBenchmark?.cohort_summary?.avg_buy_pct != null ? `${momentumBenchmark.cohort_summary.avg_buy_pct}%` : "—"}
                </span>
                <span className="text-[10px] text-white/50 block">Primary &amp; Secondary Combined</span>
              </div>
              <div className="p-3 rounded-xl bg-white/[0.02] border border-white/5">
                <span className="text-white/40 block text-[10px] uppercase font-mono">Live Market Regime</span>
                <span className="text-sm font-bold text-white block mt-1 font-mono">
                  {momentumBenchmark?.market_regime?.market_regime || "NEUTRAL"}
                </span>
                <span className="text-[10px] text-white/50 block">
                  VIX: {momentumBenchmark?.market_regime?.india_vix ?? "N/A"} • Point-in-Time
                </span>
              </div>
            </div>
          </div>

          {/* Active Table & Deep-Dive Layout */}
          {momentumLoading && !momentumBenchmark ? (
            <div className="p-12 text-center text-white/40 flex flex-col items-center justify-center gap-2">
              <RefreshCw size={24} className="animate-spin text-cyan-400" />
              <span>Evaluating going-to-list &amp; last 3 listed IPOs...</span>
            </div>
          ) : momentumBenchmark ? (
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
              {/* Left Column: Going to List + Last 3 Listed Dual Engine Table */}
              <div className="lg:col-span-8 space-y-3">
                <div className="p-4 rounded-2xl bg-white/[0.02] border border-white/10 overflow-hidden space-y-3">
                  <div className="flex items-center justify-between">
                    <h3 className="text-sm font-bold text-white flex items-center gap-2">
                      <Target size={15} className="text-cyan-400" />
                      Dual-Engine Evaluation: Going to List + Last 3 Listed ({momentumBenchmark.evaluations.length})
                    </h3>
                    <span className="text-[11px] text-white/40 font-mono">Click any row to inspect deep-dive</span>
                  </div>

                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead className="bg-white/5 text-white/50 text-[10px] uppercase font-mono">
                        <tr>
                          <th className="p-2.5">Company &amp; Phase</th>
                          <th className="p-2.5 text-center">Engine A</th>
                          <th className="p-2.5 text-center">Engine B</th>
                          <th className="p-2.5 text-center">Buy %</th>
                          <th className="p-2.5">Momentum Status</th>
                          <th className="p-2.5 text-center">Pred &gt;20%</th>
                          <th className="p-2.5 text-right">Return / GMP</th>
                          <th className="p-2.5 text-right">Action</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-white/5 font-mono">
                        {momentumBenchmark.evaluations.map((item) => {
                          const f = item.features
                          const m = item.momentum
                          const o = item.outcomes || {}
                          const ba = item.buy_analysis || {}
                          const isSelected = selectedMomentumIpo?.features?.record_id === f.record_id
                          const ret = o.return_vs_issue_pct ?? o.return_30d_pct
                          const retColor = ret == null ? "text-white/50" : ret >= 20.0 ? "text-emerald-400 font-bold" : ret > 0 ? "text-emerald-300" : "text-rose-400"
                          const buyPct = ba.buy_percentage

                          return (
                            <tr
                              key={f.record_id}
                              onClick={() => setSelectedMomentumIpo(item)}
                              className={`cursor-pointer transition-colors ${isSelected ? "bg-cyan-950/40 border-l-2 border-cyan-400" : "hover:bg-white/[0.03]"
                                }`}
                            >
                              <td className="p-2.5">
                                <div className="flex items-center gap-1.5 flex-wrap">
                                  <span className="text-white font-sans font-semibold">{f.company}</span>
                                  {item.is_running ? (
                                    <span className="px-1.5 py-0.5 rounded text-[9px] font-bold bg-emerald-500/20 text-emerald-300 border border-emerald-500/40">OPEN</span>
                                  ) : item.is_upcoming ? (
                                    <span className="px-1.5 py-0.5 rounded text-[9px] font-bold bg-amber-500/20 text-amber-300 border border-amber-500/40">UPCOMING</span>
                                  ) : (
                                    <span className="px-1.5 py-0.5 rounded text-[9px] font-bold bg-white/10 text-white/60">LISTED</span>
                                  )}
                                </div>
                                <div className="text-[10px] text-white/40 font-sans">
                                  {item.segment} • {f.sector} • {item.listing_date || f.decision_date}
                                </div>
                              </td>
                              <td className="p-2.5 text-center">
                                <span className="font-bold text-purple-400">{f.fundamental_quality_score != null ? Math.round(f.fundamental_quality_score) : "N/A"}</span>
                              </td>
                              <td className="p-2.5 text-center">
                                <span className={`font-bold text-base ${m.momentum_score >= 65 ? "text-cyan-400" : "text-amber-400"}`}>
                                  {m.momentum_score}
                                </span>
                              </td>
                              <td className="p-2.5 text-center">
                                <span
                                  className="font-bold"
                                  style={{ color: buyPct >= 65 ? "#22c55e" : buyPct >= 50 ? "#eab308" : "#ef4444" }}
                                >
                                  {buyPct != null ? `${Math.round(buyPct)}%` : "—"}
                                </span>
                              </td>
                              <td className="p-2.5 font-sans">
                                <StatusPill status={m.research_status} />
                              </td>
                              <td className="p-2.5 text-center text-cyan-300 font-bold">
                                {m.likelihood_30d_20_plus}%
                              </td>
                              <td className={`p-2.5 text-right ${retColor}`}>
                                {ret != null ? `${ret > 0 ? "+" : ""}${ret}%` : item.gmp != null ? `GMP ₹${item.gmp}` : "Pre-List"}
                              </td>
                              <td className="p-2.5 text-right font-sans">
                                <button
                                  onClick={(e) => {
                                    e.stopPropagation()
                                    setSelectedMomentumIpo(item)
                                  }}
                                  className={`px-2 py-1 rounded text-[10px] font-semibold transition-all ${isSelected
                                      ? "bg-cyan-500 text-black font-bold"
                                      : "bg-white/5 hover:bg-white/10 text-white/70"
                                    }`}
                                >
                                  Inspect
                                </button>
                              </td>
                            </tr>
                          )
                        })}
                      </tbody>
                    </table>
                  </div>
                </div>
              </div>

              {/* Right Column: Selected IPO Deep-Dive Details */}
              <div className="lg:col-span-4 space-y-4">
                {selectedMomentumIpo ? (
                  <div className="p-4 rounded-2xl bg-white/[0.02] border border-white/10 space-y-4 text-xs">
                    {/* Header */}
                    <div className="pb-3 border-b border-white/10">
                      <div className="flex items-center justify-between">
                        <span className="text-[10px] uppercase font-mono text-cyan-400">Deep-Dive Signal Audit</span>
                        <StatusPill status={selectedMomentumIpo.momentum.research_status} />
                      </div>
                      <h3 className="text-base font-bold text-white mt-1">{selectedMomentumIpo.features.company}</h3>
                      <p className="text-[11px] text-white/50">
                        {selectedMomentumIpo.features.industry} | Decision Date: {selectedMomentumIpo.features.decision_date}
                      </p>
                    </div>

                    {/* Scores & Likelihoods */}
                    <div className="grid grid-cols-2 gap-2 font-mono">
                      <div className="p-2.5 rounded-xl bg-cyan-950/30 border border-cyan-500/30 text-center">
                        <span className="text-[10px] text-cyan-300 block uppercase font-sans">Engine B Momentum</span>
                        <span className="text-xl font-bold text-cyan-400">{selectedMomentumIpo.momentum.momentum_score}</span>
                        <span className="text-[10px] text-white/40 block">/ 100</span>
                      </div>
                      <div className="p-2.5 rounded-xl bg-purple-950/30 border border-purple-500/30 text-center">
                        <span className="text-[10px] text-purple-300 block uppercase font-sans">Engine A Fundamental</span>
                        <span className="text-xl font-bold text-purple-400">{selectedMomentumIpo.features.fundamental_quality_score ?? "N/A"}</span>
                        <span className="text-[10px] text-white/40 block">/ 100</span>
                      </div>
                    </div>

                    {/* 30D Target Likelihood Probabilities */}
                    <div className="p-3 rounded-xl bg-white/[0.02] border border-white/5 space-y-2">
                      <span className="text-[10px] font-mono uppercase text-white/40 tracking-wider">30-Day Return Pattern Likelihood</span>
                      <div className="grid grid-cols-4 gap-1 text-center font-mono">
                        <div className="p-1.5 rounded bg-white/[0.02] border border-white/5">
                          <span className="text-[9px] text-white/40 block">&gt; 20%</span>
                          <span className="text-xs font-bold text-emerald-400">{selectedMomentumIpo.momentum.likelihood_30d_20_plus}%</span>
                        </div>
                        <div className="p-1.5 rounded bg-white/[0.02] border border-white/5">
                          <span className="text-[9px] text-white/40 block">&gt; 30%</span>
                          <span className="text-xs font-bold text-emerald-400">{selectedMomentumIpo.momentum.likelihood_30d_30_plus}%</span>
                        </div>
                        <div className="p-1.5 rounded bg-white/[0.02] border border-white/5">
                          <span className="text-[9px] text-white/40 block">&gt; 40%</span>
                          <span className="text-xs font-bold text-cyan-400">{selectedMomentumIpo.momentum.likelihood_30d_40_plus}%</span>
                        </div>
                        <div className="p-1.5 rounded bg-white/[0.02] border border-white/5">
                          <span className="text-[9px] text-white/40 block">&gt; 50%</span>
                          <span className="text-xs font-bold text-cyan-400">{selectedMomentumIpo.momentum.likelihood_30d_50_plus}%</span>
                        </div>
                      </div>
                    </div>

                    {/* Market & Sector Regime */}
                    <div className="p-3 rounded-xl bg-white/[0.02] border border-white/5 space-y-1.5">
                      <span className="text-[10px] font-mono uppercase text-white/40 tracking-wider">Market & Sector Regime</span>
                      <div className="flex items-center justify-between text-xs">
                        <span className="text-white/60">Market Regime:</span>
                        <span className="font-bold text-white">{selectedMomentumIpo.features.market_regime} (VIX: {selectedMomentumIpo.features.india_vix || "N/A"})</span>
                      </div>
                      <div className="flex items-center justify-between text-xs">
                        <span className="text-white/60">Sector Regime:</span>
                        <span className="font-bold text-cyan-400">{selectedMomentumIpo.features.sector_regime} ({selectedMomentumIpo.features.sector_relative_strength_20d > 0 ? `+${selectedMomentumIpo.features.sector_relative_strength_20d}% vs NIFTY` : "in-line"})</span>
                      </div>
                    </div>

                    {/* Subscription Breakdown */}
                    <div className="p-3 rounded-xl bg-white/[0.02] border border-white/5 space-y-1.5 font-mono text-[11px]">
                      <span className="text-[10px] font-mono uppercase text-white/40 tracking-wider font-sans">Subscription Dynamics</span>
                      <div className="grid grid-cols-3 gap-1 text-center">
                        <div className="p-1 bg-white/[0.02] rounded">
                          <span className="text-[9px] text-white/40 block">QIB</span>
                          <span className="font-bold text-purple-400">{selectedMomentumIpo.features.qib_subscription_x ?? "N/A"}x</span>
                        </div>
                        <div className="p-1 bg-white/[0.02] rounded">
                          <span className="text-[9px] text-white/40 block">NII</span>
                          <span className="font-bold text-blue-400">{selectedMomentumIpo.features.nii_subscription_x ?? "N/A"}x</span>
                        </div>
                        <div className="p-1 bg-white/[0.02] rounded">
                          <span className="text-[9px] text-white/40 block">Retail</span>
                          <span className="font-bold text-white">{selectedMomentumIpo.features.retail_subscription_x ?? "N/A"}x</span>
                        </div>
                      </div>
                    </div>

                    {/* Contributing Factors */}
                    <div className="space-y-2">
                      <span className="text-[10px] font-mono uppercase text-white/40 tracking-wider">Explainable Contributing Factors</span>
                      <div className="space-y-1 max-h-36 overflow-y-auto pr-1">
                        {selectedMomentumIpo.momentum.positive_factors.map((p, i) => (
                          <div key={i} className="p-1.5 rounded bg-emerald-950/20 border border-emerald-500/20 text-emerald-300 text-[11px]">
                            {p}
                          </div>
                        ))}
                        {selectedMomentumIpo.momentum.negative_factors.map((n, i) => (
                          <div key={i} className="p-1.5 rounded bg-rose-950/20 border border-rose-500/20 text-rose-300 text-[11px]">
                            {n}
                          </div>
                        ))}
                      </div>
                    </div>

                    {/* Historical Similar IPOs */}
                    {selectedMomentumIpo.momentum.similar_ipos_summary?.similar_ipos?.length > 0 && (
                      <div className="p-3 rounded-xl bg-white/[0.02] border border-white/5 space-y-2">
                        <div className="flex items-center justify-between">
                          <span className="text-[10px] font-mono uppercase text-cyan-400 tracking-wider">Top Historical Similar IPOs</span>
                          <span className="text-[10px] text-white/40 font-mono">
                            Median 30D: {selectedMomentumIpo.momentum.similar_ipos_summary.similar_ipo_30d_median_return_pct}%
                          </span>
                        </div>
                        <div className="space-y-1.5">
                          {selectedMomentumIpo.momentum.similar_ipos_summary.similar_ipos.map((sim, i) => (
                            <div key={i} className="p-2 rounded bg-white/[0.02] border border-white/5 flex items-center justify-between text-[11px]">
                              <div>
                                <span className="font-bold text-white block">{sim.company}</span>
                                <span className="text-[9px] text-white/40 font-mono">Listed: {sim.listing_date} • Match: {sim.similarity_score_pct}%</span>
                              </div>
                              <span className={`font-mono font-bold ${sim.return_30d_pct >= 20 ? "text-emerald-400" : "text-white/70"}`}>
                                {sim.return_30d_pct > 0 ? `+${sim.return_30d_pct}%` : `${sim.return_30d_pct}%`}
                              </span>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                ) : (
                  <div className="p-12 text-center text-white/40 rounded-2xl bg-white/[0.02] border border-white/10">
                    Select an IPO from the table to view its signal audit, regime gauge, and similar analogues.
                  </div>
                )}
              </div>
            </div>
          ) : null}
        </div>
      )}

      {/* Dataset v5 Modal */}
      {showDatasetModal && (
        <div className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="bg-[#12121a] border border-white/10 rounded-2xl w-full max-w-4xl max-h-[85vh] flex flex-col overflow-hidden shadow-2xl">
            {/* Modal Header */}
            <div className="p-4 border-b border-white/10 flex items-center justify-between bg-white/[0.02]">
              <div className="flex items-center gap-2.5">
                <div className="w-8 h-8 rounded-lg bg-purple-600/20 border border-purple-500/30 flex items-center justify-center text-purple-400">
                  <Layers size={16} />
                </div>
                <div>
                  <h3 className="text-sm font-bold text-white">IPO Research Training Corpus (v5)</h3>
                  <p className="text-[11px] text-white/50">211 Indian Mainboard IPOs across CY2024, CY2025, and CY2026 (listed-to-date)</p>
                </div>
              </div>
              <button
                onClick={() => setShowDatasetModal(false)}
                className="w-8 h-8 rounded-lg bg-white/5 hover:bg-white/10 text-white/60 hover:text-white flex items-center justify-center text-sm"
              >
                ✕
              </button>
            </div>

            {/* Modal Body */}
            <div className="p-5 overflow-y-auto space-y-4 flex-1 text-xs">
              {/* Dataset Stats */}
              {datasetSummary && (
                <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                  <div className="p-3 rounded-xl bg-white/[0.02] border border-white/5">
                    <span className="text-white/40 block text-[10px]">TOTAL UNIVERSE</span>
                    <span className="text-base font-bold text-white font-mono">{datasetSummary.total_companies} IPOs</span>
                  </div>
                  <div className="p-3 rounded-xl bg-white/[0.02] border border-white/5">
                    <span className="text-white/40 block text-[10px]">YEAR BREAKDOWN</span>
                    <span className="text-xs text-purple-400 font-mono">
                      2024: {datasetSummary.by_year[2024]} | 2025: {datasetSummary.by_year[2025]} | 2026: {datasetSummary.by_year[2026]}
                    </span>
                  </div>
                  <div className="p-3 rounded-xl bg-white/[0.02] border border-white/5">
                    <span className="text-white/40 block text-[10px]">LEAKAGE CONTROLS</span>
                    <span className="text-xs text-green-400 font-bold">Strict Cutoff Enforced</span>
                  </div>
                  <div className="p-3 rounded-xl bg-white/[0.02] border border-white/5">
                    <span className="text-white/40 block text-[10px]">SOURCE HIERARCHY</span>
                    <span className="text-[10px] text-white/70">RHP &gt; DRHP &gt; Filings</span>
                  </div>
                </div>
              )}

              {/* Quick Select Presets & Recompute */}
              <div className="flex flex-wrap items-center justify-between gap-2 pt-1 border-t border-white/5">
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="text-[10px] text-white/40 uppercase font-mono mr-1">Quick Test:</span>
                  {[
                    { id: "IPO2024_026", label: "Waaree Energies (Solar Leader)" },
                    { id: "IPO2024_049", label: "Ola Electric (EV / Loss-making)" },
                    { id: "IPO2024_038", label: "Bajaj Housing (HFC / NBFC)" },
                    { id: "IPO2024_027", label: "Hyundai Motor (Mega OFS)" },
                    { id: "IPO2024_043", label: "Premier Energies (Solar)" },
                    { id: "IPO2024_001", label: "Unimech (Unextracted baseline)" },
                  ].map(p => (
                    <button
                      key={p.id}
                      onClick={() => {
                        setDatasetQuery(p.id)
                        fetchDatasetCompany(p.id)
                      }}
                      className={`px-2.5 py-1 rounded-lg text-[11px] font-medium transition-all ${datasetQuery === p.id
                          ? "bg-purple-600 text-white font-bold shadow-md shadow-purple-600/30"
                          : "bg-white/5 hover:bg-white/10 text-white/70 hover:text-white"
                        }`}
                    >
                      {p.label}
                    </button>
                  ))}
                </div>

                <button
                  onClick={handleTrainDataset}
                  disabled={trainingInProgress}
                  className="px-3 py-1.5 rounded-lg text-xs font-semibold bg-emerald-600/20 hover:bg-emerald-600/30 text-emerald-400 border border-emerald-500/30 flex items-center gap-1.5 transition-all"
                >
                  <RefreshCw size={12} className={trainingInProgress ? "animate-spin" : ""} />
                  {trainingInProgress ? "Syncing..." : "⚡ Sync Model Features (211 IPOs)"}
                </button>
              </div>

              {trainingResult && (
                <div className="p-2.5 rounded-lg bg-emerald-950/40 border border-emerald-500/30 text-[11px] text-emerald-300 flex items-center justify-between">
                  <span>Features synchronized across {trainingResult.total_processed} IPOs.</span>
                  <span className="font-mono text-emerald-400/80">
                    Status: {JSON.stringify(trainingResult.status_breakdown)}
                  </span>
                </div>
              )}

              {/* Search Bar */}
              <div className="flex items-center gap-2 pt-1">
                <input
                  value={datasetQuery}
                  onChange={e => setDatasetQuery(e.target.value)}
                  onKeyDown={e => e.key === "Enter" && fetchDatasetCompany(datasetQuery)}
                  placeholder="Enter Record ID (e.g. IPO2024_026) or Company Name..."
                  className="flex-1 bg-white/5 rounded-xl py-2 px-3 text-xs text-white border border-white/10 focus:outline-none focus:border-purple-500/50"
                />
                <button
                  onClick={() => fetchDatasetCompany(datasetQuery)}
                  className="px-4 py-2 rounded-xl text-xs font-semibold bg-purple-600 hover:bg-purple-500 text-white transition-all shadow-md shadow-purple-600/20"
                >
                  Inspect Assessment
                </button>
              </div>

              {/* View Switcher Tabs */}
              {datasetAssessment && (
                <div className="flex items-center gap-2 border-b border-white/10 pb-2">
                  <button
                    onClick={() => setActiveDatasetTab("cards")}
                    className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition-all ${activeDatasetTab === "cards"
                        ? "bg-white/15 text-white"
                        : "text-white/40 hover:text-white/70"
                      }`}
                  >
                    Structured Research Assessment
                  </button>
                  <button
                    onClick={() => setActiveDatasetTab("json")}
                    className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition-all ${activeDatasetTab === "json"
                        ? "bg-white/15 text-white"
                        : "text-white/40 hover:text-white/70"
                      }`}
                  >
                    Audit-Grade Schema JSON
                  </button>
                </div>
              )}

              {/* Assessment Display */}
              {datasetLoading ? (
                <div className="text-center py-12 text-white/40 flex flex-col items-center justify-center gap-2">
                  <RefreshCw size={24} className="animate-spin text-purple-400" />
                  <span>Evaluating evidence and compiling auditable assessment...</span>
                </div>
              ) : datasetAssessment ? (
                activeDatasetTab === "json" ? (
                  <div className="space-y-2">
                    <pre className="p-4 rounded-xl bg-black/60 border border-white/10 font-mono text-[11px] text-green-400/90 overflow-x-auto max-h-[420px]">
                      {JSON.stringify(datasetAssessment, null, 2)}
                    </pre>
                  </div>
                ) : (
                  <div className="space-y-4">
                    {/* Header Banner */}
                    <div className="p-4 rounded-xl bg-white/[0.03] border border-white/10 flex flex-col md:flex-row md:items-center justify-between gap-3">
                      <div>
                        <div className="flex items-center gap-2">
                          <h3 className="text-base font-bold text-white">{datasetAssessment.company}</h3>
                          <StatusPill status={datasetAssessment.research_status} />
                          {datasetAssessment.critical_risk_override && (
                            <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-red-500/20 text-red-400 border border-red-500/40">
                              CRITICAL RISK OVERRIDE
                            </span>
                          )}
                        </div>
                        <p className="text-xs text-white/60 mt-0.5">
                          {datasetAssessment.business.sector} • {datasetAssessment.business.industry} | Decision Cutoff: {datasetAssessment.decision_date}
                        </p>
                      </div>

                      <div className="flex items-center gap-4 text-xs font-mono">
                        <div className="text-right">
                          <span className="text-white/40 block text-[10px]">ISSUE DETAILS</span>
                          <span className="text-white font-medium">
                            Fresh: ₹{datasetAssessment.ipo.fresh_issue_cr ?? "N/A"} Cr | OFS: ₹{datasetAssessment.ipo.ofs_cr ?? "N/A"} Cr
                          </span>
                        </div>
                        <div className="text-right">
                          <span className="text-white/40 block text-[10px]">ISSUE PRICE</span>
                          <span className="text-purple-400 font-bold">₹{datasetAssessment.ipo.issue_price ?? "N/A"}</span>
                        </div>
                      </div>
                    </div>

                    {/* Scores Grid */}
                    <div className="grid grid-cols-2 md:grid-cols-5 gap-2.5">
                      <div className="p-3 rounded-xl bg-purple-950/30 border border-purple-500/30 flex flex-col justify-between">
                        <span className="text-[10px] text-purple-300 font-semibold uppercase">Final Research Score</span>
                        <span className="text-2xl font-bold font-mono text-purple-400">{datasetAssessment.scores.final_research_score ?? "N/A"}</span>
                        <span className="text-[10px] text-white/40">Scale 0–100</span>
                      </div>
                      <div className="p-3 rounded-xl bg-white/[0.02] border border-white/5 flex flex-col justify-between">
                        <span className="text-[10px] text-white/50 uppercase">Fundamental Quality</span>
                        <span className="text-xl font-bold font-mono text-emerald-400">{datasetAssessment.scores.fundamental_quality ?? "N/A"}</span>
                        <span className="text-[10px] text-white/40">Financial health</span>
                      </div>
                      <div className="p-3 rounded-xl bg-white/[0.02] border border-white/5 flex flex-col justify-between">
                        <span className="text-[10px] text-white/50 uppercase">Business Quality</span>
                        <span className="text-xl font-bold font-mono text-blue-400">{datasetAssessment.scores.business_quality ?? "N/A"}</span>
                        <span className="text-[10px] text-white/40">Market leadership</span>
                      </div>
                      <div className="p-3 rounded-xl bg-white/[0.02] border border-white/5 flex flex-col justify-between">
                        <span className="text-[10px] text-white/50 uppercase">Governance</span>
                        <span className="text-xl font-bold font-mono text-indigo-400">{datasetAssessment.scores.governance ?? "N/A"}</span>
                        <span className="text-[10px] text-white/40">Skin in the game</span>
                      </div>
                      <div className="p-3 rounded-xl bg-white/[0.02] border border-white/5 flex flex-col justify-between">
                        <span className="text-[10px] text-white/50 uppercase">Valuation Score</span>
                        <span className="text-xl font-bold font-mono text-amber-400">{datasetAssessment.scores.valuation ?? "N/A"}</span>
                        <span className="text-[10px] text-white/40">Price reasonableness</span>
                      </div>
                      <div className="p-3 rounded-xl bg-white/[0.02] border border-white/5 flex flex-col justify-between">
                        <span className="text-[10px] text-white/50 uppercase">IPO Quality</span>
                        <span className="text-xl font-bold font-mono text-cyan-400">{datasetAssessment.scores.ipo_quality ?? "N/A"}</span>
                        <span className="text-[10px] text-white/40">Issue structure</span>
                      </div>
                      <div className="p-3 rounded-xl bg-white/[0.02] border border-white/5 flex flex-col justify-between">
                        <span className="text-[10px] text-white/50 uppercase">Risk Score</span>
                        <span className="text-xl font-bold font-mono text-rose-400">{datasetAssessment.scores.risk ?? "N/A"}</span>
                        <span className="text-[10px] text-white/40">Lower is better</span>
                      </div>
                      <div className="p-3 rounded-xl bg-white/[0.02] border border-white/5 flex flex-col justify-between">
                        <span className="text-[10px] text-white/50 uppercase">Confidence Score</span>
                        <span className="text-xl font-bold font-mono text-violet-400">{datasetAssessment.scores.confidence ?? "N/A"}</span>
                        <span className="text-[10px] text-white/40">&lt;40 = Insufficient</span>
                      </div>
                      <div className="p-3 rounded-xl bg-white/[0.02] border border-white/5 flex flex-col justify-between">
                        <span className="text-[10px] text-white/50 uppercase">Moat Score</span>
                        <span className="text-xl font-bold font-mono text-teal-400">{datasetAssessment.scores.moat ?? "N/A"}</span>
                        <span className="text-[10px] text-white/40">Durable advantage</span>
                      </div>
                      <div className="p-3 rounded-xl bg-white/[0.02] border border-white/5 flex flex-col justify-between">
                        <span className="text-[10px] text-white/50 uppercase">Setup Score</span>
                        <span className="text-xl font-bold font-mono text-pink-400">{datasetAssessment.scores.investment_setup_score ?? "N/A"}</span>
                        <span className="text-[10px] text-white/40">Pre-listing setup</span>
                      </div>
                    </div>

                    {/* Financial Metrics & Ratios */}
                    <div className="p-4 rounded-xl bg-white/[0.02] border border-white/5 space-y-2">
                      <span className="text-[10px] font-mono uppercase text-white/40 tracking-wider">Audited Financial Metrics & Ratios</span>
                      <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-xs">
                        <div className="p-2.5 rounded-lg bg-white/[0.02] border border-white/5">
                          <span className="text-white/40 block text-[10px]">REVENUE 3Y CAGR</span>
                          <span className="font-bold font-mono text-white">
                            {datasetAssessment.calculated_metrics.revenue_cagr_3y_pct != null ? `${datasetAssessment.calculated_metrics.revenue_cagr_3y_pct}%` : "N/A"}
                          </span>
                        </div>
                        <div className="p-2.5 rounded-lg bg-white/[0.02] border border-white/5">
                          <span className="text-white/40 block text-[10px]">PAT 3Y CAGR</span>
                          <span className="font-bold font-mono text-white">
                            {datasetAssessment.calculated_metrics.pat_cagr_3y_pct != null ? `${datasetAssessment.calculated_metrics.pat_cagr_3y_pct}%` : "N/A"}
                          </span>
                        </div>
                        <div className="p-2.5 rounded-lg bg-white/[0.02] border border-white/5">
                          <span className="text-white/40 block text-[10px]">EBITDA / PAT MARGIN</span>
                          <span className="font-bold font-mono text-white">
                            {datasetAssessment.calculated_metrics.ebitda_margin_pct != null ? `${datasetAssessment.calculated_metrics.ebitda_margin_pct}%` : "N/A"} / {datasetAssessment.calculated_metrics.pat_margin_pct != null ? `${datasetAssessment.calculated_metrics.pat_margin_pct}%` : "N/A"}
                          </span>
                        </div>
                        <div className="p-2.5 rounded-lg bg-white/[0.02] border border-white/5">
                          <span className="text-white/40 block text-[10px]">ROCE / ROE</span>
                          <span className="font-bold font-mono text-emerald-400">
                            {datasetAssessment.calculated_metrics.roce_pct != null ? `${datasetAssessment.calculated_metrics.roce_pct}%` : "N/A"} / {datasetAssessment.calculated_metrics.roe_pct != null ? `${datasetAssessment.calculated_metrics.roe_pct}%` : "N/A"}
                          </span>
                        </div>
                        <div className="p-2.5 rounded-lg bg-white/[0.02] border border-white/5">
                          <span className="text-white/40 block text-[10px]">DEBT TO EQUITY</span>
                          <span className="font-bold font-mono text-white">
                            {datasetAssessment.calculated_metrics.debt_equity != null ? `${datasetAssessment.calculated_metrics.debt_equity}x` : "N/A"}
                          </span>
                        </div>
                        <div className="p-2.5 rounded-lg bg-white/[0.02] border border-white/5">
                          <span className="text-white/40 block text-[10px]">CFO / PAT RATIO</span>
                          <span className="font-bold font-mono text-white">
                            {datasetAssessment.calculated_metrics.cfo_pat_ratio != null ? `${datasetAssessment.calculated_metrics.cfo_pat_ratio}x` : "N/A"}
                          </span>
                        </div>
                        <div className="p-2.5 rounded-lg bg-white/[0.02] border border-white/5">
                          <span className="text-white/40 block text-[10px]">P/E AT IPO</span>
                          <span className="font-bold font-mono text-amber-400">
                            {datasetAssessment.ipo.valuation_metrics.pe_at_ipo != null ? `${datasetAssessment.ipo.valuation_metrics.pe_at_ipo}x` : "N/A"}
                          </span>
                        </div>
                        <div className="p-2.5 rounded-lg bg-white/[0.02] border border-white/5">
                          <span className="text-white/40 block text-[10px]">PROMOTER HOLDING / PLEDGE</span>
                          <span className="font-bold font-mono text-white">
                            {datasetAssessment.governance.promoter_holding_pct != null ? `${datasetAssessment.governance.promoter_holding_pct}%` : "N/A"} (Pledge: {datasetAssessment.governance.promoter_pledge_pct ?? 0}%)
                          </span>
                        </div>
                      </div>
                    </div>

                    {/* Identified Risks & Missing Info */}
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                      <div className="p-4 rounded-xl bg-white/[0.02] border border-white/5 space-y-2">
                        <span className="text-[10px] font-mono uppercase text-red-400 tracking-wider">Identified Risk Factors</span>
                        {datasetAssessment.risks.length > 0 ? (
                          <div className="space-y-1.5">
                            {datasetAssessment.risks.map((r, i) => (
                              <div key={i} className="text-xs text-white/80 flex items-start gap-2 bg-red-950/20 p-2 rounded-lg border border-red-500/20">
                                <AlertTriangle size={13} className="text-red-400 shrink-0 mt-0.5" />
                                <span>{r}</span>
                              </div>
                            ))}
                          </div>
                        ) : (
                          <div className="text-xs text-emerald-400/80 bg-emerald-950/20 p-2.5 rounded-lg border border-emerald-500/20">
                            ✓ No critical structural risks or balance sheet alarms identified.
                          </div>
                        )}
                      </div>

                      <div className="p-4 rounded-xl bg-white/[0.02] border border-white/5 space-y-2">
                        <span className="text-[10px] font-mono uppercase text-amber-400 tracking-wider">
                          Missing Information ({datasetAssessment.missing_information.length}) — NULL ≠ 0 Rule
                        </span>
                        {datasetAssessment.missing_information.length > 0 ? (
                          <div className="max-h-36 overflow-y-auto space-y-1 pr-1">
                            {datasetAssessment.missing_information.map((m, i) => (
                              <div key={i} className="text-[11px] text-white/60 bg-white/[0.01] p-1.5 rounded border border-white/5">
                                • {m}
                              </div>
                            ))}
                          </div>
                        ) : (
                          <div className="text-xs text-emerald-400/80 p-2">
                            All primary filing facts fully extracted.
                          </div>
                        )}
                      </div>
                    </div>

                    {/* Primary Evidence Citations */}
                    <div className="p-4 rounded-xl bg-white/[0.02] border border-white/5 space-y-2">
                      <span className="text-[10px] font-mono uppercase text-purple-400 tracking-wider">
                        Auditable Primary Evidence Citations ({datasetAssessment.evidence.length} facts verified)
                      </span>
                      {datasetAssessment.evidence.length > 0 ? (
                        <div className="overflow-x-auto max-h-48 border border-white/5 rounded-lg">
                          <table className="w-full text-left text-[11px]">
                            <thead className="bg-white/5 text-white/50 text-[10px] uppercase font-mono">
                              <tr>
                                <th className="p-2">Fact Field</th>
                                <th className="p-2">Extracted Value</th>
                                <th className="p-2">Source Document</th>
                                <th className="p-2">Page</th>
                                <th className="p-2">Confidence</th>
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-white/5 font-mono">
                              {datasetAssessment.evidence.map((ev, i) => (
                                <tr key={i} className="hover:bg-white/[0.02]">
                                  <td className="p-2 text-white/90">{ev.field}</td>
                                  <td className="p-2 text-emerald-400 font-bold">{ev.value} {ev.unit}</td>
                                  <td className="p-2 text-white/60">{ev.source_url}</td>
                                  <td className="p-2 text-purple-400">{ev.source_page}</td>
                                  <td className="p-2 text-white/40 uppercase text-[10px]">{ev.confidence}</td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      ) : (
                        <div className="text-xs text-white/40 py-2">
                          Pending primary extraction from SEBI RHP filing.
                        </div>
                      )}
                    </div>
                  </div>
                )
              ) : (
                <div className="text-center py-12 text-white/40">Company not found or pending primary filing extraction.</div>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
