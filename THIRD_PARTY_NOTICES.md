# Third-Party Notices

## xsdk (xenosworks)

The precompiled clean-room Xbox 360 launcher [`assets/default.xex`](assets/default.xex) is built from [`launcher/`](launcher/main.c) using **xsdk** by xenosworks (MIT License, no Microsoft tooling and no leaked SDK material).

```
MIT License (xsdk) — Copyright (c) Mena / xenosworks
```

`libxsdk.a` linked into `assets/default.xex` includes code derived from **libxenon** and **Xenia** under the 3-clause BSD license below:

### libxenon

```
Copyright (c) 2009, free60.org
USB Stack Copyright (c) 2000,2001,2002,2003,2005, Broadcom Corporation

All rights reserved.

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are met:
    * Redistributions of source code must retain the above copyright
      notice, this list of conditions and the following disclaimer.
    * Redistributions in binary form must reproduce the above copyright
      notice, this list of conditions and the following disclaimer in the
      documentation and/or other materials provided with the distribution.
    * Neither the name of the copyright holder nor the names of its
      contributors may be used to endorse or promote products derived
      from this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY free60.org ''AS IS'' AND ANY
EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED
WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
DISCLAIMED. IN NO EVENT SHALL free60.org BE LIABLE FOR ANY
DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES
(INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES;
LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND
ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT
(INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS
SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE
```

### Xenia

```
Copyright (c) 2015, Ben Vanik.
All rights reserved.

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are met:
    * Redistributions of source code must retain the above copyright
      notice, this list of conditions and the following disclaimer.
    * Redistributions in binary form must reproduce the above copyright
      notice, this list of conditions and the following disclaimer in the
      documentation and/or other materials provided with the distribution.
    * Neither the name of the project nor the
      names of its contributors may be used to endorse or promote products
      derived from this software without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND
ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED
WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
DISCLAIMED. IN NO EVENT SHALL BEN VANIK BE LIABLE FOR ANY
DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES
(INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES;
LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND
ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT
(INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS
SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE
```

---

## py7zr (Python Dependency, Not Bundled)

`setup.bat` installs [py7zr](https://github.com/miurahr/py7zr) (LGPL-2.1-or-later) from PyPI to read `.7z` archives. It is not redistributed in this repository.

---

## Optional Runtime Compatibility Metadata (Not Bundled in This Repository)

When running the GUI, XeFu-USB-Patcher can optionally download and locally cache compatibility metadata into `data/` (gitignored):

- **ConsoleMods Wiki Compatibility List & Xenon Fusion Emulator Guide**  
  - Source: <https://consolemods.org/wiki/Xbox_360:Original_Xbox_Games_Compatibility_List> and <https://consolemods.org/wiki/Xbox_360:Xenon_Fusion_Emulator>  
  - License: Creative Commons Attribution-ShareAlike 4.0 International (CC BY-SA 4.0)
- **MobCat's Original Xbox Title ID Database & GitHub JSON Mirror (`portellam/xbox-and-xbox-360-title-data`)**  
  - Source: <https://github.com/portellam/xbox-and-xbox-360-title-data>  
  - Used only at runtime to populate the local compatibility cache (`data/`) and cross-reference `default.xbe` Title IDs.

## Pyodide (web version)

The web version under [`web/`](web/) loads **Pyodide** (Mozilla Public License 2.0, <https://github.com/pyodide/pyodide>) from the jsDelivr CDN at runtime to run `tools/patch_xefu.py` and `tools/xex_lib.py` in the browser. Pyodide is not redistributed in this repository.
