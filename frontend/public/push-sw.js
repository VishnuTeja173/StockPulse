// Web Push handlers, imported into the Workbox service worker.
self.addEventListener("push", (event) => {
  let data = {}
  try { data = event.data ? event.data.json() : {} } catch { data = { title: "StockPulse", body: event.data?.text() } }
  event.waitUntil(self.registration.showNotification(data.title || "StockPulse", {
    body: data.body || "", icon: "/pwa-192x192.png", badge: "/pwa-192x192.png", data: { link: data.link || "/notifications" },
  }))
})
self.addEventListener("notificationclick", (event) => {
  event.notification.close()
  const link = event.notification.data?.link || "/notifications"
  event.waitUntil(clients.matchAll({ type: "window" }).then((list) => {
    const open = list.find((c) => "focus" in c)
    if (open) { open.navigate(link); return open.focus() }
    return clients.openWindow(link)
  }))
})
