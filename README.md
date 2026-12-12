# XeFu-USB-Patcher

*Language / Idioma: **English** | [Español (README.es.md)](README.es.md)*

**XeFu-USB-Patcher** packages Original Xbox games to run on **RGH / JTAG Xbox 360** consoles **directly from USB, with no internal hard drive (`HddX`) required** (ideal for Xbox 360 E / 4 GB Slim models without an internal HDD).

It combines:
1. A clean-room Xbox 360 launcher (`assets/default.xex`, built from [`launcher/main.c`](launcher/main.c) with MIT-licensed **xsdk**) that redirects `\??\X:`, `\??\Y:`, and `\??\cache:` to your USB folder and boots XeFu with `XamLoaderLaunchTitleEx`.
2. A dynamic PowerPC binary patcher ([`tools/patch_xefu.py`](tools/patch_xefu.py)) that removes `HddX` symbolic-link overwrites and stubs `XMountUtilityDrive` (avoiding raw `\Device\Harddisk0\partition0` offset `0x800` writes), then repacks a valid SHA-1 verified `XEX2`.
   It also makes XeFu turn hypervisor page protection back on at startup (freeboot syscall 0, op 3). xeBuild images run with it off, which makes XeFu crash on its first user-mode instruction. DashLaunch only re-enables it for XEXs launched from `HddX` (`\Device\Harddisk0\SystemPartition\Compatibility`). Protection then stays on until you reboot, so reboot the console if some homebrew misbehaves after playing.
3. A bilingual (**English / Español**) CustomTkinter desktop GUI ([`gui/app.py`](gui/app.py)) with built-in **XDVDFS** (`.iso` / `.xiso`), **`.zip`**, **`.7z`**, and **unpacked folder** extraction, Windows USB drive detection, community `Configs\` matching, **ConsoleMods compatibility indicator & auto-recommended XeFu** (across all 13 XeFu variants), and Aurora Title Name / Title ID injection.

---

## ⚠️ Files Not Provided by This Repository (Where to Place Them)

> **Legal Notice:** This repository contains **zero Microsoft binaries** (`xefu*.xex`, `xefutitle*.xex`, Original Xbox dashboard files) and **zero copyrighted game assets**. You must supply your own Xbox 360 Backwards Compatibility pack and your own Original Xbox game backup.

### 1. XeFu Compatibility Pack (User-Supplied)
You can place your compatibility pack in **either** of these ways:
- **Option A (Auto-detected on startup):** Place the `Compatibility` folder inside `Hacked_Xefu_Pack\Compatibility\` at the root of this project:
  ```text
  XeFu-USB-Patcher/
  ├── assets/default.xex                (included)
  ├── gui/                              (included)
  ├── tools/                            (included)
  └── Hacked_Xefu_Pack/                 <-- YOU create/place this folder (gitignored)
      └── Compatibility/
          ├── config_loader_xefu7.xex   (and xefu.xex..xefu7b.xex, xefu2019.xex, xefu2021a/b/c.xex)
          ├── xefutitle7.xex            (and xefutitle5/6/7b/2019/2021.xex)
          ├── Configs/                  (optional community *.bin configs for config_loader_xefu7)
          └── dash/                     (optional Original Xbox dash files)
  ```
- **Option B (Anywhere on disk):** Keep your `Compatibility/` folder or `.zip` / `.7z` pack anywhere on your PC and select it inside the GUI under **2. XeFu Emulator & Compatibility Pack** (the path is saved automatically in `settings.json`).

### 2. Original Xbox Game (User-Supplied)
Your game can live **anywhere** on your PC. Simply choose it in the GUI (Step 1) in any of these supported formats:
- **Unpacked folder** containing `default.xbe` (and its game files)
- **`.iso` or `.xiso` image** (both raw **XISO** and full **Redump / XGD1 DVD ISOs** are extracted natively in pure Python — no `extract-xiso` needed)
- **`.zip` or `.7z` archive** containing either the unpacked game files or an `.iso` / `.xiso` inside

---

## Quick Start (Windows)

1. Run **`setup.bat`** (double-click).
   - Creates `.venv` and installs `customtkinter`, `pillow`, `cryptography`, and `py7zr`.
   - Uses the included clean-room [`assets/default.xex`](assets/default.xex) (no WSL or Xbox 360 SDK needed unless you want to recompile `launcher/` yourself).
2. Run **`start.bat`** (or `iniciar.bat`) to launch the GUI.
3. In the GUI:
   - Pick your **Original Xbox Game** (`.iso`, `.xiso`, `.zip`, `.7z`, or unpacked folder) — `default.xbe` metadata (Title, Title ID, Region, matching `Configs\*.bin`) is read automatically.
   - Verify your **XeFu Pack** and choose the **XeFu version** (`config_loader_xefu7.xex` recommended).
   - Pick a detected **USB drive** (or any output folder) and click **Build Xbox 360 Package**.
4. Copy the generated folder to `Usb0:\BC\<Game Name>\` on your USB drive (if you didn't write directly to the USB) and launch `default.xex` from **Aurora**.

---

## Generated USB Output Layout

Each packaged game is completely self-contained:

```text
Usb0:\BC\<Game Name>\
├── default.xex                  (customized with the game's Title & Title ID for Aurora)
├── xefu_usb.ini                 (xefu=, xefutitle=, xbe=, skip_logo=, region_flags=)
├── hddx\
│   └── Compatibility\
│       ├── config_loader_xefu7.xex   (patched for USB, SHA-1 verified)
│       ├── xefutitle7.xex            (or xefutitle.xex for 2019/2021 builds)
│       ├── Configs\
│       └── dash\
├── xbox1\
│   ├── TDATA\                   (save data)
│   └── UDATA\
├── cache\
│   ├── Xbox0\
│   ├── Xbox1\
│   └── Xbox2\
└── game\
    ├── default.xbe
    └── <extracted game files>
```

---

## Supported XeFu Versions

| XeFu Binary | Companion DLL Copied As | Notes |
| --- | --- | --- |
| `config_loader_xefu7.xex` | `xefutitle7.xex` | **Recommended.** Loads community `Configs\*.bin` fixes. |
| `xefu7.xex` | `xefutitle7.xex` | Classic 2007 Xbox 360 XeFu 7. |
| `xefu7b.xex` | `xefutitle7b.xex` | 2007 7b variant. |
| `xefu2019.xex` | `xefutitle.xex` | Xbox One (2019) build (`xefutitle2019.xex` renamed automatically). |
| `xefu2021a.xex` / `b` / `c` | `xefutitle.xex` | Xbox One / Series 2021 builds (`xefutitle2021.xex` renamed automatically). |
| `xefu6.xex` | `xefutitle6.xex` | Late-2006 build for older titles that regressed in XeFu 7. |
| `xefu5.xex` | `xefutitle5.xex` | Mid-2006 build paired with `xefutitle5.xex`. |
| `xefu.xex`, `xefu1_1.xex`, `xefu2.xex`, `xefu3.xex` | *(self-contained)* | Early 2005–2006 builds (`xefutitle=none`). |

---

## Compatibility Indicator & XeFu Advisor

- **Color-coded rating** (**Official**, **Playable**, **In-Game**, **Menus**, **Unplayable**, **Untested**) matched automatically by `default.xbe` Title ID (via MobCat's DB), XBE Title Name, or filename against the [ConsoleMods Compatibility List](https://consolemods.org/wiki/Xbox_360:Original_Xbox_Games_Compatibility_List).
- **Automatic XeFu recommendation** across all 13 XeFu variants, plus a **More details** matrix showing status per XeFu, viable alternatives, `Known Issues`, `Tested By`, and direct links to ConsoleMods ([Compatibility List](https://consolemods.org/wiki/Xbox_360:Original_Xbox_Games_Compatibility_List) and [Xenon Fusion Emulator](https://consolemods.org/wiki/Xbox_360:Xenon_Fusion_Emulator)).
- **Compatibility List browser**: search/filter all ~1,021 titles, manually link a match, update the local cache from the open GitHub mirror, or import an `.html` page saved directly from ConsoleMods.

---

## Command-Line Usage & Building from Source

### CLI Packager
```bash
.venv\Scripts\python.exe tools\build_usb_package.py ^
  --xefu-dir Hacked_Xefu_Pack\Compatibility ^
  --launcher assets\default.xex ^
  --game "path\to\game.iso" ^
  --xefu config_loader_xefu7.xex ^
  --create-subfolder ^
  --output "E:\BC"
```

### Recompiling `default.xex` (Optional, WSL + xsdk)
If you want to rebuild [`launcher/main.c`](launcher/main.c) from source using [xenosworks/xsdk](https://github.com/xenosworks/xsdk):
```bash
cmake -S launcher -B build/launcher -DCMAKE_TOOLCHAIN_FILE=/home/estan/Xbox-360-SDK/cmake/xsdk.cmake
cmake --build build/launcher
```
Or run `setup.bat -RebuildLauncher` on a machine with WSL + `xsdk`.

### Console Debugging
- `default.xex` writes a startup log to `default.log` beside itself on the USB drive (showing symbolic links, `LaunchData`, and any missing files).
- Enabling **Network log** in **Advanced options** creates `net_log.txt` (`<PC_IP> <PORT>`) beside `default.xex` for real-time logging via `xsdk`'s `tools/net_log.py`.

---

## Project Structure & Documentation

- [`gui/app.py`](gui/app.py), [`gui/compat_dialogs.py`](gui/compat_dialogs.py) & [`gui/i18n.py`](gui/i18n.py) — Bilingual CustomTkinter desktop interface (`EN` / `ES`)
- [`launcher/main.c`](launcher/main.c) & [`launcher/CMakeLists.txt`](launcher/CMakeLists.txt) — Native `xsdk` launcher
- [`tools/xex_lib.py`](tools/xex_lib.py) — Pure-Python XEX2 parser, LZX/Basic decompressor, repacker, Aurora XDBF/TitleID injector, SHA-1 verifier
- [`tools/patch_xefu.py`](tools/patch_xefu.py) — Signature-based multi-XeFu PowerPC binary patcher (all 13 builds)
- [`tools/compat_db.py`](tools/compat_db.py) — ConsoleMods compatibility DB cache, HTML importer, Title ID matcher, XeFu recommender
- [`tools/game_loader.py`](tools/game_loader.py) — XBE parser, XDVDFS (`.iso`/`.xiso`) extractor, `.zip` / `.7z` extractor, Windows USB detector
- [`tools/build_usb_package.py`](tools/build_usb_package.py) — End-to-end USB package builder
- [`tools/test_patcher.py`](tools/test_patcher.py) — Automated test suite
- [`docs/xefu7_analysis.md`](docs/xefu7_analysis.md) — Reverse-engineering notes (stages 2 & 3)

## License & Credits

- Licensed under the **MIT License** — see [`LICENSE`](LICENSE).
- Built with [xenosworks/xsdk](https://github.com/xenosworks/xsdk); required third-party notices for `assets/default.xex` are in [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).
