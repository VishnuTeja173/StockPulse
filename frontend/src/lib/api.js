// One fetch client for the whole app: base URL, bearer token, typed errors, 401 -> logout.
export const API_BASE = (import.meta.env.VITE_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "")
const TOKEN_KEY = "token"

export const tokenStore = {
  get: () => localStorage.getItem(TOKEN_KEY),
  set: (t) => (t ? localStorage.setItem(TOKEN_KEY, t) : localStorage.removeItem(TOKEN_KEY)),
}

export class ApiError extends Error {
  constructor(message, { status = 0, code = "error", requestId = null, details = null } = {}) {
    super(message)
    this.name = "ApiError"
    this.status = status
    this.code = code
    this.requestId = requestId
    this.details = details
  }
}

function detailMessage(detail) {
  if (!detail) return null
  if (typeof detail === "string") return detail
  if (Array.isArray(detail)) {
    return detail.map((d) => (d.loc ? `${d.loc.filter((x) => x !== "body").join(".")}: ${d.msg}` : d.msg || String(d))).join("; ")
  }
  return detail.message || JSON.stringify(detail)
}

function buildUrl(path, params) {
  const url = new URL(path.startsWith("http") ? path : `${API_BASE}${path}`)
  if (params) {
    Object.entries(params).forEach(([k, v]) => {
      if (v === undefined || v === null || v === "") return
      if (Array.isArray(v)) v.forEach((item) => url.searchParams.append(k, item))
      else url.searchParams.set(k, v)
    })
  }
  return url.toString()
}

export async function request(path, { method = "GET", params, body, form, raw = false, signal, headers = {} } = {}) {
  const token = tokenStore.get()
  const init = { method, signal, headers: { Accept: "application/json", ...headers } }
  if (token) init.headers.Authorization = `Bearer ${token}`
  if (form) {
    init.body = new URLSearchParams(form)
    init.headers["Content-Type"] = "application/x-www-form-urlencoded"
  } else if (body !== undefined) {
    init.body = JSON.stringify(body)
    init.headers["Content-Type"] = "application/json"
  }

  let res
  try {
    res = await fetch(buildUrl(path, params), init)
  } catch (err) {
    if (err.name === "AbortError") throw err
    throw new ApiError("Cannot reach the StockPulse server. Check your connection.", { code: "network" })
  }

  if (res.status === 401 && token) {
    tokenStore.set(null)
    window.dispatchEvent(new CustomEvent("auth:logout"))
  }
  if (!res.ok) {
    let payload = null
    try { payload = await res.json() } catch { /* not JSON */ }
    throw new ApiError(detailMessage(payload?.detail) || `Request failed (${res.status})`, {
      status: res.status, code: payload?.code || "http_error", requestId: payload?.request_id, details: payload?.detail,
    })
  }
  if (raw) return res
  if (res.status === 204) return null
  const type = res.headers.get("content-type") || ""
  return type.includes("application/json") ? res.json() : res.text()
}

export const api = {
  get: (path, params, opts) => request(path, { ...opts, params }),
  post: (path, body, opts) => request(path, { ...opts, method: "POST", body }),
  put: (path, body, opts) => request(path, { ...opts, method: "PUT", body }),
  patch: (path, body, opts) => request(path, { ...opts, method: "PATCH", body }),
  del: (path, opts) => request(path, { ...opts, method: "DELETE" }),
}

export async function downloadFile(path, filename) {
  const res = await request(path, { raw: true })
  const blob = await res.blob()
  const url = URL.createObjectURL(blob)
  const a = document.createElement("a")
  a.href = url
  a.download = filename
  a.click()
  URL.revokeObjectURL(url)
}
