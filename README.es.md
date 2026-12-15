# XeFu-USB-Patcher

*Language / Idioma: [English (README.md)](README.md) | **Español***

**XeFu-USB-Patcher** prepara juegos de **Xbox original** para jugarlos en una **Xbox 360 con RGH o JTAG directamente desde USB, sin disco duro interno** ni partición `HddX`. Es ideal para una Xbox 360 E o un modelo de 4 GB.

Elegís el juego en una ventana, tocás un botón y te queda una carpeta lista para copiar al USB y abrir desde Aurora.

![Ventana principal de XeFu-USB-Patcher](docs/images/gui-es.png)

---

## Qué necesitás

**En la consola**
- Xbox 360 con **RGH o JTAG** y un lanzador como **Aurora**.
- Un pendrive o disco USB que la consola pueda leer (por ejemplo, en FAT32).

**En la PC**
- Windows 10 u 11.
- [Python 3.10 o superior](https://www.python.org/downloads/). Al instalarlo, marcá **"Add python.exe to PATH"**.
- Conexión a internet la primera vez, para instalar los componentes.

**Archivos que tenés que conseguir vos**
- Un **pack de compatibilidad XeFu** (carpeta `Compatibility`).
- Tu copia del **juego de Xbox original**.

> **Aviso legal:** este repositorio no incluye binarios de Microsoft (`xefu*.xex`, `xefutitle*.xex`, archivos del dash original) ni juegos. Cada usuario aporta los suyos.

---

## Instalación y primer uso

### 1. Descargá este repositorio

Necesitás **el repositorio completo** en tu PC. Bajar solo `default.xex` o algún archivo suelto no alcanza.

**Opción A: descargar el ZIP (lo más fácil)**
1. Descargá [XeFu-USB-Patcher en ZIP](https://github.com/oktanon/XeFu-USB-Patcher/archive/refs/heads/main.zip), o tocá el botón verde **Code → Download ZIP** en la [página del repositorio](https://github.com/oktanon/XeFu-USB-Patcher).
2. **Extraé el ZIP completo** en una carpeta, por ejemplo `C:\XeFu-USB-Patcher`. No ejecutes nada desde adentro del ZIP.

**Opción B: clonarlo con [Git](https://git-scm.com/downloads)**
```bash
git clone https://github.com/oktanon/XeFu-USB-Patcher.git
```

### 2. Instalá los componentes

Abrí la carpeta y hacé doble clic en **`setup.bat`**. Hace falta una sola vez: crea un entorno propio en `.venv` e instala ahí `customtkinter`, `pillow`, `cryptography` y `py7zr`.

### 3. Agregá tu pack de XeFu

Copiá la carpeta `Compatibility` de tu pack adentro de `Hacked_Xefu_Pack` (creá esa carpeta si no existe). La aplicación la detecta sola:

```text
XeFu-USB-Patcher/
├── setup.bat
├── start.bat
└── Hacked_Xefu_Pack/                 <-- creala vos
    └── Compatibility/
        ├── config_loader_xefu7.xex   (y los demás xefu*.xex)
        ├── xefutitle7.xex            (y los demás xefutitle*.xex)
        ├── Configs/                  (opcional: configs *.bin de la comunidad)
        └── dash/                     (opcional: archivos del dash de Xbox original)
```

También podés dejar el pack en cualquier otro lugar, como carpeta, `.zip` o `.7z`, y elegirlo desde la aplicación.

### 4. Armá el paquete

1. Hacé doble clic en **`start.bat`** (o `iniciar.bat`).
2. **Juego:** elegí tu juego. Puede ser:
   - una carpeta descomprimida con `default.xbe`;
   - una imagen `.iso` o `.xiso` (XISO o Redump);
   - un `.zip` o `.7z`, con los archivos del juego o con una `.iso`/`.xiso` adentro. Los `.7z` con contraseña o con compresión BCJ2 hay que descomprimirlos a mano.
3. **XeFu:** dejá el que recomienda la aplicación para ese juego.
4. **Salida:** elegí tu USB, o cualquier carpeta de la PC.
5. Tocá **Armar paquete para Xbox 360**.

### 5. Jugá

1. Si armaste el paquete en la PC, copiá la carpeta **completa** del juego al USB, por ejemplo a `Usb0:\BC\<Nombre del Juego>\`.
2. Conectá el USB a la consola y abrí el `default.xex` de esa carpeta desde **Aurora**.

---

## Versión web (beta, sin instalar nada)

También hay una versión que funciona entera en el navegador: **<https://oktanon.github.io/XeFu-USB-Patcher/>**.

- Elegí tu carpeta `Compatibility` y tu juego (`.iso`/`.xiso` o carpeta descomprimida). No hace falta extraer la ISO antes: Windows y 7-Zip solo ven la partición de video de las ISO Redump, pero la página lee la partición del juego.
- Elegí qué generar: el paquete completo, el paquete sin el juego o **solo los archivos del juego extraídos de la ISO**.
- Elegí dónde: directo **en una carpeta** (tu pendrive o cualquier carpeta de la PC, solo Chrome/Edge) o **en un `.zip`** que después descomprimís en el USB. El `.zip` funciona en todos los navegadores, incluido Firefox, y se escribe a medida que se genera, así que ni un juego de 8 GB tiene que entrar en memoria.
- No se sube nada. Tus archivos de XeFu y tu juego se procesan en tu propia PC; la página solo descarga su motor de Python ([Pyodide](https://pyodide.org)) la primera vez.
- Igual que la app de escritorio, busca el juego en la lista de compatibilidad de ConsoleMods y elige sola la versión de XeFu recomendada.
- La beta todavía no lee juegos en `.zip`/`.7z`. Para eso usá la app de escritorio.

Para probarla en tu PC: `python tools/build_web.py --serve` y abrí <http://127.0.0.1:8000>.

## Juegos probados en consola

Probados desde USB en una Xbox 360 E con RGH:

| Juego | XeFu | Resultado |
| --- | --- | --- |
| The Simpsons: Hit & Run | `config_loader_xefu7.xex` | Se juega y guarda partida |
| Crash Tag Team Racing | `config_loader_xefu7.xex` | Arranca y guarda partida |
| Half-Life 2 | `xefu5.xex` | Arranca y guarda partida |
| Sonic Riders | `config_loader_xefu7.xex` | Arranca y guarda partida |

Son pruebas cortas: ninguno se jugó completo. Los demás XeFu pasan las pruebas automáticas en la PC, pero todavía no se probaron en consola.

---

## Partidas guardadas

Las partidas quedan en el USB, dentro de la carpeta de cada juego, en **`xbox1\`**. Algunos juegos las guardan en `xbox1\UDATA\` y otros en `xbox1\TDATA\`, así que tratá siempre la carpeta `xbox1` como una unidad.

- **Para respaldarlas:** copiá la carpeta `xbox1` completa a tu PC.
- **Para restaurarlas:** copiala de vuelta en la carpeta del mismo juego.
- **Si volvés a armar el paquete:** hacelo sobre la misma carpeta y las partidas se conservan. Si en cambio borrás la carpeta vieja del USB, respaldá `xbox1` antes.

---

## Cómo actualizar

1. Bajá la versión nueva:
   - **Con ZIP:** descargalo de nuevo y extraelo encima de tu carpeta, reemplazando los archivos. Tu pack y tu configuración no vienen en el ZIP, así que se conservan.
   - **Con Git:** ejecutá `git pull` en la carpeta.
2. Ejecutá **`setup.bat`** otra vez, por si hay componentes nuevos.
3. **Volvé a armar los juegos que ya tenías en el USB** si querés que reciban los arreglos. Cada paquete conserva el XeFu parcheado y el lanzador con los que se creó. Antes leé [Partidas guardadas](#partidas-guardadas).

---

## Problemas frecuentes

**No aparece el logo de Xbox al arrancar.**
Fijate que `xefu_usb.ini` diga `show_logo=1` y que exista `hddx\Compatibility\xbox_logo.xex`. Ese archivo se crea al armar el paquete a partir del `xbox.xex` de tu pack. Si el pack no lo trae, el juego arranca sin logo.

**El juego no arranca con el logo activado.**
Poné `show_logo=0` en `xefu_usb.ini` para abrir XeFu directamente.

**Aparece un mensaje de que se cerró la sesión del perfil.**
Podés ignorarlo: el perfil sigue iniciado. Para ocultarlo, volvé a armar el paquete con la última versión y dejá `hide_signout=1` en `xefu_usb.ini`.

### Opciones de `xefu_usb.ini`

Está al lado de `default.xex`. Podés editarlo con el Bloc de notas sin volver a armar el paquete:

| Opción | Valor | Efecto |
| --- | --- | --- |
| `show_logo` | `1` / `0` | Muestra o saltea el logo de la Xbox original |
| `hide_signout` | `1` / `0` | Oculta o permite el mensaje de cierre de sesión |

Los valores iniciales se eligen en **Opciones avanzadas** al armar el paquete.

### Cómo reportar un fallo

Antes de reportar, volvé a armar el paquete con la última versión y probá con otro XeFu de la lista. La compatibilidad cambia mucho según el juego.

Si sigue fallando, abrí un [issue en GitHub](https://github.com/oktanon/XeFu-USB-Patcher/issues) con estos datos:
- Nombre y región del juego, y su **Title ID** (lo muestra la aplicación).
- **XeFu** que usaste, y si probaste otros.
- Modelo de consola, y si es RGH o JTAG.
- Qué se ve en pantalla y en qué momento falla. Una foto ayuda mucho.
- Los archivos **`default.log`** y **`xefu_usb.ini`** de la carpeta del juego en el USB.

No subas archivos del juego ni de XeFu.

---

# Información técnica

## Cómo funciona

1. Un lanzador clean-room para Xbox 360 (`assets/default.xex`, compilado desde [`launcher/main.c`](launcher/main.c) con **xsdk** bajo licencia MIT) que redirige `\??\X:`, `\??\Y:` y `\??\cache:` hacia tu carpeta USB y arranca XeFu mediante `XamLoaderLaunchTitleEx`.
2. Un parcheador PowerPC dinámico ([`tools/patch_xefu.py`](tools/patch_xefu.py)) que anula la sobrescritura de rutas fijas hacia `HddX` y desactiva `XMountUtilityDrive` (evitando escrituras en crudo sobre `\Device\Harddisk0\partition0` offset `0x800`), reempaquetando un `XEX2` con cadenas SHA-1 verificadas.
   También hace que XeFu reactive al arrancar la protección de páginas del hipervisor (syscall 0 de freeboot, op 3). Las imágenes de xeBuild la dejan apagada y eso hace crashear a XeFu en su primera instrucción en modo usuario. DashLaunch solo la reactiva para XEX lanzados desde `HddX` (`\Device\Harddisk0\SystemPartition\Compatibility`). Queda activa hasta reiniciar, así que reiniciá la consola si algún homebrew anda mal después de jugar.
   Además anula el cierre y reinicio de sesión del perfil (`XamUserLogon`) cuando `hide_signout=1`, y parchea `xbox.xex` para que muestre el logo y abra el XeFu elegido desde el USB (`show_logo=1`).
3. Una interfaz gráfica bilingüe (**Español / English**) en CustomTkinter ([`gui/app.py`](gui/app.py)) con extractor **XDVDFS** nativo en Python (`.iso` / `.xiso`), soporte `.zip` / `.7z` y carpetas descomprimidas, detección de USB en Windows, verificación de `Configs\`, **indicador de compatibilidad ConsoleMods con recomendación automática de XeFu** (13 variantes soportadas) e inyección automática de Título y Title ID en `default.xex` para Aurora.

## Estructura generada para el USB

Cada juego queda totalmente autocontenido:

```text
Usb0:\BC\<Nombre del Juego>\
├── default.xex                  (con Título y Title ID del juego inyectados para Aurora)
├── xefu_usb.ini                 (xefu=, xefutitle=, xbe=, show_logo=, hide_signout=, region_flags=)
├── hddx\
│   └── Compatibility\
│       ├── config_loader_xefu7.xex   (parcheado para USB, SHA-1 verificado)
│       ├── xefutitle7.xex            (o xefutitle.xex para 2019/2021)
│       ├── xbox_logo.xex             (xbox.xex parcheado: muestra el logo y abre XeFu)
│       ├── Configs\
│       └── dash\
├── xbox1\                       (partidas guardadas)
│   ├── TDATA\
│   └── UDATA\
├── cache\
│   ├── Xbox0\
│   ├── Xbox1\
│   └── Xbox2\
└── game\
    ├── default.xbe
    └── <archivos extraídos del juego>
```

## Versiones de XeFu soportadas

| Binario XeFu | DLL compañera copiada como | Notas |
| --- | --- | --- |
| `config_loader_xefu7.xex` | `xefutitle7.xex` | Opción general. Carga configs comunitarios `Configs\*.bin`. |
| `xefu7.xex` | `xefutitle7.xex` | XeFu 7 clásico de Xbox 360 (2007). |
| `xefu7b.xex` | `xefutitle7b.xex` | Variante 7b de 2007. |
| `xefu2019.xex` | `xefutitle.xex` | Build de Xbox One (2019), renombra `xefutitle2019.xex` automáticamente. |
| `xefu2021a.xex` / `b` / `c` | `xefutitle.xex` | Builds de Xbox One / Series 2021, renombra `xefutitle2021.xex` automáticamente. |
| `xefu6.xex` | `xefutitle6.xex` | Build de fines de 2006 para títulos antiguos que empeoraron en XeFu 7. |
| `xefu5.xex` | `xefutitle5.xex` | Build de mediados de 2006 junto con `xefutitle5.xex`. |
| `xefu.xex`, `xefu1_1.xex`, `xefu2.xex`, `xefu3.xex` | *(autocontenidos)* | Primeras versiones 2005–2006 (`xefutitle=none`). |

## Indicador de compatibilidad y asistente XeFu

- **Semáforo por colores** (**Soporte oficial**, **Jugable**, **In-Game**, **Solo menús**, **Injugable**, **Sin probar**) emparejado automáticamente por Title ID (vía MobCat), nombre en `default.xbe` o nombre de archivo contra la [Lista de compatibilidad de ConsoleMods](https://consolemods.org/wiki/Xbox_360:Original_Xbox_Games_Compatibility_List).
- **Autoselección de XeFu recomendado** entre las 13 variantes soportadas, junto con el botón **Ver más detalles** (matriz interactiva de los 13 XeFu, alternativas viables, `Known Issues`, `Tested By` y enlaces a [ConsoleMods: Lista](https://consolemods.org/wiki/Xbox_360:Original_Xbox_Games_Compatibility_List) y [Guía XeFu](https://consolemods.org/wiki/Xbox_360:Xenon_Fusion_Emulator)).
- **Explorador de lista de compatibilidad**: buscador y filtro de los ~1.021 títulos, selección manual de coincidencia, actualización desde el mirror abierto en GitHub e importación de `.html` guardado desde ConsoleMods.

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
cmake -S launcher -B build/launcher -DCMAKE_TOOLCHAIN_FILE=$HOME/Xbox-360-SDK/cmake/xsdk.cmake
cmake --build build/launcher
```
O ejecutá `setup.bat -RebuildLauncher` en una PC con WSL + `xsdk`.

### Diagnóstico en la consola
- `default.xex` escribe un registro de arranque en `default.log`, al lado suyo en el USB (enlaces simbólicos, `LaunchData` y archivos faltantes). Las líneas `mkdir ... failed: 0xC0000035` solo indican que la carpeta ya existía.
- Activar **Log por red** en **Opciones avanzadas** crea `net_log.txt` (`<IP_PC> <PUERTO>`) junto a `default.xex`, para ver el registro en tiempo real con `tools/net_log.py` de `xsdk`.

## Estructura del proyecto

- [`gui/app.py`](gui/app.py), [`gui/compat_dialogs.py`](gui/compat_dialogs.py) y [`gui/i18n.py`](gui/i18n.py): interfaz gráfica bilingüe
- [`launcher/main.c`](launcher/main.c) y [`launcher/CMakeLists.txt`](launcher/CMakeLists.txt): lanzador nativo con `xsdk`
- [`tools/xex_lib.py`](tools/xex_lib.py): lectura, reempaquetado y verificación SHA-1 de XEX2, y metadatos para Aurora
- [`tools/patch_xefu.py`](tools/patch_xefu.py): parcheador PowerPC para los 13 XeFu
- [`tools/compat_db.py`](tools/compat_db.py): base de compatibilidad y recomendación de XeFu
- [`tools/game_loader.py`](tools/game_loader.py): lectura de XBE, extracción de `.iso`/`.xiso`/`.zip`/`.7z` y detección de USB
- [`tools/build_usb_package.py`](tools/build_usb_package.py): armado del paquete para USB
- [`tools/test_patcher.py`](tools/test_patcher.py): pruebas automáticas
- [`docs/xefu7_analysis.md`](docs/xefu7_analysis.md): notas de ingeniería inversa

## Licencia y créditos

- Licencia **MIT** — ver [`LICENSE`](LICENSE).
- Compilado con [xenosworks/xsdk](https://github.com/xenosworks/xsdk); los avisos legales requeridos por `assets/default.xex` se encuentran en [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).
