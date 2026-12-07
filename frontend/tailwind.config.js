/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  theme: {
    extend: {
      fontFamily: {
        display: ["'Syne'", "sans-serif"],
        body: ["'DM Sans'", "sans-serif"],
        mono: ["'JetBrains Mono'", "monospace"],
      },
      colors: {
        night: "#0a0a0f",
        surface: "#13131a",
        card: "#1a1a24",
        border: "#2a2a38",
        muted: "#8b8fa3",
        accent: "#6ee7b7",
        up: "#34d399",
        down: "#f87171",
        warn: "#fbbf24",
        info: "#60a5fa",
      },
    },
  },
  plugins: [],
}
