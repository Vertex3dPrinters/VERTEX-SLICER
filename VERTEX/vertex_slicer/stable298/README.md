# VERTEX SLICER 2.9.8.6 · Windows x64

Versión estable de VERTEX sobre PrusaSlicer `version_2.9.8` (`9d6d12461f0ac466fa3f923a266a6ba818ef464a`). Los perfiles para XL y L proceden del catálogo estable de VERTEX. No cambia la calibración de la impresora. La versión 3 sigue siendo un producto de prueba independiente.

## Compilación en el servidor de compilación

Las rutas de herramientas y de trabajo para Ninja y Visual Studio 2022 se definen en `comp298.py`. Se necesita Git en PATH. Desde el árbol del proyecto, preparar en D:/Servidor/Temp/VERTEX/n298 una copia limpia de la etiqueta en s, el ZIP oficial de Windows sin modificar y las carpetas nuevas d y b. El empaquetador verifica el commit y el SHA-256 del ZIP. Aplicar `brand_source.py` y `build_catalog.py` de la carpeta superior a s una vez. Si se usa la fuente ya adaptada del archivo de distribución, se pueden copiar sus archivos sobre la etiqueta correcta y omitir la adaptación.

Desde esta carpeta, con Python 3.13 y las herramientas del servidor, ejecutar en orden

1. `python reuse298.py` para reutilizar las bibliotecas OCCT y Z3 de la caché local verificada. Si no existe esa caché, quitar la opción PACKAGE_EXCLUDES de comp298.py para compilar ambas dependencias.
2. Ejecutar python comp298.py deps core, compilar el objetivo avrdude-slic3r en el mismo árbol Ninja y ejecutar python native_icons.py.
3. `python ../test_packaged_viewer.py ../../perfiles_prusaslicer/instalador/dist/viewer.zip`
4. `python package298.py launcher resources archive pack checksums`

Se reutilizan los paquetes de recursos de perfiles y del visor del directorio instalador/dist. El lanzador se compila con esos dos recursos y el instalador con Setup298.cs. No se debe reutilizar una carpeta de salida publicada.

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
un contenedor Ubuntu 24.04 x64 en el servidor. El primero usa el catálogo
y las fuentes de la distribución fijada. El segundo añade el visor y
comprueba las dependencias de los binarios al crear el .deb.

En macOS, usa la compilación nativa del árbol adaptado y un intérprete
Python 3 de la misma arquitectura que pueda funcionar dentro de la aplicación.
El script package_macos.sh incorpora ambos, crea el .app y verifica el .dmg.
Valida el arranque, el catálogo, la vista en vivo y la detección de USB
en un anfitrión macOS antes de publicar ese paquete.
