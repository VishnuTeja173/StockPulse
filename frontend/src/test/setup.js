import { vi } from "vitest"

globalThis.ResizeObserver = class { observe() {} unobserve() {} disconnect() {} }
window.matchMedia = window.matchMedia || (() => ({ matches: false, addListener() {}, removeListener() {}, addEventListener() {}, removeEventListener() {} }))
window.scrollTo = () => {}

// Canvas charts can't run in jsdom: a recording stub keeps the API surface honest.
vi.mock("lightweight-charts", () => {
  const series = () => ({ setData: vi.fn(), createPriceLine: vi.fn(), applyOptions: vi.fn() })
  return {
    ColorType: { Solid: "solid" }, CrosshairMode: { Normal: 0 }, LineStyle: { Solid: 0, Dashed: 2 },
    createChart: () => ({
      addCandlestickSeries: series, addHistogramSeries: series, addLineSeries: series, removeSeries: vi.fn(),
      priceScale: () => ({ applyOptions: vi.fn() }), timeScale: () => ({ fitContent: vi.fn() }), remove: vi.fn(), applyOptions: vi.fn(),
    }),
  }
})
