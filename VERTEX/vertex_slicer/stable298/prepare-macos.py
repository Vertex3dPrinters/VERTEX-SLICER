"""Prepare the pinned PrusaSlicer source archive for a native macOS build."""
import os
from pathlib import Path

root = Path(os.environ.get('VERTEX_SLICER_SOURCE', Path(__file__).resolve().parents[3]))
deps = root / 'deps'
if not (deps / 'CMakeLists.txt').is_file():
    raise FileNotFoundError(f'Native dependency recipes not found in {deps}')
for patch in deps.rglob('*.patch'):
    contents = patch.read_bytes()
    if b'\r\n' in contents:
        patch.write_bytes(contents.replace(b'\r\n', b'\n'))

boost = deps / '+Boost'
recipe = boost / 'Boost.cmake'
contents = recipe.read_text(encoding='utf-8')
separator = '    LIST_SEPARATOR |'
patch_command = '    PATCH_COMMAND "${CMAKE_COMMAND}" -P "${CMAKE_CURRENT_LIST_DIR}/fix-locale-source-group.cmake"'
if contents.count(separator) != 1:
    raise ValueError(f'Unexpected CMake recipe in {recipe}')
if patch_command not in contents:
    recipe.write_text(contents.replace(separator, f'{patch_command}\n{separator}'), encoding='utf-8')
(boost / 'fix-locale-source-group.cmake').write_text('''# Boost 1.83 includes locale.hpp alongside the locale subdirectory.
set(file "libs/locale/CMakeLists.txt")
file(READ "${file}" contents)
set(original [=[/include/boost/locale" PREFIX "headers"]=])
set(corrected [=[/include/boost" PREFIX "headers"]=])
string(REPLACE "${original}" "${corrected}" patched "${contents}")
if(patched STREQUAL contents)
    message(FATAL_ERROR "Could not match the Boost.Locale source_group")
endif()
file(WRITE "${file}" "${patched}")
''', encoding='utf-8')

for library, upstream in {
    'GMP': 'https://gmplib.org/download/gmp/gmp-6.2.1.tar.bz2',
    'MPFR': 'https://www.mpfr.org/mpfr-4.2.1/mpfr-4.2.1.tar.bz2',
}.items():
    url = f'https://ftp.gnu.org/gnu/{library.lower()}/{upstream.rsplit("/", 1)[1]}'
    recipe = deps / f'+{library}/{library}.cmake'
    contents = recipe.read_text(encoding='utf-8')
    if contents.count(upstream) != 1 and url not in contents:
        raise ValueError(f'Unexpected download URL in {recipe}')
    contents = contents.replace(upstream, url)
    contents = contents.replace('BUILD_COMMAND     make -j\n', 'BUILD_COMMAND     make "-j${DEP_MAX_THREADS}"\n')
    recipe.write_text(contents, encoding='utf-8')
