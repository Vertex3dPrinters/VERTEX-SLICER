param(
    [string]$UpstreamTag='version_2.9.8',
    [int]$Revision=1,
    [string]$WorkRoot=(Join-Path $env:LOCALAPPDATA 'VERTEXBuild'),
    [string]$CMake=''
)
$ErrorActionPreference='Stop'
$env:_CL_='/MP2'
if(Test-Path (Join-Path $WorkRoot 'atl/include/atlbase.h')) {
    $env:_CL_+=' /I"'+(Join-Path $WorkRoot 'atl/include')+'"'
    $env:_LINK_='/LIBPATH:"'+(Join-Path $WorkRoot 'atl/lib/x64')+'"'
}
$sdkRoot=Join-Path ${env:ProgramFiles(x86)} 'Windows Kits/10'
$sdk=Get-ChildItem (Join-Path $sdkRoot 'Include') -Directory | Where-Object {Test-Path (Join-Path $_.FullName 'winrt/windows.graphics.printing3d.h')} | Sort-Object {[version]$_.Name} -Descending | Select-Object -First 1
if(!$sdk){throw 'Falta Windows SDK con el servicio de reparación STL. No se desactiva esa herramienta.'}
$env:WindowsSdkDir=$sdkRoot
$env:WindowsSDKVersion=$sdk.Name
$psapi=Join-Path $sdkRoot ('Lib/'+$sdk.Name+'/um/x64/Psapi.Lib')
if(!(Test-Path $psapi)){throw 'Falta Psapi.Lib del Windows SDK x64.'}
if($UpstreamTag -notmatch '^version_\d+\.\d+\.\d+$' -or $Revision -lt 1){throw 'Solo versiones estables y revisiones positivas.'}
$workspace=Split-Path $PSScriptRoot
if(!$CMake){
    $CMake=Join-Path $workspace '.dependencies/cmake-3.22.5/bin/cmake.exe'
    if(!(Test-Path $CMake)){$CMake=(Get-Command cmake -ErrorAction Stop).Source}
}
New-Item -ItemType Directory -Force -Path $WorkRoot | Out-Null
$source=Join-Path $WorkRoot 'source';$deps=Join-Path $WorkRoot 'deps';$build=Join-Path $WorkRoot 'app'
if(!(Test-Path (Join-Path $source 'CMakeLists.txt'))){
    & git clone --depth 1 --branch $UpstreamTag https://github.com/prusa3d/PrusaSlicer.git $source
    if($LASTEXITCODE){throw 'No se pudo obtener PrusaSlicer.'}
}
$expected=(& git -C $source rev-parse ($UpstreamTag+'^{commit}')).Trim()
$actual=(& git -C $source rev-parse HEAD).Trim()
if($expected -ne $actual){throw 'El directorio contiene otra revisión. Usa otro WorkRoot; no se descartan cambios.'}
if(!(Test-Path (Join-Path $source 'VERTEX-BRANDING.json'))){
    & python (Join-Path $PSScriptRoot 'brand_source.py') $source
    if($LASTEXITCODE){throw 'La adaptación VERTEX necesita revisión frente a esta versión.'}
}
& python (Join-Path $PSScriptRoot 'build_catalog.py') $source
if($LASTEXITCODE){throw 'Catálogo de sistema VERTEX inválido.'}
& $CMake -S (Join-Path $source 'deps') -B $deps -G 'Visual Studio 17 2022' -A x64 -DDEP_DEBUG=OFF -DDEP_MAX_THREADS=2
if($LASTEXITCODE){throw 'No se pudieron configurar las dependencias.'}
& $CMake --build $deps --config Release --parallel 2
if($LASTEXITCODE){throw 'Falló la compilación de dependencias.'}
& $CMake -S $source -B $build -G 'Visual Studio 17 2022' -A x64 "-DCMAKE_PREFIX_PATH=$deps/destdir/usr/local" "-DPSAPI_LIB=$psapi" -DCMAKE_CONFIGURATION_TYPES=Release -DSLIC3R_STATIC=ON -DSLIC3R_BUILD_TESTS=OFF
if($LASTEXITCODE){throw 'No se pudo configurar VERTEX SLICER.'}
& $CMake --build $build --config Release --target PrusaSlicer_app_gui PrusaSlicer_app_console PrusaSlicer_app_gcodeviewer --parallel 2
if($LASTEXITCODE){throw 'Falló la compilación de VERTEX SLICER.'}
& (Join-Path $PSScriptRoot 'package.ps1') -Source $source -Build $build -UpstreamTag $UpstreamTag -Revision $Revision
