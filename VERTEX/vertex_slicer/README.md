# VERTEX SLICER

Laminador de VERTEX 3D PRINTERS para Windows x64, basado en la versión estable
de PrusaSlicer. Incluye el motor nativo, su interfaz con acentos verdes, inicio
VERTEX, perfiles de sistema de las cuatro boquillas XL/L, camas SVG/STL y el visor en vivo.
No requiere una instalación aparte de PrusaSlicer, Docker ni máquina virtual.
El visor y sus recursos se incluyen en el instalador y arrancan automáticamente.
La dirección 127.0.0.1 es una comunicación interna del equipo: no requiere navegador
externo, Internet, RJ45 ni el servidor de desarrollo. La impresora se conecta por USB.
El empaquetado comprueba el visor extraído en una carpeta temporal y sin impresora.
El visor requiere Microsoft Edge WebView2 Runtime y .NET Framework 4.6.2+.

El catálogo incluye VERTEX XL (300×300×430 mm) y VERTEX L (300×300×230 mm).
El asistente ofrece únicamente VERTEX 3D y estos dos modelos. Los perfiles
incluidos son ajustes de sistema; las modificaciones se pueden guardar como
ajustes personales desde los controles nativos. Los recursos de L proceden de
Vertex3dPrinters/slic3r-profiles, commit 08d86230f25edef4287e7d4e60c517133cf4e0b1.

El instalador permite seleccionar 0.25, 0.4, 0.6 y 0.8 mm. Instala por usuario
en LocalAppData/Programs/VERTEX SLICER y crea accesos directos. Cada actualización
se instala en una carpeta nueva: conserva la anterior y los proyectos abiertos.
No elimina archivos ni perfiles. Por ahora las versiones anteriores ocupan
espacio hasta que se retiren manualmente con sus aplicaciones cerradas.

Los perfiles de VERTEX viven en AppData/Roaming/VERTEXSlicer. En el primer inicio
se importan materiales y sus catálogos locales de PrusaSlicer, sin copiar cuentas ni
credenciales y sin modificar su configuración. Los perfiles nuevos se respaldan
antes de migrarlos al catálogo de sistema. Las copias están en vertex-xl/backups.
Los materiales locales conservan sus notas e incluyen sus ajustes heredados.
Las actualizaciones están en Ayuda. «Visor en vivo» es una pestaña nativa situada
justo después de «Impresoras»; no hay una barra externa ni instalador de perfiles.
El arranque usa la imagen original de VERTEX SuperSlicer y los iconos conservan
los trazados vectoriales originales del triángulo de VERTEX.

## Actualizaciones

En **Visor en vivo → Buscar actualizaciones de firmware** se consulta la versión
por USB y se buscan versiones estables en GitHub. Solo se ofrecen imágenes
compatibles para placa Einsy y hotend E3D V6. La actualización requiere confirmar
el hardware y que la máquina está fría e inactiva. No interrumpas la alimentación
ni desconectes el cable durante la escritura. Se conservan el bootloader y el
identificador USB. Si al actualizar el laminador sigue abierto el visor anterior,
cierra el laminador y reinicia Windows con la impresora inactiva.

Para compilar la distribución estable de Windows, sigue las instrucciones de
stable298/README.md del archivo de fuentes.

La aplicación comprueba releases estables `vertex-slicer-X.Y.Z.R` del repositorio
[VERTEX-XL-L-Firmware](https://github.com/Vertex3dPrinters/VERTEX-XL-L-Firmware/releases). Solo acepta instaladores con nombre y SHA-256 verificados.
El usuario decide cuándo abrir el instalador, después de guardar sus proyectos.
No instala directamente PrusaSlicer original encima de VERTEX.

El workflow preparado comprueba nuevas versiones estables de PrusaSlicer,
aplica nuestra adaptación, compila y ejecuta las pruebas. Produce candidatos
como artefactos; no publica ni promueve automáticamente una versión sin validar.
Los cambios incompatibles del upstream detienen la compilación para revisarlos.
No incluye versiones alpha, beta ni RC en el canal estable.

## Compilación reproducible

Requisitos: Windows, Visual Studio Build Tools 2022 C++ con ATL, Windows SDK, Git,
CMake, Python 3, Node.js/npm y .NET Framework. Desde la carpeta del proyecto:

```powershell
./vertex_slicer/build.ps1 -UpstreamTag version_2.9.8 -Revision 1
```

`brand_source.py` adapta identidad, presentación y selección del catálogo. El motor de
laminado conserva el código del upstream fijado. El empaquetado verifica el ZIP
oficial por su SHA-256, incorpora nuestra DLL compilada y sus recursos, prueba
las cuatro boquillas con el motor incluido y prueba el instalador en una carpeta
temporal. Las fuentes correspondientes se empaquetan junto al candidato.

Los candidatos locales no están firmados digitalmente y aún no son una release
pública. Se requiere validación visual, prueba de SD y comprobación en Windows
limpio antes de su publicación como instalador oficial.
