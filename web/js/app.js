import { buildPackage, extractGame } from "./builder.js";
import { canSaveFile, canStreamDownload, canWriteDirectories, DirectoryOutput, ZipOutput } from "./output.js";
import {
  availableProfiles,
  canPickDirectories,
  filesFromDirectoryHandle,
  filesFromInput,
  inspectGameFolder,
  inspectGameIso,
  resolveCompatPack,
} from "./sources.js";
import { sanitizeFolderName } from "./xbe.js";

const STRINGS = {
  es: {
    subtitle: "Prepará juegos de Xbox original para arrancar desde USB en una Xbox 360 RGH/JTAG, sin disco interno.",
    language: "Idioma",
    privacy:
      "Todo se procesa en tu navegador. Tus archivos de XeFu y tu juego no se suben a ningún servidor; la página solo descarga el motor de Python (Pyodide) la primera vez.",
    browserWarning:
      "Tu navegador no permite escribir directo en una carpeta: el resultado se descarga como .zip. Con Chrome o Edge en PC podés escribir directo en el USB.",
    packTitle: "Pack de compatibilidad XeFu",
    packHint: "Elegí la carpeta Compatibility de tu pack (o la carpeta que la contiene).",
    pickFolder: "Elegir carpeta…",
    pickIso: "Elegir .iso / .xiso…",
    gameTitle: "Juego de Xbox original",
    gameHint:
      "Una imagen .iso/.xiso (XISO o Redump) o una carpeta descomprimida con default.xbe. No hace falta extraer la ISO antes: Windows y 7-Zip solo ven la partición de video de las ISO Redump, no el juego.",
    optionsTitle: "Opciones",
    xefuLabel: "Versión de XeFu",
    titleLabel: "Nombre en Aurora",
    advanced: "Avanzado",
    optSubfolder: "Crear una subcarpeta con el nombre del juego",
    optAurora: "Poner nombre y Title ID en default.xex (Aurora)",
    optLogo: "Mostrar el logo de Xbox al arrancar",
    optSignout: "Ocultar el mensaje de cierre de sesión",
    optMountD: "Forzar montaje de D: (solo si un juego lo necesita)",
    buildTitle: "Generar",
    whatLegend: "¿Qué querés generar?",
    modeFull: "Paquete completo, con el juego",
    modeNoGame: "Paquete sin el juego (copiás el juego a mano en game/)",
    modeExtract: "Solo extraer los archivos del juego de la ISO",
    whereLegend: "¿Dónde?",
    destFolder: "En una carpeta: el USB o cualquier carpeta de la PC",
    destZip: "En un archivo .zip",
    build: "Generar…",
    hintFolder: "Vas a elegir la carpeta de destino. Si no tenés el USB conectado, elegí una carpeta de la PC y después copiá su contenido a la raíz del USB.",
    hintFolderExtract: "Vas a elegir la carpeta donde guardar los archivos del juego.",
    hintZipSave: "Vas a elegir dónde guardar el .zip. Se escribe a medida que se genera, sin cargar el juego en memoria.",
    hintZipStream: "El .zip se descarga a medida que se genera, sin cargar el juego en memoria. Dejá esta pestaña abierta hasta que termine.",
    hintUnzipUsb: "Después descomprimilo en la raíz del USB.",
    hintZipSmall: "Se descarga un .zip chico con los archivos parcheados. Descomprimilo en el USB y copiá los archivos del juego dentro de game/.",
    hintNoStream: "Este navegador no puede descargar archivos grandes en partes (¿ventana privada de Firefox?). Elegí «Paquete sin el juego» o usá una ventana normal, Chrome o Edge.",
    hintNeedPack: "Falta elegir el pack de XeFu (paso 1).",
    hintNeedGame: "Falta elegir el juego (paso 2).",
    hintNeedIso: "Extraer solo tiene sentido con una imagen .iso/.xiso.",
    cancel: "Cancelar",
    legal:
      "Este sitio no incluye binarios de Microsoft ni juegos. Cada usuario aporta su propio pack de XeFu y su copia del juego.",
    compatLoading: "Cargando la lista de compatibilidad de ConsoleMods…",
    compatError: "No se pudo descargar la lista de ConsoleMods (¿sin conexión?). Se usa config_loader_xefu7.xex.",
    compatNoGame: "Cargá un juego para ver su compatibilidad en ConsoleMods y el XeFu recomendado.",
    compatNotFound: "Este juego no aparece en la lista de ConsoleMods. Se usa config_loader_xefu7.xex.",
    via: { title_id: "por Title ID", xbe_title: "por el nombre del XBE", filename: "por el nombre del archivo" },
    recAuto: (x) => `Recomendado: ${x} (autoseleccionado)`,
    recManual: (x, cur) => `Recomendado: ${x} (elegiste: ${cur})`,
    recMissing: (x) => `Recomendado: ${x} (¡falta en tu pack!)`,
    recPlain: (x) => `Recomendado: ${x}`,
    alts: (a) => `Otras opciones viables: ${a}`,
    noAlts: "No hay otras versiones de XeFu viables reportadas.",
    issues: (i) => `Notas: ${i}`,
    cfgFound: (n) => `Config de la comunidad encontrado en Configs\\: ${n}`,
    cfgNone: (tid) => `Sin config especial para ${tid} en Configs\\.`,
    selWarn: (x, st, rec) => `${x} figura como «${st}». Recomendado: ${rec}.`,
    reasons: {
      rec_reason_config: "Config Loader XeFu 7 + Configs\\*.bin de la comunidad mejora estabilidad y parches.",
      rec_reason_official: "Soporte oficial de retrocompatibilidad de Microsoft en este XeFu.",
      rec_reason_playable: "Mejor versión reportada como jugable por la comunidad en ConsoleMods.",
      rec_reason_ingame: "Mejor compatibilidad In-Game reportada (puede tener fallos gráficos o de FPS).",
      rec_reason_menus: "Solo llega a menús según reportes; se cuelga al entrar al juego.",
      rec_reason_unplayable: "Marcado como injugable en las versiones de XeFu probadas.",
      rec_reason_untested: "Sin pruebas registradas en ConsoleMods; se sugiere Config Loader XeFu 7.",
      rec_reason_default: "XeFu recomendado por defecto con soporte de Configs\\*.bin.",
    },
    engineLoading: "Cargando motor de parcheo…",
    engineReady: "Motor de parcheo listo.",
    engineError: "No se pudo cargar el motor de parcheo: ",
    packOk: (n, name) => `${name}: ${n} versiones de XeFu disponibles.`,
    packNone: "No se encontró ningún xefu*.xex en esa carpeta.",
    packNoProfiles: "La carpeta tiene XeFu, pero falta el xefutitle correspondiente a cada versión.",
    reading: "Leyendo…",
    format: "Formato",
    formatFolder: "Carpeta descomprimida",
    gameName: "Título",
    titleId: "Title ID",
    region: "Región",
    files: "Archivos",
    size: "Tamaño",
    output: "Carpeta de salida",
    doneFolder: (f) => `¡Listo! Paquete generado en «${f}». Abrí default.xex desde Aurora.`,
    doneZip: (f) => `¡Listo! Se guardó «${f}». Descomprimilo en la raíz del USB y abrí default.xex desde Aurora.`,
    doneNoGame: "Acordate de copiar los archivos del juego dentro de game/.",
    doneExtract: (f) => `¡Listo! Archivos del juego extraídos en «${f}».`,
    streamUnavailable: "este navegador no permite descargar archivos grandes en partes.",
    cancelled: "Operación cancelada.",
    error: "Error: ",
  },
  en: {
    subtitle: "Prepare Original Xbox games to boot from USB on an RGH/JTAG Xbox 360, with no internal drive.",
    language: "Language",
    privacy:
      "Everything runs in your browser. Your XeFu files and your game are never uploaded; the page only downloads the Python engine (Pyodide) the first time.",
    browserWarning:
      "Your browser can't write straight into a folder: the result is downloaded as a .zip. With Chrome or Edge on a PC you can write straight to the USB drive.",
    packTitle: "XeFu compatibility pack",
    packHint: "Choose your pack's Compatibility folder (or the folder that contains it).",
    pickFolder: "Choose folder…",
    pickIso: "Choose .iso / .xiso…",
    gameTitle: "Original Xbox game",
    gameHint:
      "An .iso/.xiso image (XISO or Redump) or an unpacked folder with default.xbe. No need to extract the ISO first: Windows and 7-Zip only see the video partition of Redump ISOs, not the game.",
    optionsTitle: "Options",
    xefuLabel: "XeFu version",
    titleLabel: "Name in Aurora",
    advanced: "Advanced",
    optSubfolder: "Create a subfolder named after the game",
    optAurora: "Write name and Title ID into default.xex (Aurora)",
    optLogo: "Show the Xbox logo at boot",
    optSignout: "Hide the sign-out message",
    optMountD: "Force mounting D: (only if a game needs it)",
    buildTitle: "Build",
    whatLegend: "What do you want to build?",
    modeFull: "Full package, with the game",
    modeNoGame: "Package without the game (you copy the game into game/ yourself)",
    modeExtract: "Only extract the game files from the ISO",
    whereLegend: "Where?",
    destFolder: "Into a folder: the USB drive or any folder on the PC",
    destZip: "Into a .zip file",
    build: "Build…",
    hintFolder: "You'll choose the destination folder. If your USB drive isn't plugged in, pick a folder on the PC and copy its contents to the root of the drive later.",
    hintFolderExtract: "You'll choose the folder to save the game files in.",
    hintZipSave: "You'll choose where to save the .zip. It's written as it's built, without loading the game into memory.",
    hintZipStream: "The .zip downloads as it's built, without loading the game into memory. Keep this tab open until it finishes.",
    hintUnzipUsb: "Extract it to the root of the USB drive afterwards.",
    hintZipSmall: "A small .zip with the patched files is downloaded. Extract it to the USB drive and copy the game files into game/.",
    hintNoStream: "This browser can't download large files in parts (Firefox private window?). Choose “Package without the game”, or use a normal window, Chrome or Edge.",
    hintNeedPack: "Choose the XeFu pack first (step 1).",
    hintNeedGame: "Choose the game first (step 2).",
    hintNeedIso: "Extracting only makes sense with an .iso/.xiso image.",
    cancel: "Cancel",
    legal:
      "This site contains no Microsoft binaries and no games. Each user supplies their own XeFu pack and their own copy of the game.",
    compatLoading: "Loading the ConsoleMods compatibility list…",
    compatError: "Couldn't download the ConsoleMods list (offline?). Using config_loader_xefu7.xex.",
    compatNoGame: "Load a game to see its ConsoleMods compatibility rating and recommended XeFu.",
    compatNotFound: "This game isn't in the ConsoleMods list. Using config_loader_xefu7.xex.",
    via: { title_id: "by Title ID", xbe_title: "by XBE title", filename: "by file name" },
    recAuto: (x) => `Recommended: ${x} (auto-selected)`,
    recManual: (x, cur) => `Recommended: ${x} (selected: ${cur})`,
    recMissing: (x) => `Recommended: ${x} (missing in your pack!)`,
    recPlain: (x) => `Recommended: ${x}`,
    alts: (a) => `Other viable XeFu: ${a}`,
    noAlts: "No other viable XeFu variants reported.",
    issues: (i) => `Notes: ${i}`,
    cfgFound: (n) => `Community config found in Configs\\: ${n}`,
    cfgNone: (tid) => `No special config for ${tid} in Configs\\.`,
    selWarn: (x, st, rec) => `${x} is rated “${st}”. Recommended: ${rec}.`,
    reasons: {
      rec_reason_config: "XeFu 7 Config Loader + matching Configs\\*.bin improves fixes & widescreen.",
      rec_reason_official: "Officially supported by Microsoft backward compatibility on this XeFu.",
      rec_reason_playable: "Highest community-tested playable build in ConsoleMods list.",
      rec_reason_ingame: "Best reported in-game compatibility (expect minor/major issues).",
      rec_reason_menus: "Reaches menus only in community reports; crashes in-game.",
      rec_reason_unplayable: "Marked unplayable across reported XeFu builds.",
      rec_reason_untested: "Untested across XeFu builds; defaulting to Config Loader XeFu 7.",
      rec_reason_default: "Default recommended XeFu with community Configs\\*.bin support.",
    },
    engineLoading: "Loading patching engine…",
    engineReady: "Patching engine ready.",
    engineError: "Couldn't load the patching engine: ",
    packOk: (n, name) => `${name}: ${n} XeFu versions available.`,
    packNone: "No xefu*.xex found in that folder.",
    packNoProfiles: "The folder has XeFu, but each version's matching xefutitle is missing.",
    reading: "Reading…",
    format: "Format",
    formatFolder: "Unpacked folder",
    gameName: "Title",
    titleId: "Title ID",
    region: "Region",
    files: "Files",
    size: "Size",
    output: "Output folder",
    doneFolder: (f) => `Done! Package built in “${f}”. Launch default.xex from Aurora.`,
    doneZip: (f) => `Done! Saved “${f}”. Extract it to the root of the USB drive and launch default.xex from Aurora.`,
    doneNoGame: "Remember to copy the game files into game/.",
    doneExtract: (f) => `Done! Game files extracted to “${f}”.`,
    streamUnavailable: "this browser can't download large files in parts.",
    cancelled: "Cancelled.",
    error: "Error: ",
  },
};

const $ = (id) => document.getElementById(id);
const state = {
  lang: "es",
  profiles: [],
  statusMeta: {},
  pack: null,
  packName: "",
  game: null,
  busy: false,
  abort: null,
  compatState: "loading", // "loading" | "ready" | "error"
  compat: null, // web_bridge.recommend() result for the current game
};
const t = (key, ...args) => {
  const v = STRINGS[state.lang][key];
  return typeof v === "function" ? v(...args) : v;
};

// --- Python worker client ---

class PythonWorker {
  constructor() {
    this.worker = new Worker(new URL("../py-worker.js", import.meta.url));
    this.pending = new Map();
    this.nextId = 1;
    this.worker.onmessage = ({ data }) => {
      const p = this.pending.get(data.id);
      this.pending.delete(data.id);
      data.ok ? p.resolve(data.result) : p.reject(new Error(data.error));
    };
  }

  call(cmd, payload, transfer = []) {
    const id = this.nextId++;
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve, reject });
      this.worker.postMessage({ id, cmd, payload }, transfer);
    });
  }

  init() {
    return this.call("init");
  }

  loadCompat(compat, mobcat) {
    return this.call("loadCompat", { compat, mobcat });
  }

  recommend(payload) {
    return this.call("recommend", payload);
  }

  build(payload) {
    const transfer = [payload.xefu, payload.launcher, payload.logo].filter(Boolean);
    return this.call("build", payload, transfer);
  }
}

const python = new PythonWorker();
let launcherBytes = null;

// --- i18n ---

function applyLanguage() {
  document.documentElement.lang = state.lang;
  for (const el of document.querySelectorAll("[data-i18n]")) el.textContent = t(el.dataset.i18n);
  updateButtons();
  renderPackStatus();
  renderProfiles();
  renderGameInfo();
  renderCompat();
}

// --- rendering ---

function renderPackStatus() {
  const el = $("pack-status");
  el.className = "status";
  if (!state.packName) return (el.textContent = "");
  if (!state.pack) {
    el.classList.add("error");
    el.textContent = t("packNone");
    return;
  }
  const avail = availableProfiles(state.pack, state.profiles);
  if (state.profiles.length && !avail.length) {
    el.classList.add("error");
    el.textContent = t("packNoProfiles");
    return;
  }
  el.classList.add("ok");
  el.textContent = state.profiles.length ? t("packOk", avail.length, state.packName) : state.packName;
}

function renderProfiles() {
  const select = $("profile");
  const previous = select.value;
  select.replaceChildren();
  const avail = state.pack ? availableProfiles(state.pack, state.profiles) : [];
  const statuses = state.compat?.statuses ?? {};
  const recFn = state.compat?.rec?.recommended_filename;
  for (const p of avail) {
    let label = state.lang === "es" ? p.label_es : p.label_en;
    if (state.compat?.match) {
      label = `${p.filename === recFn ? "★ " : ""}${p.filename} — [${statusText(statuses[p.filename], true)}]`;
    }
    select.add(new Option(label, p.filename));
  }
  select.disabled = !avail.length;
  if (avail.some((p) => p.filename === previous)) select.value = previous;
  renderProfileDesc();
  updateButtons();
}

function renderProfileDesc() {
  const p = state.profiles.find((x) => x.filename === $("profile").value);
  $("profile-desc").textContent = p ? (state.lang === "es" ? p.description_es : p.description_en) : "";
}

function renderGameInfo() {
  const dl = $("game-info");
  const g = state.game;
  if (!g) return (dl.hidden = true);
  const rows = [
    [t("format"), g.kind === "folder" ? t("formatFolder") : g.label],
    [t("gameName"), g.xbeInfo?.titleName ?? g.sourceName],
    [t("titleId"), g.xbeInfo?.titleIdHex ?? "—"],
    [t("region"), g.xbeInfo?.regionLabel ?? "—"],
    [t("files"), `${g.files.length} (${g.xbeName})`],
    [t("size"), formatBytes(g.totalBytes)],
  ];
  dl.replaceChildren(
    ...rows.flatMap(([k, v]) => [
      Object.assign(document.createElement("dt"), { textContent: k }),
      Object.assign(document.createElement("dd"), { textContent: v }),
    ])
  );
  dl.hidden = false;
}

const mode = () => document.querySelector('input[name="mode"]:checked').value;
const dest = () => document.querySelector('input[name="dest"]:checked').value;

/** Enable the build button only when the chosen mode and destination can work, and explain why if not. */
function updateButtons() {
  const m = mode();
  const d = dest();
  const packReady = Boolean(state.pack && $("profile").value && launcherBytes);
  const large = m !== "nogame";
  let problem = null;
  if (m !== "extract" && !packReady) problem = "hintNeedPack";
  else if (m !== "nogame" && !state.game) problem = "hintNeedGame";
  else if (m === "extract" && state.game.kind !== "iso") problem = "hintNeedIso";
  else if (d === "zip" && large && !canSaveFile && !canStreamDownload) problem = "hintNoStream";

  let text;
  if (problem) text = t(problem);
  else if (d === "folder") text = t(m === "extract" ? "hintFolderExtract" : "hintFolder");
  else if (!large && !canSaveFile && !canStreamDownload) text = t("hintZipSmall");
  else text = t(canSaveFile ? "hintZipSave" : "hintZipStream") + (m === "extract" ? "" : " " + t("hintUnzipUsb"));
  $("build-hint").textContent = text;
  $("build-hint").classList.toggle("warn", Boolean(problem) && problem !== "hintNeedPack" && problem !== "hintNeedGame");
  $("build").disabled = state.busy || Boolean(problem);
  for (const id of ["pick-pack", "pick-game-iso", "pick-game-folder"]) $(id).disabled = state.busy;
  for (const el of document.querySelectorAll('input[name="mode"], input[name="dest"]')) el.disabled = state.busy;
  if (!canWriteDirectories) $("dest-folder").disabled = true;
}

function formatBytes(n) {
  if (n >= 1024 ** 3) return `${(n / 1024 ** 3).toFixed(2)} GB`;
  return `${(n / 1024 ** 2).toFixed(1)} MB`;
}

function log(msg) {
  $("log").textContent += msg + "\n";
  $("log").scrollTop = $("log").scrollHeight;
}

// --- ConsoleMods compatibility advisor (tools/compat_db.py running in Pyodide) ---

function statusText(key, short = false) {
  const m = state.statusMeta[key] ?? state.statusMeta.unknown;
  if (!m) return key ?? "";
  return m[`${short ? "short" : "label"}_${state.lang}`];
}

function statusRank(key) {
  return (state.statusMeta[key] ?? state.statusMeta.unknown)?.rank ?? -1;
}

/** Port of build_usb_package.list_available_xefu: {filename: usable with its xefutitle}. */
function availabilityMap() {
  if (!state.pack) return {};
  const avail = new Set(availableProfiles(state.pack, state.profiles).map((p) => p.filename));
  return Object.fromEntries(state.profiles.map((p) => [p.filename, avail.has(p.filename)]));
}

/** Port of game_loader.find_matching_configs for a folder pack. */
function matchingConfigs() {
  const tid = state.game?.xbeInfo?.titleIdHex;
  if (!state.pack || !tid) return [];
  return [...state.pack.values()]
    .filter((f) => /^configs\/[^/]+\.bin$/i.test(f.path) && f.path.split("/")[1].toUpperCase().startsWith(tid))
    .map((f) => f.path.split("/")[1])
    .sort();
}

let compatSeq = 0;

/** Re-run the match and recommendation, and auto-select the recommended XeFu like the desktop app. */
async function refreshCompat() {
  const seq = ++compatSeq;
  let result = null;
  if (state.game && state.compatState === "ready") {
    const g = state.game;
    try {
      result = await python.recommend({
        titleIdHex: g.xbeInfo?.titleIdHex,
        xbeTitle: g.xbeInfo?.titleName,
        sourceName: g.sourceName,
        available: availabilityMap(),
        hasCommunityConfig: matchingConfigs().length > 0,
      });
    } catch (err) {
      console.error(err);
    }
  }
  if (seq !== compatSeq) return;
  state.compat = result;
  renderProfiles();
  const rec = result?.rec;
  if (rec?.is_available_in_pack && [...$("profile").options].some((o) => o.value === rec.recommended_filename)) {
    $("profile").value = rec.recommended_filename;
  }
  renderProfileDesc();
  renderCompat();
  updateButtons();
}

function renderCompat() {
  const box = $("compat");
  const line = (text, cls) => Object.assign(document.createElement("p"), { textContent: text, className: cls ?? "" });
  const rows = [];
  const c = state.compat;
  if (state.compatState === "loading") rows.push(line(t("compatLoading"), "muted"));
  else if (state.compatState === "error") rows.push(line(t("compatError"), "muted"));
  else if (!state.game) rows.push(line(t("compatNoGame"), "muted"));
  else if (!c?.match) rows.push(line(t("compatNotFound"), "muted"));
  else {
    const m = c.match;
    const rec = c.rec;
    const title = document.createElement("p");
    title.className = "title";
    const pill = Object.assign(document.createElement("span"), {
      className: `pill ${m.overall_status}`,
      textContent: statusText(m.overall_status),
    });
    const name = Object.assign(document.createElement("strong"), { textContent: m.name });
    const via = Object.assign(document.createElement("span"), {
      className: "muted",
      textContent: `ConsoleMods, ${t("via")[m.method] ?? m.method}`,
    });
    title.append(pill, name, via);
    rows.push(title);

    const selected = $("profile").value;
    const recFn = rec.recommended_filename;
    let recText;
    if (state.pack && !rec.is_available_in_pack) recText = t("recMissing", recFn);
    else if (!selected) recText = t("recPlain", recFn);
    else if (selected === recFn) recText = t("recAuto", recFn);
    else recText = t("recManual", recFn, selected);
    rows.push(line(`${recText} — ${statusText(rec.recommended_status)}`));
    rows.push(line(t("reasons")[rec.reason_key] ?? "", "muted"));

    if (selected && selected !== recFn && statusRank(c.statuses[selected]) < statusRank(rec.recommended_status)) {
      rows.push(line(t("selWarn", selected, statusText(c.statuses[selected]), recFn), "warn"));
    }
    const alts = rec.alternatives.map(([fn, st]) => `${fn} (${statusText(st, true)})`);
    rows.push(line(alts.length ? t("alts", alts.join(", ")) : t("noAlts"), "muted"));
    if (m.known_issues) rows.push(line(t("issues", m.known_issues), "muted"));
  }
  const tid = state.game?.xbeInfo?.titleIdHex;
  if (state.game && state.pack && tid) {
    const cfgs = matchingConfigs();
    rows.push(line(cfgs.length ? t("cfgFound", cfgs.join(", ")) : t("cfgNone", tid), "muted"));
  }
  box.replaceChildren(...rows);
}

async function loadCompatList(sources) {
  try {
    const get = async (url, required) => {
      const res = await fetch(url).catch((err) => (required ? Promise.reject(err) : null));
      if (!res?.ok) {
        if (required) throw new Error(`${url} (${res?.status})`);
        return null;
      }
      return res.text();
    };
    const [compat, mobcat] = await Promise.all([get(sources.compat, true), get(sources.mobcat, false)]);
    const info = await python.loadCompat(compat, mobcat);
    if (!info.entries) throw new Error("empty compatibility list");
    state.compatState = "ready";
  } catch (err) {
    console.error(err);
    state.compatState = "error";
  }
  await refreshCompat();
}

// --- pickers ---

async function pickDirectory(id) {
  if (canPickDirectories) {
    const handle = await window.showDirectoryPicker({ id, mode: "read" });
    return { name: handle.name, files: await filesFromDirectoryHandle(handle) };
  }
  return null; // fall back to <input webkitdirectory>
}

function ignoreAbort(fn) {
  return async (...args) => {
    try {
      await fn(...args);
    } catch (err) {
      if (err.name !== "AbortError") showError(err);
    }
  };
}

function showError(err) {
  console.error(err);
  log(t("error") + (err?.message ?? err));
}

function setPack(name, files) {
  state.packName = name;
  state.pack = resolveCompatPack(files);
  renderPackStatus();
  renderProfiles();
  refreshCompat();
}

async function setGame(loader) {
  state.game = null;
  renderGameInfo();
  $("progress-label").textContent = t("reading");
  try {
    state.game = await loader();
    $("title").value = state.game.xbeInfo?.titleName ?? state.game.sourceName;
  } finally {
    $("progress-label").textContent = "";
    renderGameInfo();
    updateButtons();
    refreshCompat();
  }
}

$("pick-pack").addEventListener(
  "click",
  ignoreAbort(async () => {
    const picked = await pickDirectory("xefu-pack");
    if (!picked) return $("pack-input").click();
    setPack(picked.name, picked.files);
  })
);
$("pack-input").addEventListener("change", (e) => {
  const files = filesFromInput(e.target.files);
  const name = e.target.files[0]?.webkitRelativePath.split("/")[0] || "Compatibility";
  setPack(name, files);
});

$("pick-game-iso").addEventListener("click", () => $("game-iso-input").click());
$("game-iso-input").addEventListener(
  "change",
  ignoreAbort(async (e) => {
    const file = e.target.files[0];
    if (file) await setGame(() => inspectGameIso(file));
  })
);

$("pick-game-folder").addEventListener(
  "click",
  ignoreAbort(async () => {
    const picked = await pickDirectory("xbox-game");
    if (!picked) return $("game-folder-input").click();
    await setGame(() => inspectGameFolder(picked.files, picked.name));
  })
);
$("game-folder-input").addEventListener(
  "change",
  ignoreAbort(async (e) => {
    const files = filesFromInput(e.target.files);
    const name = e.target.files[0]?.webkitRelativePath.split("/")[0] || "game";
    await setGame(() => inspectGameFolder(files, name));
  })
);

$("profile").addEventListener("change", () => {
  renderProfileDesc();
  renderCompat();
  updateButtons();
});
for (const el of document.querySelectorAll('input[name="mode"], input[name="dest"]')) {
  el.addEventListener("change", updateButtons);
}
$("lang").addEventListener("change", (e) => {
  state.lang = e.target.value;
  localStorage.setItem("lang", state.lang);
  applyLanguage();
});

// --- build ---

function outputName() {
  const title = $("title").value || state.game?.xbeInfo?.titleName || state.game?.sourceName || "XboxClassic";
  return sanitizeFolderName(title);
}

async function openOutput(m) {
  if (dest() === "folder") return DirectoryOutput.pick();
  try {
    return await ZipOutput.open(`${outputName()}${m === "extract" ? " (game)" : ""}.zip`, m !== "nogame");
  } catch (err) {
    if (err.message === "streaming-unavailable") throw new Error(t("streamUnavailable"));
    throw err;
  }
}

async function runBuild() {
  const m = mode();
  // Opening the destination must happen first, while the click still counts as a user gesture.
  const out = await openOutput(m);
  const profile = state.profiles.find((p) => p.filename === $("profile").value);
  state.busy = true;
  state.abort = new AbortController();
  updateButtons();
  $("log").textContent = "";
  $("cancel").hidden = false;
  const bar = $("progress");
  bar.hidden = false;
  bar.value = 0;
  let lastPaint = 0;
  const common = {
    game: state.game,
    out,
    log,
    progress: (done, total, label) => {
      const now = performance.now();
      if (now - lastPaint < 100 && done < total) return;
      lastPaint = now;
      bar.value = total ? done / total : 1;
      $("progress-label").textContent = `${formatBytes(done)} / ${formatBytes(total)} — ${label}`;
    },
    signal: state.abort.signal,
  };
  const opts = {
    titleName: $("title").value,
    createSubfolder: $("opt-subfolder").checked,
    includeGame: m === "full",
    auroraCustomize: $("opt-aurora").checked,
    showLogo: $("opt-logo").checked,
    hideSignout: $("opt-signout").checked,
    forceMountD: $("opt-mountd").checked,
  };

  try {
    let result;
    if (m === "extract") {
      result = await extractGame({ ...common, opts });
    } else {
      result = await buildPackage({
        ...common,
        pack: state.pack,
        profile,
        python,
        launcher: launcherBytes,
        opts,
      });
    }
    bar.value = 1;
    $("progress-label").textContent = "";
    if (m === "extract") log(t("doneExtract", out instanceof ZipOutput ? out.label : `${out.label}/${result.folder}`));
    else if (out instanceof ZipOutput) log(t("doneZip", out.label));
    else log(t("doneFolder", `${out.label}/${result.folder}`));
    if (m === "nogame") log(t("doneNoGame"));
  } catch (err) {
    await out.abort(err);
    if (err.name === "AbortError") log(t("cancelled"));
    else showError(err);
  } finally {
    state.busy = false;
    state.abort = null;
    $("cancel").hidden = true;
    updateButtons();
  }
}

$("build").addEventListener("click", ignoreAbort(runBuild));
$("cancel").addEventListener("click", () => state.abort?.abort());

// --- startup ---

state.lang = localStorage.getItem("lang") ?? (navigator.language.toLowerCase().startsWith("es") ? "es" : "en");
$("lang").value = state.lang;
$("browser-warning").hidden = canWriteDirectories;
if (!canWriteDirectories) $("dest-zip").checked = true;
applyLanguage();

Promise.all([
  python.init(),
  fetch(new URL("../assets/default.xex", import.meta.url)).then((r) => {
    if (!r.ok) throw new Error(`assets/default.xex (${r.status})`);
    return r.arrayBuffer();
  }),
])
  .then(([init, launcher]) => {
    state.profiles = init.profiles;
    state.statusMeta = init.statusMeta;
    loadCompatList(init.compatSources);
    launcherBytes = new Uint8Array(launcher);
    $("engine-status").textContent = t("engineReady");
    $("engine-status").dataset.i18n = "engineReady";
    renderPackStatus();
    renderProfiles();
    updateButtons();
  })
  .catch((err) => {
    $("engine-status").textContent = t("engineError") + err.message;
    delete $("engine-status").dataset.i18n;
    console.error(err);
  });
