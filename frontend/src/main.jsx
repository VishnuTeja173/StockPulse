import { StrictMode } from "react"
import { createRoot } from "react-dom/client"
import { QueryClientProvider } from "@tanstack/react-query"
import "./index.css"
import App from "./App.jsx"
import { queryClient } from "./lib/queryClient"
import { registerSW } from "virtual:pwa-register"

// Activate a new deploy straight away: the worker reloads open tabs instead of serving the cached old build.
registerSW({ immediate: true })

createRoot(document.getElementById("root")).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <App />
    </QueryClientProvider>
  </StrictMode>,
)
