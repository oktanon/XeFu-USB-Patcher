# Análisis de Ingeniería Inversa: `xbox.xex`, `xefu7.xex` y `config_loader_xefu7.xex` (Etapas 2 y 3)

Este documento registra los resultados verificados mediante descompresión LZX y desensamblado PowerPC sobre los binarios de `Hacked_Xefu_Pack/Compatibility/`.

## 1. Metadatos XEX2 y Privilegios

Todos los binarios analizados están sin cifrar (`Encryption = None`) y comprimidos con MS-LZX (`Compression = Normal`, ventana `0x8000` / 32 KiB):

| Archivo | Base | ImageSize | Páginas (64 KiB) | EntryPoint | SystemFlags | TitleID |
| --- | --- | --- | --- | --- | --- | --- |
| `xbox.xex` (`xboxc.exe`) | `0x82000000` | `0x090000` | 9 | `0x820246d8` | `0x00000010` | `0xFFFE07D2` |
| `xefu7.xex` (`xefu7c.exe`) | `0x82000000` | `0x600000` | 96 | `0x820c3da0` | `0x00000830` | `0xFFFE07D2` |
| `config_loader_xefu7.xex` | `0x82000000` | `0x600000` | 96 | `0x820c3da0` | `0x00000830` | `0xFFFE07D2` |
| `xefutitle7.xex` (`xefutitle7c.dll`) | `0x98000000` | `0x007000` | 4 | — (DLL) | — | `0x00000000` |

* `SystemFlags = 0x00000830` corresponde a `RestrictHUDFeatures (0x10) | HandleGamepadDisconnect (0x20) | InsecureUtilityDrive (0x800)`.
* `regions = 0xFFFFFFFF`, `media_flags = 0xFFFFFFFF`.
* `xefu7.xex` y `config_loader_xefu7.xex` difieren únicamente en `303` bytes (el hook de carga de configuraciones externas desde `x:\Configs\%08X.bin` y `x:\Configs\%08X_%016llX.bin` en `0x82037494..0x82037597` y `0x820be170`). Todas las direcciones de arranque, symlinks, LaunchData y caché son idénticas en ambos.

## 2. Secciones PE de `xefu7.xex`

| Sección | VA | Tamaño virtual | Flags |
| --- | --- | --- | --- |
| `.rdata` | `0x82000400` | `0x01d2fc` | `0x40000040` |
| `.pdata` | `0x8201d800` | `0x004c08` | `0x40000040` |
| `.text` | `0x82030000` | `0x121f5c` | `0x60000020` |
| `.data` | `0x82160000` | `0x467bd0` | `0xc0000040` |
| `.XBMOVIE` | `0x825c7c00` | `0x00000c` | `0xc0000040` |
| `.idata` | `0x825d0000` | `0x0003fa` | `0xc0000040` |
| `.XBLD` | `0x825e0000` | `0x000090` | `0x42000040` |
| `.reloc` | `0x825e0200` | `0x00f01c` | `0x42000040` |

Importa 47 símbolos de `xam.xex`, 166 de `xboxkrnl.exe` y 2 de `xefutitle7.xex` (`ord 1` en `0x820be170` y `ord 2` en `0x820be180`).

## 3. Cómo recibe el juego XeFu (Protocolo `xbox.xex` → `xefu7.xex`)

En `xbox.xex` (`0x82021538..0x8202156c`):
1. Prepara un buffer `launch_data` de `1020` (`0x3FC`) bytes inicializado a cero:
   * `+0x00` (`uint32_t` BE): `1` (indicador de arranque con datos válidos).
   * `+0x08` (`uint32_t` BE): estado de Xbox Live, no del logo: `0` (XeFu intenta iniciar sesión en Live), `1` (ya conectado) o `2` (sin Live). Comprobado en `xefu7.xex` en `0x82038444`.
   * `+0x0C` (`uint32_t` BE): `0` (flags extra de región/configuración pasados a `xefutitle7!ord1` en `0x820be144`).
   * `+0x1FC` (offset `508`, máximo `512` bytes ASCII terminado en `\0`): ruta completa de dispositivo kernel al `.xbe` (ej. `\Device\Mass0\BC\Simpsons Hit and Run\game\default.xbe`).
2. Llama a `XamLoaderSetLaunchData(launch_data, 1020)`.
3. Llama a `XamLoaderLaunchTitleEx` (`xam.xex` ordinal `0x1A5`) con:
   * `szLaunchPath`: `"X:\\xefu7.xex"` (o `"X:\\config_loader_xefu7.xex"`).
   * `szMountPath`: ruta de dispositivo de la carpeta del juego (`<base_dir>\game`). El loader del kernel monta automáticamente `\??\d:` (y `\??\game:`) apuntando a `szMountPath` y resuelve la DLL estática `xefutitle7.xex` desde `X:\`.
   * `szCommandLine`: `NULL` (`0`).
   * `dwFlags`: `0`.

En `xefu7.xex` (`0x82107b20..0x82107bfc` y `0x820be318`):
* Lee `LaunchData` en `0x825c2f30` y guarda `&LaunchData[0x1FC]` en `g_XbePath` (`0x825c332c`).
* Si el bit 3 (`0x8`) de `xefutitle7.flags` está activo (`0x82107b84`), enlaza `\??\d:` al directorio padre de `g_XbePath` mediante `ObCreateSymbolicLink` (`0x82107bf4`, sin borrar antes un `\??\d:` existente). Como `XamLoaderLaunchTitleEx` ya monta `\??\d:` hacia `szMountPath`, este paso solo es un respaldo.
* En `0x820be318` extrae el nombre base tras el último `\` de `g_XbePath` (por ejemplo `\default.xbe`) y lo abre sobre `d:`.

## 4. Todos los accesos a `Harddisk0` / `HddX` / `partition0` y tabla virtual

### Tabla de particiones virtuales de Xbox 1 (`0x82000940`, 6 entradas)
* `X:\config.bin` (`0x820008b0`)
* `Y:\Xbox1\` (`0x820008a0`) — partidas guardadas (`TDATA`, `UDATA`)
* `X:\Dash\` (`0x82000890`)
* `cache:\Xbox0\` (`0x8200087c`)
* `cache:\Xbox1\` (`0x82000868`)
* `cache:\Xbox2\` (`0x82000854`)

### Puntos exactos en el código de `xefu7.xex` y `config_loader_xefu7.xex`
1. **`0x82107ae8`** (`0x48049e55`): `bl ObCreateSymbolicLink` — enlaza `\??\X:` → `\Device\Harddisk0\SystemPartition\Compatibility` (valor de retorno ignorado).
2. **`0x82107b14`** (`0x48049e29`): `bl ObCreateSymbolicLink` — enlaza `\??\Y:` → `\Device\Harddisk0\Partition1\Compatibility` (valor de retorno ignorado).
3. **`0x820c2870`** (`XMountUtilityDrive`, llamada única en `0x82107c14` con retorno ignorado): es la **única** rutina que abre `\Device\Harddisk0\partition0` (offset `0x800`, 1024 bytes de lectura / 644 bytes de escritura con hash SHA-1 `ka.bin`/cabecera), monta `\Device\Harddisk0\Cache%u` y llama al formateador `Partition1`/`WindowsPartition` (`0x820c4730`/`0x820c4630`). Su único efecto necesario en tiempo de ejecución es que `\??\cache:` apunte a un directorio escribible.

## 5. Respuestas a las 3 incógnitas del plan original

1. **¿Accede XeFu al disco interno en crudo para algo más que la caché?**
   No. La única referencia ejecutable a `\Device\Harddisk0\partition0` (`0x8200aa50`) y a `Cache%u` / `Partition1` / `WindowsPartition` vive dentro de `XMountUtilityDrive` (`0x820c2870`), que además se invoca una sola vez en `0x82107c14`.
2. **¿Hace el sistema alguna comprobación de partición fuera del `.xex` antes de arrancar XeFu?**
   No para un XEX lanzado por título/USB: los flags de seguridad son `regions=0xFFFFFFFF`, `media_flags=0xFFFFFFFF` y `SystemFlags=0x00000830` (sin bit de partición reservada).
3. **¿Necesita XeFu privilegios especiales que solo tiene el dashboard?**
   No. `xbox.xex` es un título normal (`mod_flags=1`, `TitleId=0xFFFE07D2`) y lanza `xefu7.xex` con `XamLoaderLaunchTitleEx` (`0x1A5`). Un lanzador propio hecho con `xsdk` corre en el mismo contexto de título.

## 6. Tabla de parches binarios verificada

Las siguientes 4 palabras Big-Endian de 32 bits son idénticas en `xefu7.xex` y `config_loader_xefu7.xex`:

| VA | Original | Parche | Instrucción | Propósito |
| --- | --- | --- | --- | --- |
| `0x82107ae8` | `0x48049e55` | `0x60000000` | `nop` | Evita sobrescribir `\??\X:` con `SystemPartition\Compatibility` |
| `0x82107b14` | `0x48049e29` | `0x60000000` | `nop` | Evita sobrescribir `\??\Y:` con `Partition1\Compatibility` |
| `0x820c2870` | `0x7d8802a6` | `0x38600000` | `li r3, 0` | Stub de `XMountUtilityDrive` (anula caché en crudo en `0x800` y `Cache%u`) |
| `0x820c2874` | `0x48002985` | `0x4e800020` | `blr` | Retorno inmediato de `XMountUtilityDrive` con `0` |

Parche opcional (`--force-mount-d`, desactivado por defecto):
* `0x82107b8c`: `0x419a006c` → `0x60000000` (`nop`) para forzar el enlace `\??\d:` incluso si `xefutitle7` no activa el bit `0x8`.

## 7. Logo de arranque y mensaje de cierre de sesión

* **Logo:** es el recurso PNG `splash` (640×480) de `xbox.xex`. Ese programa lo dibuja, conserva el cuadro en pantalla (`0x820328f0`) y lanza XeFu. `patch_boot_logo` omite los enlaces al disco interno, la consulta de título, Xbox Live y los diálogos, y lanza la ruta que el lanzador deja en `LaunchData+0x18`.
* **Cierre de sesión:** en `0x820385d8` XeFu guarda los XUID, llama a `XamUserLogon` (`xam 0x20B`) con XUID en cero y flags `0x33` (cierra la sesión) y otra vez con los XUID guardados y flags `0x31` (la reabre). El parche desvía ambas llamadas a una compuerta que no hace nada si `LaunchData+0x10` es distinto de cero. El patrón es el mismo en los 13 builds.
