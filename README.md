# XeFu-USB-Patcher

*Language / Idioma: **English** | [Español (README.es.md)](README.es.md)*

**XeFu-USB-Patcher** prepares **Original Xbox** games to run on an **RGH or JTAG Xbox 360 directly from USB, with no internal hard drive** or `HddX` partition. It is ideal for an Xbox 360 E or a 4 GB model.

Pick the game in a window, click one button, and you get a folder ready to copy to your USB drive and open from Aurora.

![XeFu-USB-Patcher main window](docs/images/gui-en.png)

---

## What You Need

**On the console**
- An Xbox 360 with **RGH or JTAG** and a launcher such as **Aurora**.
- A USB stick or drive the console can read (for example, FAT32).

**On the PC**
- Windows 10 or 11.
- [Python 3.10 or newer](https://www.python.org/downloads/). Tick **"Add python.exe to PATH"** when installing it.
- An internet connection the first time, to install the components.

**Files you must supply yourself**
- A **XeFu compatibility pack** (`Compatibility` folder).
- Your own copy of the **Original Xbox game**.

> **Legal notice:** this repository contains no Microsoft binaries (`xefu*.xex`, `xefutitle*.xex`, Original Xbox dashboard files) and no games. Each user supplies their own.

---

## Installation and First Use

### 1. Download this repository

You need **the whole repository** on your PC. Downloading only `default.xex` or another single file is not enough.

**Option A: download the ZIP (easiest)**
1. Download [XeFu-USB-Patcher as a ZIP](https://github.com/oktanon/XeFu-USB-Patcher/archive/refs/heads/main.zip), or click the green **Code → Download ZIP** button on the [repository page](https://github.com/oktanon/XeFu-USB-Patcher).
2. **Extract the whole ZIP** to a folder, for example `C:\XeFu-USB-Patcher`. Don't run anything from inside the ZIP.

**Option B: clone it with [Git](https://git-scm.com/downloads)**
```bash
git clone https://github.com/oktanon/XeFu-USB-Patcher.git
```

### 2. Install the components

Open the folder and double-click **`setup.bat`**. You only need to do this once: it creates a private environment in `.venv` and installs `customtkinter`, `pillow`, `cryptography`, and `py7zr` there.

### 3. Add your XeFu pack

Copy your pack's `Compatibility` folder into `Hacked_Xefu_Pack` (create that folder if it doesn't exist). The app detects it automatically:

```text
XeFu-USB-Patcher/
├── setup.bat
├── start.bat
└── Hacked_Xefu_Pack/                 <-- create this one yourself
    └── Compatibility/
        ├── config_loader_xefu7.xex   (and the other xefu*.xex files)
        ├── xefutitle7.xex            (and the other xefutitle*.xex files)
        ├── Configs/                  (optional community *.bin configs)
        └── dash/                     (optional Original Xbox dash files)
```

You can also keep the pack anywhere else, as a folder, `.zip`, or `.7z`, and select it in the app.

### 4. Build the package

1. Double-click **`start.bat`**.
2. **Game:** choose your game. It can be:
   - an unpacked folder containing `default.xbe`;
   - an `.iso` or `.xiso` image (XISO or Redump);
   - a `.zip` or `.7z` containing the game files or an `.iso`/`.xiso`. Password-protected or BCJ2-compressed `.7z` files must be unpacked by hand.
3. **XeFu:** keep the version the app recommends for that game.
4. **Output:** choose your USB drive, or any folder on the PC.
5. Click **Build Xbox 360 Package**.

### 5. Play

1. If you built the package on the PC, copy the **whole** game folder to the USB drive, for example to `Usb0:\BC\<Game Name>\`.
2. Connect the drive to the console and open that folder's `default.xex` from **Aurora**.

---

## Web Version (Beta, No Install)

There is also a version that runs entirely in the browser: **<https://oktanon.github.io/XeFu-USB-Patcher/>**.

- Choose your `Compatibility` folder and your game (`.iso`/`.xiso` or an unpacked folder). No need to extract the ISO first: Windows and 7-Zip only see the video partition of Redump ISOs, but the page reads the game partition.
- Choose what to build: the full package, the package without the game, or **only the game files extracted from the ISO**.
- Choose where: straight **into a folder** (your USB drive or any folder on the PC, Chrome/Edge only), or **into a `.zip`** you extract to the USB drive later. The `.zip` works in every browser, Firefox included, and is written as it's built, so even an 8 GB game never has to fit in memory.
- Nothing is uploaded. Your XeFu files and your game are processed on your own PC; the page only downloads its Python engine ([Pyodide](https://pyodide.org)) the first time.
- Like the desktop app, it looks the game up in the ConsoleMods compatibility list and auto-selects the recommended XeFu version.
- The beta doesn't read `.zip`/`.7z` games yet. Use the desktop app for those.

To try it locally: `python tools/build_web.py --serve`, then open <http://127.0.0.1:8000>.

## Games Tested on Console

Tested from USB on an RGH Xbox 360 E:

| Game | XeFu | Result |
| --- | --- | --- |
| The Simpsons: Hit & Run | `config_loader_xefu7.xex` | Plays and saves |
| Crash Tag Team Racing | `config_loader_xefu7.xex` | Boots and saves |
| Half-Life 2 | `xefu5.xex` | Boots and saves |
| Sonic Riders | `config_loader_xefu7.xex` | Boots and saves |

These were short tests: none of the games was played to the end. The other XeFu versions pass the automated tests on the PC but have not been tried on a console yet.

---

## Saved Games

Saves stay on the USB drive, inside each game's folder, under **`xbox1\`**. Some games use `xbox1\UDATA\` and others `xbox1\TDATA\`, so always treat the `xbox1` folder as one unit.

- **To back them up:** copy the whole `xbox1` folder to your PC.
- **To restore them:** copy it back into the same game's folder.
- **If you rebuild the package:** build over the same folder and your saves are kept. If you delete the old folder from the USB drive instead, back up `xbox1` first.

---

## How to Update

1. Get the new version:
   - **ZIP:** download it again and extract it over your folder, replacing the files. Your pack and settings are not part of the ZIP, so they are kept.
   - **Git:** run `git pull` in the folder.
2. Run **`setup.bat`** again, in case there are new components.
3. **Rebuild the games already on your USB drive** if you want them to get the fixes. Each package keeps the patched XeFu and launcher it was created with. Read [Saved Games](#saved-games) first.

---

## Common Problems

**The Xbox logo doesn't appear at startup.**
Check that `xefu_usb.ini` says `show_logo=1` and that `hddx\Compatibility\xbox_logo.xex` exists. That file is created from your pack's `xbox.xex` when you build the package. If the pack doesn't include it, the game starts without the logo.

**The game doesn't start with the logo enabled.**
Set `show_logo=0` in `xefu_usb.ini` to open XeFu directly.

**A message says the profile was signed out.**
You can ignore it: the profile is still signed in. To hide it, rebuild the package with the latest version and keep `hide_signout=1` in `xefu_usb.ini`.

### `xefu_usb.ini` Options

The file is next to `default.xex`. You can edit it with Notepad without rebuilding the package:

| Option | Value | Effect |
| --- | --- | --- |
| `show_logo` | `1` / `0` | Shows or skips the original Xbox logo |
| `hide_signout` | `1` / `0` | Hides or allows the signed-out message |

You choose the initial values in **Advanced options** when building the package.

### How to report a problem

Before reporting, rebuild the package with the latest version and try another XeFu from the list. Compatibility varies a lot between games.

If it still fails, open a [GitHub issue](https://github.com/oktanon/XeFu-USB-Patcher/issues) with:
- The game's name, region, and **Title ID** (shown in the app).
- The **XeFu** you used, and whether you tried others.
- Your console model, and whether it is RGH or JTAG.
- What you see on screen and when it fails. A photo helps a lot.
- The **`default.log`** and **`xefu_usb.ini`** files from the game's folder on the USB drive.

Don't upload game or XeFu files.

---

# Technical Information

## How It Works

1. A clean-room Xbox 360 launcher (`assets/default.xex`, built from [`launcher/main.c`](launcher/main.c) with MIT-licensed **xsdk**) that redirects `\??\X:`, `\??\Y:`, and `\??\cache:` to your USB folder and boots XeFu with `XamLoaderLaunchTitleEx`.
2. A dynamic PowerPC binary patcher ([`tools/patch_xefu.py`](tools/patch_xefu.py)) that removes `HddX` symbolic-link overwrites and stubs `XMountUtilityDrive` (avoiding raw `\Device\Harddisk0\partition0` offset `0x800` writes), then repacks a valid SHA-1 verified `XEX2`.
   It also makes XeFu turn hypervisor page protection back on at startup (freeboot syscall 0, op 3). xeBuild images run with it off, which makes XeFu crash on its first user-mode instruction. DashLaunch only re-enables it for XEXs launched from `HddX` (`\Device\Harddisk0\SystemPartition\Compatibility`). Protection then stays on until you reboot, so reboot the console if some homebrew misbehaves after playing.
   It also cancels the profile sign-out and sign-in (`XamUserLogon`) when `hide_signout=1`, and patches `xbox.xex` to show the logo and open the chosen XeFu from USB (`show_logo=1`).
3. A bilingual (**English / Español**) CustomTkinter desktop GUI ([`gui/app.py`](gui/app.py)) with built-in **XDVDFS** (`.iso` / `.xiso`), **`.zip`**, **`.7z`**, and **unpacked folder** extraction, Windows USB drive detection, community `Configs\` matching, **ConsoleMods compatibility indicator & auto-recommended XeFu** (across all 13 XeFu variants), and Aurora Title Name / Title ID injection.

## Generated USB Output Layout

Each packaged game is completely self-contained:

```text
Usb0:\BC\<Game Name>\
├── default.xex                  (customized with the game's Title & Title ID for Aurora)
├── xefu_usb.ini                 (xefu=, xefutitle=, xbe=, show_logo=, hide_signout=, region_flags=)
├── hddx\
│   └── Compatibility\
│       ├── config_loader_xefu7.xex   (patched for USB, SHA-1 verified)
│       ├── xefutitle7.xex            (or xefutitle.xex for 2019/2021 builds)
│       ├── xbox_logo.xex             (patched xbox.xex: shows the logo and opens XeFu)
│       ├── Configs\
│       └── dash\
├── xbox1\                       (saved games)
│   ├── TDATA\
│   └── UDATA\
├── cache\
│   ├── Xbox0\
│   ├── Xbox1\
│   └── Xbox2\
└── game\
    ├── default.xbe
    └── <extracted game files>
```

## Supported XeFu Versions

| XeFu Binary | Companion DLL Copied As | Notes |
| --- | --- | --- |
| `config_loader_xefu7.xex` | `xefutitle7.xex` | General choice. Loads community `Configs\*.bin` fixes. |
| `xefu7.xex` | `xefutitle7.xex` | Classic 2007 Xbox 360 XeFu 7. |
| `xefu7b.xex` | `xefutitle7b.xex` | 2007 7b variant. |
| `xefu2019.xex` | `xefutitle.xex` | Xbox One (2019) build (`xefutitle2019.xex` renamed automatically). |
| `xefu2021a.xex` / `b` / `c` | `xefutitle.xex` | Xbox One / Series 2021 builds (`xefutitle2021.xex` renamed automatically). |
| `xefu6.xex` | `xefutitle6.xex` | Late-2006 build for older titles that regressed in XeFu 7. |
| `xefu5.xex` | `xefutitle5.xex` | Mid-2006 build paired with `xefutitle5.xex`. |
| `xefu.xex`, `xefu1_1.xex`, `xefu2.xex`, `xefu3.xex` | *(self-contained)* | Early 2005–2006 builds (`xefutitle=none`). |

## Compatibility Indicator & XeFu Advisor

- **Color-coded rating** (**Official**, **Playable**, **In-Game**, **Menus**, **Unplayable**, **Untested**) matched automatically by `default.xbe` Title ID (via MobCat's DB), XBE Title Name, or filename against the [ConsoleMods Compatibility List](https://consolemods.org/wiki/Xbox_360:Original_Xbox_Games_Compatibility_List).
- **Automatic XeFu recommendation** across all 13 XeFu variants, plus a **More details** matrix showing status per XeFu, viable alternatives, `Known Issues`, `Tested By`, and direct links to ConsoleMods ([Compatibility List](https://consolemods.org/wiki/Xbox_360:Original_Xbox_Games_Compatibility_List) and [Xenon Fusion Emulator](https://consolemods.org/wiki/Xbox_360:Xenon_Fusion_Emulator)).
- **Compatibility List browser**: search/filter all ~1,021 titles, manually link a match, update the local cache from the open GitHub mirror, or import an `.html` page saved directly from ConsoleMods.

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
cmake -S launcher -B build/launcher -DCMAKE_TOOLCHAIN_FILE=$HOME/Xbox-360-SDK/cmake/xsdk.cmake
cmake --build build/launcher
```
Or run `setup.bat -RebuildLauncher` on a machine with WSL + `xsdk`.

### Console Debugging
- `default.xex` writes a startup log to `default.log` beside itself on the USB drive (showing symbolic links, `LaunchData`, and any missing files). `mkdir ... failed: 0xC0000035` lines only mean the folder already existed.
- Enabling **Network log** in **Advanced options** creates `net_log.txt` (`<PC_IP> <PORT>`) beside `default.xex` for real-time logging via `xsdk`'s `tools/net_log.py`.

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
