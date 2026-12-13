param([Parameter(Mandatory)][string]$Source,[Parameter(Mandatory)][string]$Build,[string]$UpstreamTag='version_2.9.8',[int]$Revision=1)
$ErrorActionPreference='Stop'
& python (Join-Path $PSScriptRoot 'build_catalog.py') $Source
if($LASTEXITCODE){throw 'Catálogo de sistema VERTEX inválido.'}
$workspace=Split-Path $PSScriptRoot
if(!(Test-Path (Join-Path $workspace 'visor3d/node_modules/three/package.json'))) {
    & npm install --prefix (Join-Path $workspace 'visor3d') --ignore-scripts --no-audit --no-fund --package-lock=false
    if($LASTEXITCODE){throw 'No se pudo preparar Three.js para el visor.'}
}
$upstream=$UpstreamTag.Substring(8);$version="$upstream.$Revision"
$output=Join-Path $PSScriptRoot 'dist';New-Item -ItemType Directory -Force -Path $output | Out-Null
$stage=Join-Path $output "VERTEX-SLICER-$version"
if(Test-Path $stage){throw 'La distribución ya existe. Usa otra revisión; no se sobrescribe.'}
New-Item -ItemType Directory -Path $stage | Out-Null
$release=Invoke-RestMethod "https://api.github.com/repos/prusa3d/PrusaSlicer/releases/tags/$UpstreamTag"
$asset=@($release.assets | Where-Object {$_.name -eq "PrusaSlicer-$upstream.zip"})
if($asset.Count -ne 1 -or $asset[0].digest -notmatch '^sha256:[a-f0-9]{64}$'){throw 'No hay un paquete Windows verificable. Revisar el empaquetado oficial.'}
$archive=Join-Path $workspace ".dependencies/prusa-web-runtime/PrusaSlicer-$upstream.zip"
New-Item -ItemType Directory -Force -Path (Split-Path $archive) | Out-Null
if(!(Test-Path $archive)){Invoke-WebRequest $asset[0].browser_download_url -OutFile $archive}
if('sha256:'+(Get-FileHash $archive -Algorithm SHA256).Hash.ToLowerInvariant() -ne $asset[0].digest){throw 'Hash oficial incorrecto.'}
$expanded=Join-Path $stage 'official';Expand-Archive -LiteralPath $archive -DestinationPath $expanded
$native=@(Get-ChildItem $expanded -Filter 'prusa-slicer.exe' -File -Recurse)
if($native.Count -ne 1){throw 'Estructura oficial Windows desconocida.'}
$runtime=Join-Path $stage 'PrusaSlicer';Move-Item -LiteralPath $native[0].Directory.FullName -Destination $runtime
# Keep the official dependencies, replace the executable/DLL and resources from our reviewed build.
foreach($name in @('PrusaSlicer.dll','prusa-slicer.exe','prusa-slicer-console.exe','prusa-gcodeviewer.exe')) {
    $binary=Join-Path $Build "src/Release/$name"
    if(!(Test-Path $binary)){throw "Falta el binario compilado: $binary"}
    Copy-Item -LiteralPath $binary -Destination $runtime
}
Copy-Item -LiteralPath (Join-Path $Source 'resources') -Destination $runtime -Recurse -Force
& (Join-Path $workspace 'perfiles_prusaslicer/instalador/build.ps1') -ExecutableName 'VERTEX-SLICER.exe'
if($LASTEXITCODE){throw 'No se pudo construir la aplicación.'}
Copy-Item -LiteralPath (Join-Path $workspace 'perfiles_prusaslicer/instalador/dist/VERTEX-SLICER.exe') -Destination $stage
$commit=(& git -C $Source rev-parse HEAD).Trim()
@{version=$version;upstream=$upstream;upstream_commit=$commit;official_archive_sha256=$asset[0].digest;brand='VERTEX SLICER';update_channel='stable'} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $stage 'distribution.json') -Encoding utf8
Copy-Item -LiteralPath (Join-Path $Source 'LICENSE') -Destination (Join-Path $stage 'AGPL-3.0.txt')
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'NOTICE.txt') -Destination $stage
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'README.md') -Destination $stage
& python (Join-Path $PSScriptRoot 'validate_package.py') $stage
if($LASTEXITCODE){throw 'El candidato no supera las pruebas de laminado.'}
$sourceZip=Join-Path $output "VERTEX-SLICER-Source-$version.zip"
& python (Join-Path $PSScriptRoot 'source_archive.py') $Source $PSScriptRoot $sourceZip
if($LASTEXITCODE){throw 'No se pudieron empaquetar las fuentes correspondientes.'}
$payload=Join-Path $output "distribution-$version.zip"
Add-Type -AssemblyName System.IO.Compression.FileSystem
[IO.Compression.ZipFile]::CreateFromDirectory($stage,$payload)
$compiler=Join-Path $env:WINDIR 'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
$setup=Join-Path $output "VERTEX-SLICER-Setup-$version.exe"
$installer=Join-Path $workspace 'perfiles_prusaslicer/instalador'
& $compiler /nologo /target:winexe /platform:x64 /optimize+ "/out:$setup" "/win32icon:$installer/vertex.ico" /reference:System.Windows.Forms.dll /reference:System.Drawing.dll /reference:System.Core.dll /reference:System.IO.Compression.dll /reference:System.IO.Compression.FileSystem.dll "/resource:$payload,distribution.zip" "/resource:$installer/vertex.ico,vertex.ico" "/resource:$installer/vertex-logo.png,vertex-logo.png" (Join-Path $PSScriptRoot 'Setup.cs')
if($LASTEXITCODE){throw 'No se pudo compilar el instalador.'}
$test=Join-Path $env:TEMP ('vertex-distribution-test-'+[Guid]::NewGuid().ToString('N'))
$check=Start-Process -FilePath $setup -ArgumentList @('--self-test',('"'+$test+'"')) -WindowStyle Hidden -Wait -PassThru
if($check.ExitCode){throw "El instalador no supera sus pruebas: $test-FAIL.txt"}
Get-FileHash -LiteralPath $setup,$sourceZip -Algorithm SHA256 | ForEach-Object {"$($_.Hash.ToLowerInvariant())  $([IO.Path]::GetFileName($_.Path))"} | Set-Content -LiteralPath (Join-Path $output "SHA256-$version.txt")
Write-Output "Candidato comprobado: $setup. No se ha publicado ninguna release."
