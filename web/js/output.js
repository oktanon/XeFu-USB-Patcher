// Output targets: a real folder (File System Access API, Chromium) or a streamed .zip file.

import { ZipWriter } from "./zip.js";

export const canWriteDirectories = "showDirectoryPicker" in window;
export const canSaveFile = "showSaveFilePicker" in window;
export const canStreamDownload = "serviceWorker" in navigator && window.isSecureContext;

/** Writes straight into a folder the user granted (USB drive or any folder on the PC). Streams big files. */
export class DirectoryOutput {
  constructor(rootHandle) {
    this.root = rootHandle;
    this.label = rootHandle.name;
  }

  static async pick() {
    return new DirectoryOutput(await window.showDirectoryPicker({ id: "usb-output", mode: "readwrite" }));
  }

  async _dir(path, create = true) {
    let dir = this.root;
    for (const part of path.split("/").filter(Boolean)) {
      dir = await dir.getDirectoryHandle(part, { create });
    }
    return dir;
  }

  async mkdir(path) {
    await this._dir(path);
  }

  async remove(path) {
    const parts = path.split("/");
    const parent = await this._dir(parts.slice(0, -1).join("/"));
    try {
      await parent.removeEntry(parts.at(-1), { recursive: true });
    } catch (err) {
      if (err.name !== "NotFoundError") throw err;
    }
  }

  /** Write a Blob or Uint8Array. onBytes(n) is called as chunks land on disk. */
  async writeFile(path, data, { onBytes, signal } = {}) {
    const parts = path.split("/");
    const dir = await this._dir(parts.slice(0, -1).join("/"));
    const handle = await dir.getFileHandle(parts.at(-1), { create: true });
    const writable = await handle.createWritable();
    const blob = data instanceof Blob ? data : new Blob([data]);
    const counter = new TransformStream({
      transform(chunk, controller) {
        onBytes?.(chunk.byteLength);
        controller.enqueue(chunk);
      },
    });
    // pipeTo closes the writable on success and aborts it (discarding the temp file) on error/cancel.
    await blob.stream().pipeThrough(counter).pipeTo(writable, { signal });
  }

  async finish() {}

  async abort() {}
}

// --- .zip sinks: where the zip bytes go ---

/** Chrome/Edge: a "Save as" dialog, then bytes go straight to that file on disk. */
async function saveFileSink(fileName) {
  const handle = await window.showSaveFilePicker({
    id: "zip-output",
    suggestedName: fileName,
    types: [{ description: "ZIP", accept: { "application/zip": [".zip"] } }],
  });
  return handle.createWritable();
}

let swReady = null;
function serviceWorker() {
  swReady ??= navigator.serviceWorker
    .register(new URL("../sw.js", import.meta.url), { scope: new URL("../", import.meta.url).pathname })
    .then(() => navigator.serviceWorker.ready);
  return swReady;
}

/**
 * Firefox/Safari and any browser without a save dialog: the service worker answers a fake download URL with
 * a stream the page feeds chunk by chunk, so the browser saves a multi-GB file without holding it in memory.
 */
async function serviceWorkerSink(fileName) {
  const reg = await serviceWorker();
  const id = crypto.randomUUID();
  const { port1, port2 } = new MessageChannel();
  let credits = 0;
  let wake = null;
  let cancelled = null;
  port1.onmessage = ({ data }) => {
    if (data === "pull") credits++;
    if (data === "cancel") cancelled = new DOMException("Download cancelled", "AbortError");
    wake?.();
    wake = null;
  };
  const waitCredit = async () => {
    while (!credits && !cancelled) await new Promise((r) => (wake = r));
    if (cancelled) throw cancelled;
    credits--;
  };

  const registered = new Promise((resolve) => {
    const onAck = ({ data }) => data?.registered === id && (port1.removeEventListener("message", onAck), resolve());
    port1.addEventListener("message", onAck);
  });
  reg.active.postMessage({ type: "register-download", id, fileName }, [port2]);
  await registered;

  const iframe = Object.assign(document.createElement("iframe"), { hidden: true });
  iframe.src = new URL(`../__download/${id}/${encodeURIComponent(fileName)}`, import.meta.url).href;
  document.body.append(iframe);
  // Some browsers stop an idle service worker even while it streams a response; messages keep it awake.
  const keepAlive = setInterval(() => reg.active?.postMessage({ type: "keepalive" }), 10_000);
  const cleanup = () => {
    clearInterval(keepAlive);
    setTimeout(() => iframe.remove(), 60_000);
  };

  return new WritableStream({
    async write(chunk) {
      await waitCredit();
      // Copy, then transfer the copy: the caller may still use its buffer (e.g. a file name it writes twice).
      const own = chunk.slice();
      port1.postMessage({ chunk: own }, [own.buffer]);
    },
    close() {
      port1.postMessage({ end: true });
      cleanup();
    },
    abort(reason) {
      port1.postMessage({ abort: String(reason?.message ?? reason) });
      cleanup();
    },
  });
}

/** Last resort for the small no-game .zip: collect in memory and download as a Blob. */
function memorySink(fileName) {
  const parts = [];
  return new WritableStream({
    write(chunk) {
      parts.push(chunk.slice());
    },
    close() {
      const url = URL.createObjectURL(new Blob(parts, { type: "application/zip" }));
      Object.assign(document.createElement("a"), { href: url, download: fileName }).click();
      setTimeout(() => URL.revokeObjectURL(url), 60_000);
    },
  });
}

/** Streams every written file into one .zip. */
export class ZipOutput {
  constructor(sink, label) {
    this.writer = sink.getWriter();
    this.zip = new ZipWriter(this.writer);
    this.label = label;
  }

  /**
   * Open a .zip destination. Must be called straight from the click handler (the save dialog needs it).
   * @param {boolean} large whether game files go in (then an in-memory fallback is not acceptable)
   */
  static async open(fileName, large) {
    if (canSaveFile) return new ZipOutput(await saveFileSink(fileName), fileName);
    if (canStreamDownload) {
      try {
        return new ZipOutput(await serviceWorkerSink(fileName), fileName);
      } catch (err) {
        if (large) throw err;
      }
    }
    if (large) throw new Error("streaming-unavailable");
    return new ZipOutput(memorySink(fileName), fileName);
  }

  async mkdir(path) {
    await this.zip.addDirectory(path);
  }

  async remove() {}

  async writeFile(path, data, opts) {
    await this.zip.addFile(path, data, opts);
  }

  async finish() {
    await this.zip.close();
  }

  async abort(reason) {
    try {
      await this.writer.abort(reason);
    } catch {}
  }
}
