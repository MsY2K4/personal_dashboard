// Service worker: shows push notifications even when the dashboard is closed.
self.addEventListener("push", (event) => {
  const data = event.data ? event.data.json() : {};
  event.waitUntil(self.registration.showNotification(data.title || "Dashboard", {
    body: data.body || "",
    icon: "/static/icon.svg",
  }));
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  event.waitUntil(self.clients.matchAll({ type: "window" }).then((tabs) =>
    tabs.length ? tabs[0].focus() : self.clients.openWindow("/")));
});
