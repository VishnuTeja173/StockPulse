export const DECISION = {
  "STRONG SETUP": { tone: "up", label: "Day-1 buy setup", text: "Sound fundamentals, institutional demand and a clean float without extreme overheating." },
  "MOMENTUM TRADE": { tone: "info", label: "Momentum trade only", text: "Demand is speculative or retail-led. Only trade it with a strict stop and trailing target; not an investment buy." },
  "WAIT FOR DIP": { tone: "warn", label: "Wait for a dip", text: "Good business, but a very large opening premium exposes new buyers to profit-taking. Wait for a 5–10 day base." },
  "AVOID / HIGH RISK": { tone: "down", label: "Avoid on listing", text: "Heavy supply overhang (promoter/PE exit via OFS) or weak cash conversion." },
  "WATCH / NEUTRAL": { tone: "neutral", label: "Watch", text: "No strong edge either way on listing day." },
}

export const decisionInfo = (d) => DECISION[d] || null
