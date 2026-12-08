// Time Machine visuals: a fan of price quantiles over the remaining bars, and the closing-price histogram.
import { Area, Bar, BarChart, CartesianGrid, ComposedChart, Line, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts"

const axis = { stroke: "#8b8fa3", fontSize: 11, tickLine: false }
const tip = { contentStyle: { background: "#1a1a24", border: "1px solid #2a2a38", borderRadius: 8, fontSize: 12 } }

export function FanChart({ bands, entry, stop, target, height = 280 }) {
  // bands: [[p5, p25, p50, p75, p95] per step]; step 0 = entry
  const data = (bands || []).map((b, i) => ({
    step: i, outer: [b[0], b[4]], inner: [b[1], b[3]], median: b[2],
  }))
  return (
    <ResponsiveContainer width="100%" height={height}>
      <ComposedChart data={data} margin={{ top: 10, right: 52, bottom: 0, left: 0 }}>
        <CartesianGrid stroke="#2a2a38" strokeDasharray="3 3" />
        <XAxis dataKey="step" {...axis} label={{ value: "5-min bars after entry", position: "insideBottom", offset: -2, fill: "#8b8fa3", fontSize: 11 }} />
        <YAxis {...axis} domain={["auto", "auto"]} width={60} tickFormatter={(v) => `₹${v}`} />
        <Tooltip {...tip} formatter={(v) => (Array.isArray(v) ? `₹${v[0]} – ₹${v[1]}` : `₹${v}`)} />
        <Area dataKey="outer" stroke="none" fill="#60a5fa" fillOpacity={0.12} name="5–95%" />
        <Area dataKey="inner" stroke="none" fill="#60a5fa" fillOpacity={0.25} name="25–75%" />
        <Line dataKey="median" stroke="#e5e7eb" dot={false} strokeWidth={1.5} name="Median" />
        {target && <ReferenceLine y={target} stroke="#34d399" strokeDasharray="4 4" label={{ value: "Target", fill: "#34d399", fontSize: 11, position: "right" }} />}
        {entry && <ReferenceLine y={entry} stroke="#9ca3af" strokeDasharray="2 4" />}
        {stop && <ReferenceLine y={stop} stroke="#f87171" strokeDasharray="4 4" label={{ value: "Stop", fill: "#f87171", fontSize: 11, position: "right" }} />}
      </ComposedChart>
    </ResponsiveContainer>
  )
}

export function Histogram({ hist, entry, height = 220 }) {
  if (!hist?.bins?.length) return null
  const width = (hist.hi - hist.lo) / hist.bins.length
  const data = hist.bins.map((count, i) => {
    const mid = hist.lo + width * (i + 0.5)
    return { price: mid.toFixed(2), count, up: entry ? mid >= entry : true }
  })
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={data} margin={{ top: 10, right: 10, bottom: 0, left: 0 }}>
        <CartesianGrid stroke="#2a2a38" strokeDasharray="3 3" vertical={false} />
        <XAxis dataKey="price" {...axis} interval="preserveStartEnd" tickFormatter={(v) => `₹${Math.round(v)}`} />
        <YAxis {...axis} width={40} />
        <Tooltip {...tip} formatter={(v) => [v, "replays"]} labelFormatter={(l) => `Close ≈ ₹${l}`} />
        <Bar dataKey="count" fill="#60a5fa" radius={[3, 3, 0, 0]} />
      </BarChart>
    </ResponsiveContainer>
  )
}

export function EquityCurve({ points, height = 220 }) {
  if (!points?.length) return null
  const data = [{ i: 0, equity: 0 }, ...points.map((p, i) => ({ i: i + 1, equity: p.equity, symbol: p.symbol }))]
  return (
    <ResponsiveContainer width="100%" height={height}>
      <ComposedChart data={data} margin={{ top: 10, right: 10, bottom: 0, left: 0 }}>
        <CartesianGrid stroke="#2a2a38" strokeDasharray="3 3" />
        <XAxis dataKey="i" {...axis} />
        <YAxis {...axis} width={70} tickFormatter={(v) => `₹${v}`} />
        <Tooltip {...tip} formatter={(v) => [`₹${v}`, "Equity"]} labelFormatter={(l) => `Trade ${l}`} />
        <ReferenceLine y={0} stroke="#8b8fa3" />
        <Area dataKey="equity" stroke="#6ee7b7" fill="#6ee7b7" fillOpacity={0.12} strokeWidth={2} />
      </ComposedChart>
    </ResponsiveContainer>
  )
}
