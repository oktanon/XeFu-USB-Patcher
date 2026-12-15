// Service worker for streamed downloads (Firefox, Safari and other browsers without a "Save as" dialog API).
// The page registers a download and a MessagePort; a hidden iframe then requests /__download/<id>/<name>,
// and this worker answers with a stream the page fills chunk by chunk. Nothing leaves the user's machine.

const downloads = new Map();

self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (event) => event.waitUntil(self.clients.claim()));

self.addEventListener("message", (event) => {
  const { type, id, fileName } = event.data ?? {};
  if (type === "keepalive") return event.waitUntil(new Promise((r) => setTimeout(r, 15_000)));
  if (type !== "register-download") return;
  const port = event.ports[0];
  let pending = null;

  const stream = new ReadableStream(
    {
      pull(controller) {
        return new Promise((resolve) => {
          pending = { controller, resolve };
          port.postMessage("pull");
        });
      },
      cancel() {
        port.postMessage("cancel");
      },
    },
    { highWaterMark: 4 }
  );

  port.onmessage = ({ data }) => {
    const p = pending;
    pending = null;
    if (!p) return;
    if (data.chunk) p.controller.enqueue(data.chunk);
    else if (data.end) p.controller.close();
    else if (data.abort) p.controller.error(new Error(data.abort));
    p.resolve();
  };

  downloads.set(id, { stream, fileName });
  // Forget it if the download URL is never requested.
  setTimeout(() => downloads.delete(id), 60_000);
  port.postMessage({ registered: id });
});

self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);
  const m = url.pathname.match(/\/__download\/([^/]+)\//);
  if (!m) return;
  const dl = downloads.get(m[1]);
  downloads.delete(m[1]);
  if (!dl) {
    event.respondWith(new Response("Download expired", { status: 404 }));
    return;
  }
  event.respondWith(
    new Response(dl.stream, {
      headers: {
        "Content-Type": "application/zip",
        "Content-Disposition": `attachment; filename*=UTF-8''${encodeURIComponent(dl.fileName)}`,
        "X-Content-Type-Options": "nosniff",
      },
    })
  );
});
