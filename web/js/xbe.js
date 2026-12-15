// Port of game_loader.parse_xbe_metadata / decode_region_mask / sanitize_folder_name.

export const XBE_HEADER_BYTES = 65536;

export function decodeRegionMask(mask) {
  const regions = [];
  if (mask & 0x01) regions.push("NTSC-U");
  if (mask & 0x02) regions.push("NTSC-J");
  if (mask & 0x04) regions.push("PAL");
  if (regions.length === 3) return "Region Free (NTSC/PAL)";
  if (regions.length) return regions.join(" / ");
  if (mask & 0x80000000) return "Devkit";
  return "0x" + hex32(mask);
}

export function hex32(n) {
  return (n >>> 0).toString(16).toUpperCase().padStart(8, "0");
}

/** Parse Title ID, Title Name and region from the first bytes of an Original Xbox .xbe. */
export function parseXbeMetadata(bytes) {
  if (bytes.length < 0x120) return null;
  if (String.fromCharCode(...bytes.subarray(0, 4)) !== "XBEH") return null;
  const dv = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  const baseAddr = dv.getUint32(0x104, true);
  const certAddr = dv.getUint32(0x118, true);
  if (certAddr < baseAddr) return null;
  const certOff = certAddr - baseAddr;
  if (certOff + 0xac > bytes.length) return null;

  const titleId = dv.getUint32(certOff + 0x08, true);
  const rawName = bytes.subarray(certOff + 0x0c, certOff + 0x5c);
  let titleName = new TextDecoder("utf-16le").decode(rawName).split("\0", 1)[0].trim();
  const regionMask = dv.getUint32(certOff + 0xa0, true);
  const idHex = hex32(titleId);
  return {
    titleId,
    titleIdHex: idHex,
    titleName: titleName || `Title ${idHex}`,
    regionMask,
    regionLabel: decodeRegionMask(regionMask),
  };
}

/** Sanitize a game title into a Windows and FAT32 safe folder name. */
export function sanitizeFolderName(name, maxLen = 42) {
  const trimEnd = (s) => s.replace(/[. ]+$/, "");
  let cleaned = trimEnd(name.replace(/[<>:"/\\|?*\x00-\x1f]/g, "").trim());
  cleaned = cleaned.replace(/\s+/g, " ");
  if (!cleaned) cleaned = "XboxClassicGame";
  if (cleaned.length > maxLen) cleaned = trimEnd(cleaned.slice(0, maxLen));
  return cleaned || "XboxClassicGame";
}

/** Port of game_loader._pick_xbe_candidate: prefer root default.xbe, then the shallowest default.xbe, then any .xbe. */
export function pickXbeCandidate(relPaths) {
  const xbes = relPaths.filter((p) => p.toLowerCase().endsWith(".xbe"));
  if (!xbes.length) return { best: "", stripPrefix: "" };
  const score = (p) => {
    const parts = p.split("/");
    return [parts.at(-1).toLowerCase() === "default.xbe" ? 0 : 1, parts.length, p.toLowerCase()];
  };
  const cmp = (a, b) => {
    const sa = score(a), sb = score(b);
    for (let i = 0; i < 3; i++) {
      if (sa[i] < sb[i]) return -1;
      if (sa[i] > sb[i]) return 1;
    }
    return 0;
  };
  const best = [...xbes].sort(cmp)[0];
  const parts = best.split("/");
  return { best, stripPrefix: parts.slice(0, -1).join("/") };
}
