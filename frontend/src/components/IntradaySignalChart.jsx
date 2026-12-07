import { useEffect, useRef } from "react"
import { ColorType, createChart } from "lightweight-charts"

export default function IntradaySignalChart({ signal }) {
  const host = useRef(null)
  const chartRef = useRef(null)
  const candlesRef = useRef(null)
  const vwapRef = useRef(null)

  useEffect(() => {
    if (!host.current) return undefined
    const chart = createChart(host.current, {
      height: 300,
      layout: { background: { type: ColorType.Solid, color: "#0b1220" }, textColor: "#94a3b8" },
      grid: { vertLines: { color: "#1e293b" }, horzLines: { color: "#1e293b" } },
      rightPriceScale: { borderColor: "#334155" },
      timeScale: { borderColor: "#334155", timeVisible: true, secondsVisible: false },
    })
    chartRef.current = chart
    candlesRef.current = chart.addCandlestickSeries({
      upColor: "#34d399", downColor: "#fb7185", borderVisible: false,
      wickUpColor: "#34d399", wickDownColor: "#fb7185",
    })
    vwapRef.current = chart.addLineSeries({ color: "#60a5fa", lineWidth: 2, title: "VWAP" })
    const resize = () => chart.applyOptions({ width: host.current?.clientWidth || 600 })
    window.addEventListener("resize", resize)
    resize()
    return () => {
      window.removeEventListener("resize", resize)
      chart.remove()
      chartRef.current = null
    }
  }, [])

  useEffect(() => {
    if (!signal?.candles?.length || !candlesRef.current || !chartRef.current) return
    const candles = signal.candles.map(({ time, open, high, low, close }) => ({ time, open, high, low, close }))
    const vwap = signal.candles.filter(candle => candle.vwap != null).map(candle => ({ time: candle.time, value: candle.vwap }))
    candlesRef.current.setData(candles)
    vwapRef.current.setData(vwap)
    chartRef.current.timeScale().fitContent()
  }, [signal])

  if (!signal) return <div className="flex h-[300px] items-center justify-center text-sm text-slate-500">Waiting for intraday candles…</div>
  return <div><div className="mb-2 flex justify-between text-xs text-slate-400"><span>{signal.symbol} · 5-minute NSE candles · VWAP</span><span>Data through {signal.as_of ? new Date(signal.as_of).toLocaleTimeString("en-IN", { timeZone: "Asia/Kolkata" }) : "—"} IST</span></div><div ref={host} className="w-full" /></div>
}
