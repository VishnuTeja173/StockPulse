import { useEffect, useRef } from "react"
import { ColorType, CrosshairMode, LineStyle, createChart } from "lightweight-charts"

const IST_OFFSET = 19800 // lightweight-charts renders UTC; shift intraday bars so axes read IST

/**
 * One chart for the whole app.
 *  candles:    [{time, open, high, low, close, volume?}]  time = "YYYY-MM-DD" | unix seconds
 *  lines:      [{key, data:[{time,value}], color, title?, width?}]   (MAs, VWAP…)
 *  priceLines: [{price, color, title, dashed?}]                      (OR high/low, entry, stop, target)
 */
export default function PriceChart({ candles = [], lines = [], priceLines = [], height = 380, showVolume = true, intraday }) {
  const host = useRef(null)
  const chartRef = useRef(null)

  useEffect(() => {
    if (!host.current) return undefined
    const chart = createChart(host.current, {
      height,
      layout: { background: { type: ColorType.Solid, color: "transparent" }, textColor: "#8b8fa3", fontSize: 11 },
      grid: { vertLines: { color: "rgba(42,42,56,0.5)" }, horzLines: { color: "rgba(42,42,56,0.5)" } },
      rightPriceScale: { borderColor: "#2a2a38" },
      timeScale: { borderColor: "#2a2a38", timeVisible: Boolean(intraday), secondsVisible: false },
      crosshair: { mode: CrosshairMode.Normal },
      autoSize: true,
    })
    chartRef.current = chart
    return () => { chart.remove(); chartRef.current = null }
  }, [height, intraday])

  useEffect(() => {
    const chart = chartRef.current
    if (!chart) return undefined
    const shift = (t) => (typeof t === "number" ? t + IST_OFFSET : t)
    const series = []

    const candle = chart.addCandlestickSeries({
      upColor: "#34d399", downColor: "#f87171", borderVisible: false, wickUpColor: "#34d399", wickDownColor: "#f87171",
    })
    candle.setData(candles.map((c) => ({ time: shift(c.time), open: c.open, high: c.high, low: c.low, close: c.close })))
    series.push(candle)

    if (showVolume && candles.some((c) => c.volume)) {
      const vol = chart.addHistogramSeries({ priceFormat: { type: "volume" }, priceScaleId: "vol", lastValueVisible: false, priceLineVisible: false })
      chart.priceScale("vol").applyOptions({ scaleMargins: { top: 0.82, bottom: 0 } })
      vol.setData(candles.map((c) => ({ time: shift(c.time), value: c.volume || 0,
        color: c.close >= c.open ? "rgba(52,211,153,0.35)" : "rgba(248,113,113,0.35)" })))
      series.push(vol)
    }

    lines.filter((l) => l.data?.length).forEach((l) => {
      const s = chart.addLineSeries({ color: l.color, lineWidth: l.width || 1.5, priceLineVisible: false,
        lastValueVisible: false, crosshairMarkerVisible: false, title: l.title || "" })
      s.setData(l.data.filter((p) => p.value !== null && p.value !== undefined).map((p) => ({ time: shift(p.time), value: p.value })))
      series.push(s)
    })

    priceLines.filter((p) => p.price).forEach((p) => {
      candle.createPriceLine({ price: Number(p.price), color: p.color, lineWidth: 1, axisLabelVisible: true,
        title: p.title, lineStyle: p.dashed ? LineStyle.Dashed : LineStyle.Solid })
    })

    chart.timeScale().fitContent()
    return () => series.forEach((s) => { try { chart.removeSeries(s) } catch { /* chart already gone */ } })
  }, [candles, lines, priceLines, showVolume])

  if (!candles.length) {
    return <div style={{ height }} className="flex items-center justify-center text-sm text-muted">No price data</div>
  }
  return <div ref={host} style={{ height }} className="w-full" />
}
