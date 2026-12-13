# VERTEX SLICER

[Español](#español) · [English](#english)

## Español

VERTEX SLICER es un laminador para las impresoras **VERTEX L** y **VERTEX XL**, basado en PrusaSlicer 2.9.8. Incluye perfiles de impresión y filamento para boquillas de 0,25, 0,4, 0,6 y 0,8 mm, así como un visor 3D integrado. Puedes laminar y abrir el visor con la impresora desconectada.

### Instalación

[Descargar la última versión estable](https://github.com/Vertex3dPrinters/VERTEX-SLICER/releases/latest)

- **Windows x64** · instalador `.exe`
- **Ubuntu 24.04 x64** · paquete `.deb`
- **macOS con Apple Silicon** · imagen `.dmg` con firma ad hoc, sin notarización de Apple

La publicación incluye el código fuente y un archivo SHA-256 para verificar las descargas.

### Funciones principales

- Laminado y previsualización de trayectorias de impresión.
- Perfiles de VERTEX por impresora, boquilla y material.
- Visor 3D de la impresora y actualizaciones de firmware por USB.

### Código fuente y firmware

El [código del laminador](src/), los [recursos](resources/) y las [dependencias](deps/) están en la raíz y se compilan desde [CMakeLists.txt](CMakeLists.txt). Se conservan los [créditos de PrusaSlicer](README-PrusaSlicer.md). Las [herramientas de empaquetado](VERTEX/vertex_slicer/stable298/) y el [código del visor](VERTEX/visor3d/) están en `VERTEX/`. Consulta las [instrucciones de compilación](VERTEX/vertex_slicer/stable298/README.md) y la [guía de macOS](VERTEX/vertex_slicer/stable298/MACOS.md).

Las actualizaciones por USB se consultan desde **Buscar actualizaciones de firmware**. Los archivos para la impresora se publican en las [versiones de firmware de VERTEX](https://github.com/Vertex3dPrinters/VERTEX-XL-L-Firmware/releases).

### Informar de un problema

Abre una incidencia en [GitHub Issues](https://github.com/Vertex3dPrinters/VERTEX-SLICER/issues) e indica la versión del laminador y tu sistema operativo. Si el problema afecta a la impresión, incluye también el modelo de impresora y los perfiles que utilizaste.

## English

VERTEX SLICER is a slicer for **VERTEX L** and **VERTEX XL** printers, based on PrusaSlicer 2.9.8. It includes print and filament profiles for 0.25, 0.4, 0.6, and 0.8 mm nozzles, plus a built-in 3D viewer. You can slice models and open the viewer with the printer disconnected.

### Installation

[Download the latest stable version](https://github.com/Vertex3dPrinters/VERTEX-SLICER/releases/latest)

- **Windows x64** · `.exe` installer
- **Ubuntu 24.04 x64** · `.deb` package
- **macOS on Apple Silicon** · ad-hoc-signed `.dmg` without Apple notarization

The release includes the source code and a SHA-256 file for verifying downloads.

### Main features

- Slicing and print toolpath preview.
- VERTEX profiles by printer, nozzle and material.
- Live 3D printer viewer and USB firmware updates.

### Source code and firmware

The [slicer source](src/), [resources](resources/) and [dependencies](deps/) are at the repository root and build from [CMakeLists.txt](CMakeLists.txt). The [PrusaSlicer credits](README-PrusaSlicer.md) are preserved. The [packaging tools](VERTEX/vertex_slicer/stable298/) and [viewer source](VERTEX/visor3d/) are under `VERTEX/`. See the [build instructions](VERTEX/vertex_slicer/stable298/README.md) and the [macOS build guide](VERTEX/vertex_slicer/stable298/MACOS.md).

Choose **Check for firmware updates** to check for USB updates. Printer firmware files are available in the [VERTEX firmware releases](https://github.com/Vertex3dPrinters/VERTEX-XL-L-Firmware/releases).

### Reporting a problem

Open a [GitHub issue](https://github.com/Vertex3dPrinters/VERTEX-SLICER/issues) with your slicer version and operating system. For print-related problems, include your printer model and the profiles you used.

[Licencia / License · GNU AGPL v3](LICENSE)
