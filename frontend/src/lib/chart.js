export const PLAN_COLORS = { orHigh: "#60a5fa", orLow: "#a78bfa", entry: "#e5e7eb", stop: "#f87171", target: "#34d399", level: "#fbbf24" }

export function planPriceLines(setup) {
  if (!setup) return []
  return [
    setup.opening_range_high && { price: setup.opening_range_high, color: PLAN_COLORS.orHigh, title: "OR high", dashed: true },
    setup.opening_range_low && { price: setup.opening_range_low, color: PLAN_COLORS.orLow, title: "OR low", dashed: true },
    setup.setup === "level" && setup.level && { price: setup.level, color: PLAN_COLORS.level, title: "Level", dashed: true },
    setup.entry_price && { price: setup.entry_price, color: PLAN_COLORS.entry, title: "Entry" },
    setup.stop_price && { price: setup.stop_price, color: PLAN_COLORS.stop, title: "Stop" },
    setup.target_price && { price: setup.target_price, color: PLAN_COLORS.target, title: "Target" },
  ].filter(Boolean)
}
