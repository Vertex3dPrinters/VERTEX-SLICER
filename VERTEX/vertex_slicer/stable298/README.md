# VERTEX SLICER 2.9.8.6 · Windows x64

Versión estable de VERTEX sobre PrusaSlicer `version_2.9.8` (`9d6d12461f0ac466fa3f923a266a6ba818ef464a`). Los perfiles para XL y L proceden del catálogo estable de VERTEX. No cambia la calibración de la impresora. La versión 3 sigue siendo un producto de prueba independiente.

## Compilación desde el repositorio

El código nativo se configura con el `CMakeLists.txt` de la raíz. Los perfiles
del laminador están en `resources/profiles` y el visor USB está en `VERTEX/visor3d`.

### Windows x64

Desde la raíz, ejecuta `python VERTEX/vertex_slicer/stable298/comp298.py deps core`
con Python 3.13 y Visual Studio 2022 Build Tools. El directorio predeterminado
de compilación es `build-windows`. Puedes fijar `VERTEX_SLICER_BUILD_ROOT` para
usar otro directorio y `VERTEX_SLICER_DEPS_PREFIX` para reutilizar un prefijo
verificado. Cuando uses un prefijo existente, ejecuta el paso `core`.

El paso `deps` compila las dependencias del checkout. En el árbol interno
histórico del servidor, `reuse298.py` sigue admitiendo la caché antigua de
OCCT y Z3.

Para empaquetar, coloca el ZIP oficial de PrusaSlicer 2.9.8 en el directorio
de compilación y compila el objetivo `avrdude-slic3r` del mismo árbol Ninja.
Desde esta carpeta ejecuta `python native_icons.py` y luego
`python package298.py launcher resources archive pack checksums`.

## Validación antes de instalar

Comprobar el SHA-256, ejecutar el instalador con `--self-test <directorio vacío>` y ejecutar `python validate298.py <directorio extraído>` en Windows x64. La validación no requiere USB. Incluye la migración aislada, el laminado del STL de muestra en ambos modelos y la revisión del G-code. El instalador interactivo permite elegir boquillas. El argumento `--install` instala las cuatro boquillas sin iniciar la aplicación. La instalación crea una carpeta nueva y actualiza los accesos directos. Conserva los archivos de usuario y la versión anterior.

El lanzador comprueba si el catálogo activo coincide con las huellas SHA-256 de Vertex.ini y Vertex.idx distribuidos con VERTEX 2.9.6.9 o las versiones anteriores de la serie 2.9.8. Si coinciden, respalda ambos y la configuración del usuario en vertex-xl/backups antes de actualizar el catálogo de sistema y conservar la selección de PLA o PETG con su nombre actual. La opción `VERTEX-SLICER.exe --refresh-catalog` ejecuta esa misma comprobación sin abrir el visor ni el puerto serie. La comprobación de codificación de los fuentes se ejecuta en Python en este servidor.

## Firmware por USB

Compilar también el objetivo avrdude-slic3r del mismo árbol nativo, con su configuración integrada. El paso launcher de package298.py lo incluye junto al visor. Ejecutar python -m unittest test_server test_firmware en visor3d con pyserial. La prueba simula el puerto y las dos operaciones de programación.

El visor comprueba las versiones estables de https://github.com/Vertex3dPrinters/VERTEX-XL-L-Firmware/releases al identificar la placa y cada cuatro horas. Las etiquetas futuras deben seguir vtxX.Y.Z-BUILD. Publicar un HEX de dos imágenes por modelo, por ejemplo VERTEX_XL_E3D_V6_3.14.1-8237_EN_ES_CS_PL.hex, con el SHA-256 de GitHub. Se admite también la versión histórica de la L con huella fijada. Los perfiles de inicio se actualizan por modelo al preparar la siguiente distribución del laminador.

El usuario debe confirmar placa, hotend, inactividad y alimentación. El actualizador solo escribe firmware de aplicación e idiomas. No modifica bootloader, identificador USB ni fusibles. Si la verificación falla, revisar la pantalla y el estado del puerto antes de reintentar. No se debe interrumpir una escritura. Si el visor anterior sigue abierto, reinicia únicamente su servicio cuando la impresora esté inactiva.


## Instalación en Windows

El instalador registra VERTEX SLICER por usuario en **Configuración → Aplicaciones
→ Aplicaciones instaladas**. El desinstalador elimina los archivos del programa
y sus accesos directos. Los perfiles y las calibraciones residen en los datos
de usuario. Cierra el laminador antes de desinstalarlo.

## Preparación de paquetes Linux y macOS

Ambos paquetes necesitan el ejecutable adaptado de PrusaSlicer y
avrdude-slic3r compilados a partir de las mismas fuentes. El visor se sirve
en loopback y conserva las comprobaciones del modelo y el estado de la
impresora. Se identifican puertos ttyACM y ttyUSB en Linux y dispositivos cu
en macOS.

Los scripts build_linux2986.sh y package_linux2986.sh están preparados para
un contenedor Ubuntu 24.04 x64 en el servidor. Desde la raíz del checkout, ejecuta
`bash VERTEX/vertex_slicer/stable298/build_linux2986.sh` dentro del entorno
de compilación Ubuntu. El script configura CMake desde la raíz, usa el
catálogo del checkout y genera el paquete en `/work`. Puedes fijar
`VERTEX_SLICER_BUILD_ROOT` y `VERTEX_SLICER_OUTPUT_DIR` para elegir las
carpetas de trabajo y salida.

En macOS, usa la compilación nativa del árbol adaptado y un intérprete
Python 3 de la misma arquitectura que pueda funcionar dentro de la aplicación.
El script package_macos.sh incorpora ambos, crea el .app y verifica el .dmg.
Valida el arranque, el catálogo, la vista en vivo y la detección de USB
en un anfitrión macOS antes de publicar ese paquete.
