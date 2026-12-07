export const REGIME_TONE = { STRONG: "up", POSITIVE: "up", NEUTRAL: "neutral", WEAK: "warn", STRESSED: "down" }
export const SIGNAL_TONE = { STRONG: "up", WATCH: "info", WAIT: "neutral", WEAK: "down" }
export const SETUP_STATUS_TONE = { TRIGGERED: "up", WAITING: "info", OR_FORMING: "warn", NOT_OPEN: "neutral", EXPIRED: "neutral" }
export const VERDICT_TONE = { STRONG_TARGET: "up", LEANS_TARGET: "up", COIN_FLIP: "warn", LEANS_STOP: "down", STRONG_STOP: "down", UNDECIDED: "neutral" }
export const STOP_RULES = [
  { value: "or_mid", label: "Opening-range midpoint" },
  { value: "or_low", label: "Opening-range low" },
  { value: "pct", label: "Percent under entry" },
  { value: "atr", label: "ATR multiple" },
  { value: "price", label: "My own price" },
]
export const RANGE_CHOICES = [5, 10, 15, 20, 30, 45, 60]
