// Port of build_usb_package.build_package. The XEX patching itself runs in Python (py-worker.js),
// everything that moves gigabytes runs here as streams.

import { sanitizeFolderName } from "./xbe.js";

const BOOT_LOGO_FILENAME = "xbox_logo.xex";

async function writeGameFiles(game, dest, out, progress, signal) {
  let done = 0;
  for (const f of game.files) {
    signal.throwIfAborted();
    await out.writeFile(dest ? `${dest}/${f.path}` : f.path, f.blob, {
      signal,
      onBytes: (n) => progress((done += n), game.totalBytes, f.path),
    });
    if (f.blob.size === 0) progress(done, game.totalBytes, f.path);
  }
}

/** Write only the game's own files (the XDVDFS partition of an .iso), with no XeFu package around them. */
export async function extractGame({ game, out, opts, log, progress, signal }) {
  const title = opts.titleName?.trim() || game.xbeInfo?.titleName || game.sourceName || "XboxClassic";
  const root = opts.createSubfolder ? sanitizeFolderName(title) : "";
  log(`${title}: ${game.files.length} files, ${(game.totalBytes / 1024 ** 2).toFixed(1)} MB → ${root || "./"}`);
  if (root) await out.mkdir(root);
  await writeGameFiles(game, root, out, progress, signal);
  await out.finish();
  return { folder: root || "." };
}

/**
 * @param {object} o
 * @param {Map} o.pack           resolveCompatPack() result
 * @param {object} o.profile     XeFu profile from the Python side
 * @param {object|null} o.game   inspectGame*() result
 * @param {object} o.out         DirectoryOutput or ZipOutput
 * @param {object} o.python      PythonWorker client
 * @param {Uint8Array} o.launcher assets/default.xex
 * @param {object} o.opts        { titleName, createSubfolder, includeGame, auroraCustomize, showLogo, hideSignout, forceMountD }
 * @param {(msg: string) => void} o.log
 * @param {(done: number, total: number, label: string) => void} o.progress
 * @param {AbortSignal} o.signal
 */
export async function buildPackage({ pack, profile, game, out, python, launcher, opts, log, progress, signal }) {
  const check = () => signal.throwIfAborted();
  const xbeInfo = game?.xbeInfo ?? null;
  const resolvedTitle =
    opts.titleName?.trim() || xbeInfo?.titleName || game?.sourceName || "XboxClassic";
  const root = opts.createSubfolder ? sanitizeFolderName(resolvedTitle) + "/" : "";
  const xbeName = game?.xbeName ?? "default.xbe";

  log(`[1/5] ${resolvedTitle}${xbeInfo ? ` (Title ID ${xbeInfo.titleIdHex}, ${xbeInfo.regionLabel})` : ""}`);

  log(`[2/5] → ${root || "./"}`);
  const compatOut = `${root}hddx/Compatibility`;
  await out.mkdir(compatOut);
  for (const rel of ["xbox1/TDATA", "xbox1/UDATA", "cache/Xbox0", "cache/Xbox1", "cache/Xbox2"]) {
    await out.mkdir(root + rel);
  }
  check();

  // [3/5] game files
  const gameOut = `${root}game`;
  await out.remove(gameOut);
  await out.mkdir(gameOut);
  if (game && opts.includeGame) {
    log(`[3/5] ${game.files.length} files, ${(game.totalBytes / 1024 ** 2).toFixed(1)} MB`);
    await writeGameFiles(game, gameOut, out, progress, signal);
  } else {
    log("[3/5] game/ → PLACE_GAME_FILES_HERE.txt");
    await out.writeFile(
      `${gameOut}/PLACE_GAME_FILES_HERE.txt`,
      new TextEncoder().encode(
        `Copia aqui los archivos extraidos de tu ISO de Xbox original (incluyendo ${xbeName}).\r\n` +
          `Copy the files extracted from your Original Xbox ISO here (including ${xbeName}).\r\n`
      )
    );
  }
  check();

  // [4/5] patch XeFu (Python) and copy its companions
  log(`[4/5] ${profile.filename}${profile.source_xefutitle ? ` + ${profile.source_xefutitle} → ${profile.dest_xefutitle}` : ""}`);
  const get = (name) => (name ? pack.get(name.toLowerCase()) : undefined);
  const xefuSrc = get(profile.filename);
  if (!xefuSrc) throw new Error(`No se encontró ${profile.filename} en el pack.`);
  const logoSrc = get("xbox.xex");

  const result = await python.build({
    xefu: await xefuSrc.blob.arrayBuffer(),
    launcher: launcher.slice().buffer,
    logo: logoSrc ? await logoSrc.blob.arrayBuffer() : null,
    params: {
      xefu_name: profile.filename,
      title_name: resolvedTitle,
      title_id: xbeInfo ? xbeInfo.titleId : -1,
      aurora_customize: opts.auroraCustomize,
      force_mount_d: opts.forceMountD,
    },
  });
  check();
  for (const w of result.summary.warnings) log(`      ⚠ ${w}`);

  await out.writeFile(`${compatOut}/${profile.filename}`, result.files[profile.filename]);
  if (profile.source_xefutitle) {
    const titleSrc = get(profile.source_xefutitle) ?? get(profile.dest_xefutitle);
    if (!titleSrc) throw new Error(`Falta ${profile.source_xefutitle} (requerido por ${profile.filename}).`);
    await out.writeFile(`${compatOut}/${profile.dest_xefutitle}`, titleSrc.blob);
    await out.writeFile(`${gameOut}/${profile.dest_xefutitle}`, titleSrc.blob);
  }
  const logoReady = Boolean(result.files[BOOT_LOGO_FILENAME]);
  if (logoReady) await out.writeFile(`${compatOut}/${BOOT_LOGO_FILENAME}`, result.files[BOOT_LOGO_FILENAME]);

  for (const sub of ["configs/", "dash/"]) {
    for (const [key, f] of pack) {
      if (!key.startsWith(sub)) continue;
      check();
      await out.writeFile(`${compatOut}/${f.path}`, f.blob, { signal });
    }
  }

  // [5/5] launcher + ini
  log("[5/5] default.xex + xefu_usb.ini");
  await out.writeFile(`${root}default.xex`, result.files["default.xex"]);
  // CRLF, byte-identical to what the desktop app writes on Windows.
  const ini = [
    `xefu=${profile.filename}`,
    `xefutitle=${profile.dest_xefutitle || "none"}`,
    `xbe=${xbeName}`,
    `show_logo=${opts.showLogo && logoReady ? 1 : 0}`,
    `hide_signout=${opts.hideSignout ? 1 : 0}`,
    "region_flags=0",
    "",
  ].join("\r\n");
  await out.writeFile(`${root}xefu_usb.ini`, new TextEncoder().encode(ini));
  await out.finish();

  return { folder: root.replace(/\/$/, "") || ".", title: resolvedTitle, logoReady };
}
