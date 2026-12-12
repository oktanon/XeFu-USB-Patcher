# XeFu-USB-Patcher

*Language / Idioma: [English (README.md)](README.md) | **Español***

**XeFu-USB-Patcher** empaqueta juegos de **Xbox original** para ejecutarlos en consolas **Xbox 360 RGH / JTAG** **directamente desde USB, sin necesitar disco duro interno ni partición `HddX`** (ideal para Xbox 360 E o modelos de 4 GB sin disco interno).

Incluye:
1. Un lanzador clean-room para Xbox 360 (`assets/default.xex`, compilado desde [`launcher/main.c`](launcher/main.c) con **xsdk** bajo licencia MIT) que redirige `\??\X:`, `\??\Y:` y `\??\cache:` hacia tu carpeta USB y arranca XeFu mediante `XamLoaderLaunchTitleEx`.
2. Un parcheador PowerPC dinámico ([`tools/patch_xefu.py`](tools/patch_xefu.py)) que anula la sobrescritura de rutas fijas hacia `HddX` y desactiva `XMountUtilityDrive` (evitando escrituras en crudo sobre `\Device\Harddisk0\partition0` offset `0x800`), reempaquetando un `XEX2` con cadenas SHA-1 verificadas.
   También hace que XeFu reactive al arrancar la protección de páginas del hipervisor (syscall 0 de freeboot, op 3). Las imágenes de xeBuild la dejan apagada y eso hace crashear a XeFu en su primera instrucción en modo usuario. DashLaunch solo la reactiva para XEX lanzados desde `HddX` (`\Device\Harddisk0\SystemPartition\Compatibility`). Queda activa hasta reiniciar, así que reiniciá la consola si algún homebrew anda mal después de jugar.
3. Una interfaz gráfica bilingüe (**Español / English**) en CustomTkinter ([`gui/app.py`](gui/app.py)) con extractor **XDVDFS** nativo en Python (`.iso` / `.xiso`), soporte `.zip` / `.7z` y carpetas descomprimidas, detección de USB en Windows, verificación de `Configs\`, **indicador de compatibilidad ConsoleMods con recomendación automática de XeFu** (13 variantes soportadas) e inyección automática de Título y Title ID en `default.xex` para Aurora.

---

## ⚠️ Archivos no proporcionados por este repositorio (dónde colocarlos)

> **Aviso legal:** Este repositorio contiene **cero binarios de Microsoft** (`xefu*.xex`, `xefutitle*.xex`, archivos del dash original) y **cero archivos de juegos con copyright**. Cada usuario debe aportar su propio pack de retrocompatibilidad y su copia de Xbox original.

### 1. Pack de compatibilidad XeFu (aportado por el usuario)
Podés colocar el pack de cualquiera de estas dos formas:
- **Opción A (detección automática al abrir la app):** Copiá la carpeta `Compatibility` dentro de `Hacked_Xefu_Pack\Compatibility\` en la raíz de este proyecto:
  ```text
  XeFu-USB-Patcher/
  ├── assets/default.xex                (incluido)
  ├── gui/                              (incluido)
  ├── tools/                            (incluido)
  └── Hacked_Xefu_Pack/                 <-- AQUÍ va tu pack (ignorado por Git)
      └── Compatibility/
          ├── config_loader_xefu7.xex   (y xefu.xex..xefu7b.xex, xefu2019.xex, xefu2021a/b/c.xex)
          ├── xefutitle7.xex            (y xefutitle5/6/7b/2019/2021.xex)
          ├── Configs/                  (opcional: configs *.bin comunitarios para config_loader_xefu7)
          └── dash/                     (opcional: archivos del dash de Xbox original)
  ```
- **Opción B (cualquier ruta en tu PC):** Dejá tu carpeta `Compatibility\` o archivo `.zip` / `.7z` del pack en cualquier carpeta y seleccionalo desde la interfaz gráfica en la sección **2. Emulador XeFu y Pack de Compatibilidad** (se recuerda automáticamente en `settings.json`).

### 2. Juego de Xbox original (aportado por el usuario)
Tu juego puede estar en **cualquier carpeta de tu PC**. Seleccionalo en el paso 1 de la GUI en cualquiera de estos formatos aceptados:
- **Carpeta descomprimida** con `default.xbe` y los archivos del juego
- **Imagen `.iso` o `.xiso`** (soporta tanto **XISO** como **ISOs Redump / XGD1** completos en Python puro, sin usar `extract-xiso`)
- **Archivo `.zip` o `.7z`** (ya sea con los archivos sueltos o con un `.iso`/`.xiso` adentro)

---

## Inicio rápido (Windows)

1. Ejecutá **`setup.bat`** (doble clic).
   - Crea `.venv` e instala `customtkinter`, `pillow`, `cryptography` y `py7zr`.
   - Usa el lanzador clean-room incluido [`assets/default.xex`](assets/default.xex) (no hace falta WSL ni Xbox 360 SDK salvo que quieras recompilar `launcher/`).
2. Ejecutá **`start.bat`** (o **`iniciar.bat`**) para abrir la interfaz gráfica (podés alternar entre `EN` y `ES` arriba a la derecha).
3. En la interfaz:
   - Elegí tu **Juego de Xbox Original** (`.iso`, `.xiso`, `.zip`, `.7z` o carpeta): la app lee `default.xbe` automáticamente y muestra Título, Title ID, región y si existe un config en `Configs\`.
   - Verificá el **Pack XeFu** y elegí la **versión de XeFu** (`config_loader_xefu7.xex` recomendada).
   - Elegí una unidad **USB detectada** (o cualquier carpeta de salida) y presioná **Armar paquete para Xbox 360**.
4. Copiá la carpeta generada a `Usb0:\BC\<Nombre del Juego>\` en tu USB (si no elegiste directamente la unidad USB) y lanzá `default.xex` desde **Aurora**.

---

## Estructura generada para el USB

Cada juego queda totalmente autocontenido:

```text
Usb0:\BC\<Nombre del Juego>\
├── default.xex                  (con Título y Title ID del juego inyectados para Aurora)
├── xefu_usb.ini                 (xefu=, xefutitle=, xbe=, skip_logo=, region_flags=)
├── hddx\
│   └── Compatibility\
│       ├── config_loader_xefu7.xex   (parcheado para USB, SHA-1 verificado)
│       ├── xefutitle7.xex            (o xefutitle.xex para 2019/2021)
│       ├── Configs\
│       └── dash\
├── xbox1\
│   ├── TDATA\                   (partidas guardadas)
│   └── UDATA\
├── cache\
│   ├── Xbox0\
│   ├── Xbox1\
│   └── Xbox2\
└── game\
    ├── default.xbe
    └── <archivos extraídos del juego>
```

---

## Versiones de XeFu soportadas

| Binario XeFu | DLL compañera copiada como | Notas |
| --- | --- | --- |
| `config_loader_xefu7.xex` | `xefutitle7.xex` | **Recomendado.** Carga configs comunitarios `Configs\*.bin`. |
| `xefu7.xex` | `xefutitle7.xex` | XeFu 7 clásico de Xbox 360 (2007). |
| `xefu7b.xex` | `xefutitle7b.xex` | Variante 7b de 2007. |
| `xefu2019.xex` | `xefutitle.xex` | Build de Xbox One (2019), renombra `xefutitle2019.xex` automáticamente. |
| `xefu2021a.xex` / `b` / `c` | `xefutitle.xex` | Builds de Xbox One / Series 2021, renombra `xefutitle2021.xex` automáticamente. |
| `xefu6.xex` | `xefutitle6.xex` | Build de fines de 2006 para títulos antiguos que empeoraron en XeFu 7. |
| `xefu5.xex` | `xefutitle5.xex` | Build de mediados de 2006 junto con `xefutitle5.xex`. |
| `xefu.xex`, `xefu1_1.xex`, `xefu2.xex`, `xefu3.xex` | *(autocontenidos)* | Primeras versiones 2005–2006 (`xefutitle=none`). |

---

## Indicador de compatibilidad y asistente XeFu

- **Semáforo por colores** (**Soporte oficial**, **Jugable**, **In-Game**, **Solo menús**, **Injugable**, **Sin probar**) emparejado automáticamente por Title ID (vía MobCat), nombre en `default.xbe` o nombre de archivo contra la [Lista de compatibilidad de ConsoleMods](https://consolemods.org/wiki/Xbox_360:Original_Xbox_Games_Compatibility_List).
- **Autoselección de XeFu recomendado** entre las 13 variantes soportadas, junto con el botón **Ver más detalles** (matriz interactiva de los 13 XeFu, alternativas viables, `Known Issues`, `Tested By` y enlaces a [ConsoleMods: Lista](https://consolemods.org/wiki/Xbox_360:Original_Xbox_Games_Compatibility_List) y [Guía XeFu](https://consolemods.org/wiki/Xbox_360:Xenon_Fusion_Emulator)).
- **Explorador de lista de compatibilidad**: buscador y filtro de los ~1.021 títulos, selección manual de coincidencia, actualización desde el mirror abierto en GitHub e importación de `.html` guardado desde ConsoleMods.

---

## Uso por CLI y compilación desde fuente

### Empaquetador por línea de comandos
```bash
.venv\Scripts\python.exe tools\build_usb_package.py ^
  --xefu-dir Hacked_Xefu_Pack\Compatibility ^
  --launcher assets\default.xex ^
  --game "ruta\al\juego.iso" ^
  --xefu config_loader_xefu7.xex ^
  --create-subfolder ^
  --output "E:\BC"
```

### Recompilar `default.xex` (opcional, WSL + xsdk)
```bash
cmake -S launcher -B build/launcher -DCMAKE_TOOLCHAIN_FILE=/home/estan/Xbox-360-SDK/cmake/xsdk.cmake
cmake --build build/launcher
```
O ejecutá `setup.bat -RebuildLauncher` en una PC con WSL + `xsdk`.

## Licencia y créditos

- Licencia **MIT** — ver [`LICENSE`](LICENSE).
- Compilado con [xenosworks/xsdk](https://github.com/xenosworks/xsdk); los avisos legales requeridos por `assets/default.xex` se encuentran en [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).
