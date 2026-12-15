// Turn what the user picked (a folder or an .iso) into plain lists of { path, blob }.
// Nothing here uploads data: Files are references to the user's disk, read only when streamed.

import { XdvdfsReader } from "./xdvdfs.js";
import { parseXbeMetadata, pickXbeCandidate, XBE_HEADER_BYTES } from "./xbe.js";

export const canPickDirectories = "showDirectoryPicker" in window;

/** Recursively collect the files under a FileSystemDirectoryHandle as [{ path, blob }]. */
export async function filesFromDirectoryHandle(dirHandle, prefix = "") {
  const out = [];
  for await (const [name, handle] of dirHandle.entries()) {
    const path = prefix ? `${prefix}/${name}` : name;
    if (handle.kind === "file") out.push({ path, blob: await handle.getFile() });
    else out.push(...(await filesFromDirectoryHandle(handle, path)));
  }
  return out;
}

/** Collect files from <input webkitdirectory>, dropping the picked folder's own name. */
export function filesFromInput(fileList) {
  return Array.from(fileList, (file) => {
    const rel = file.webkitRelativePath || file.name;
    return { path: rel.split("/").slice(1).join("/") || file.name, blob: file };
  });
}

/**
 * Port of build_usb_package._find_compat_root: the folder that holds xefu*.xex.
 * Returns a Map of lowercase relative path (inside Compatibility/) -> { path, blob }.
 */
export function resolveCompatPack(files) {
  const dirs = new Map();
  for (const f of files) {
    const parts = f.path.split("/");
    const dir = parts.slice(0, -1).join("/");
    if (!dirs.has(dir)) dirs.set(dir, []);
    dirs.get(dir).push(parts.at(-1).toLowerCase());
  }
  const isCompat = (names) =>
    names.includes("xefutitle7.xex") || names.some((n) => /^xefu.*\.xex$/.test(n));

  let root = null;
  for (const candidate of ["", "Compatibility", "Hacked_Xefu_Pack/Compatibility"]) {
    const found = [...dirs.keys()].find((d) => d.toLowerCase() === candidate.toLowerCase());
    if (found !== undefined && isCompat(dirs.get(found))) {
      root = found;
      break;
    }
  }
  if (root === null) {
    root = [...dirs.keys()].sort((a, b) => a.length - b.length).find((d) => isCompat(dirs.get(d))) ?? null;
  }
  if (root === null) return null;

  const pref = root ? root + "/" : "";
  const map = new Map();
  for (const f of files) {
    if (pref && !f.path.startsWith(pref)) continue;
    const rel = f.path.slice(pref.length);
    map.set(rel.toLowerCase(), { path: rel, blob: f.blob });
  }
  return map;
}

/** Port of build_usb_package.list_available_xefu. */
export function availableProfiles(pack, profiles) {
  return profiles.filter((p) => {
    if (!pack.has(p.filename.toLowerCase())) return false;
    if (!p.source_xefutitle) return true;
    return pack.has(p.source_xefutitle.toLowerCase()) || pack.has(p.dest_xefutitle.toLowerCase());
  });
}

async function readXbe(blob) {
  return parseXbeMetadata(new Uint8Array(await blob.slice(0, XBE_HEADER_BYTES).arrayBuffer()));
}

/** Port of game_loader.inspect_game_source for an unpacked folder. */
export async function inspectGameFolder(files, folderName) {
  const { best, stripPrefix } = pickXbeCandidate(files.map((f) => f.path));
  if (!best) throw new Error(`La carpeta '${folderName}' no contiene ningún ejecutable .xbe (default.xbe).`);
  const pref = stripPrefix ? stripPrefix + "/" : "";
  const scoped = files
    .filter((f) => !pref || f.path.startsWith(pref))
    .map((f) => ({ path: f.path.slice(pref.length), blob: f.blob }));
  const xbe = files.find((f) => f.path === best);
  return {
    kind: "folder",
    label: "folder",
    xbeName: best.split("/").at(-1),
    xbeInfo: await readXbe(xbe.blob),
    files: scoped,
    totalBytes: scoped.reduce((n, f) => n + f.blob.size, 0),
    sourceName: folderName,
  };
}

/** Port of game_loader.inspect_game_source for an .iso/.xiso image. */
export async function inspectGameIso(file) {
  const reader = await XdvdfsReader.open(file);
  const entries = await reader.listFiles();
  const { best } = pickXbeCandidate(entries.map((e) => e.path));
  if (!best) throw new Error(`La imagen '${file.name}' no contiene ningún .xbe.`);
  const xbeEntry = entries.find((e) => e.path === best);
  const files = entries.map((e) => ({ path: e.path, blob: reader.blobFor(e) }));
  return {
    kind: "iso",
    label: `${reader.kindLabel} (offset 0x${reader.baseOffset.toString(16).toUpperCase()})`,
    xbeName: best.split("/").at(-1),
    xbeInfo: await readXbe(reader.blobFor(xbeEntry)),
    files,
    totalBytes: entries.reduce((n, e) => n + e.size, 0),
    sourceName: file.name.replace(/\.(x?iso)$/i, ""),
  };
}
