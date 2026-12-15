// Runs the desktop patcher and XeFu advisor (tools/patch_xefu.py, xex_lib.py, compat_db.py) inside Pyodide,
// off the main thread.
// Pyodide itself is downloaded from the jsDelivr CDN once; the user's files never leave the browser.

const PYODIDE_VERSION = "0.29.3";
const PY_FILES = ["xex_lib.py", "patch_xefu.py", "compat_db.py", "web_bridge.py"];

importScripts(`https://cdn.jsdelivr.net/pyodide/v${PYODIDE_VERSION}/full/pyodide.js`);

let pyodideReady = null;
let cryptoLoaded = false;

async function init() {
  const pyodide = await loadPyodide();
  pyodide.FS.mkdirTree("/app");
  pyodide.FS.mkdirTree("/io/in");
  pyodide.FS.mkdirTree("/io/out");
  pyodide.FS.mkdirTree("/data");
  for (const name of PY_FILES) {
    const res = await fetch(new URL(`py/${name}`, self.location.href));
    if (!res.ok) throw new Error(`No se pudo cargar py/${name} (${res.status})`);
    pyodide.FS.writeFile(`/app/${name}`, await res.text());
  }
  pyodide.runPython("import sys; sys.path.insert(0, '/app'); import web_bridge");
  return pyodide;
}

function writeInput(pyodide, name, buffer) {
  const path = `/io/in/${name}`;
  try {
    pyodide.FS.unlink(path);
  } catch {}
  if (buffer) pyodide.FS.writeFile(path, new Uint8Array(buffer));
}

async function build(pyodide, { xefu, launcher, logo, params }) {
  writeInput(pyodide, "xefu.xex", xefu);
  writeInput(pyodide, "default.xex", launcher);
  writeInput(pyodide, "xbox.xex", logo);

  const bridge = pyodide.pyimport("web_bridge");
  const call = () =>
    bridge.build_patched_files(
      params.xefu_name,
      params.title_name,
      params.title_id,
      params.aurora_customize,
      params.force_mount_d
    );
  let summary;
  try {
    summary = call();
  } catch (err) {
    // Encrypted XEX files need the 'cryptography' wheel; fetch it only when a pack actually needs it.
    if (cryptoLoaded || !String(err).includes("cryptography")) throw err;
    await pyodide.loadPackage("cryptography");
    cryptoLoaded = true;
    summary = call();
  }

  const files = {};
  for (const name of pyodide.FS.readdir("/io/out")) {
    if (name === "." || name === "..") continue;
    files[name] = pyodide.FS.readFile(`/io/out/${name}`);
  }
  return { summary: JSON.parse(summary), files };
}

self.onmessage = async ({ data: { id, cmd, payload } }) => {
  try {
    pyodideReady ??= init();
    const pyodide = await pyodideReady;
    let result;
    const bridge = pyodide.pyimport("web_bridge");
    if (cmd === "init") {
      result = {
        profiles: JSON.parse(bridge.profiles_json()),
        statusMeta: JSON.parse(bridge.status_meta_json()),
        compatSources: JSON.parse(bridge.compat_sources_json()),
      };
    } else if (cmd === "loadCompat") {
      // Same file names as the desktop cache in data/; compat_db accepts the raw mirror lists there.
      pyodide.FS.writeFile("/data/consolemods_compat.json", payload.compat);
      if (payload.mobcat) pyodide.FS.writeFile("/data/mobcat_titleids.json", payload.mobcat);
      result = JSON.parse(bridge.load_compat());
    } else if (cmd === "recommend") {
      result = JSON.parse(
        bridge.recommend(
          payload.titleIdHex ?? "",
          payload.xbeTitle ?? "",
          payload.sourceName ?? "",
          JSON.stringify(payload.available),
          payload.hasCommunityConfig
        )
      );
    } else if (cmd === "build") {
      result = await build(pyodide, payload);
    } else {
      throw new Error(`Unknown command ${cmd}`);
    }
    const transfer = result.files ? Object.values(result.files).map((b) => b.buffer) : [];
    self.postMessage({ id, ok: true, result }, transfer);
  } catch (err) {
    self.postMessage({ id, ok: false, error: String(err?.message ?? err) });
  }
};
