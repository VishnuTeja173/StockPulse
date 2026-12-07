import { api } from "./api"

const supported = () => "serviceWorker" in navigator && "PushManager" in window && "Notification" in window

function urlBase64ToUint8Array(base64) {
  const padding = "=".repeat((4 - (base64.length % 4)) % 4)
  const raw = atob((base64 + padding).replace(/-/g, "+").replace(/_/g, "/"))
  return Uint8Array.from([...raw].map((c) => c.charCodeAt(0)))
}

export async function pushState() {
  if (!supported()) return { supported: false }
  const config = await api.get("/api/v1/notifications/push/config")
  if (!config.enabled) return { supported: true, enabled: false }
  const reg = await navigator.serviceWorker.getRegistration()
  const sub = reg ? await reg.pushManager.getSubscription() : null
  return { supported: true, enabled: true, subscribed: Boolean(sub), permission: Notification.permission, publicKey: config.public_key }
}

export async function enablePush(publicKey) {
  const permission = await Notification.requestPermission()
  if (permission !== "granted") throw new Error("Notifications are blocked for this site in your browser settings.")
  const reg = await navigator.serviceWorker.ready
  const sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: urlBase64ToUint8Array(publicKey) })
  const json = sub.toJSON()
  await api.post("/api/v1/notifications/push/subscribe", { endpoint: json.endpoint, keys: json.keys })
}

export async function disablePush() {
  const reg = await navigator.serviceWorker.getRegistration()
  const sub = reg ? await reg.pushManager.getSubscription() : null
  if (!sub) return
  const json = sub.toJSON()
  await api.post("/api/v1/notifications/push/unsubscribe", { endpoint: json.endpoint, keys: json.keys })
  await sub.unsubscribe()
}
