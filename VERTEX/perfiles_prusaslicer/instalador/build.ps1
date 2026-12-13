param([string]$ExecutableName='VERTEX-XL.exe')
$ErrorActionPreference = 'Stop'
$sourceDir = $PSScriptRoot
$profilesDir = Join-Path (Split-Path $sourceDir) 'nuevos_rapidos'
$releaseDir = Join-Path $sourceDir 'dist'
New-Item -ItemType Directory -Force -Path $releaseDir | Out-Null
Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem
& (Join-Path $sourceDir 'prepare-dependencies.ps1')
& (Join-Path $sourceDir 'make-icon.ps1')
& (Join-Path $sourceDir 'pack-viewer.ps1')
& python (Join-Path (Split-Path (Split-Path $sourceDir)) 'vertex_slicer/test_packaged_viewer.py') (Join-Path $releaseDir 'viewer.zip')
if($LASTEXITCODE){throw 'El visor incluido no funciona de forma autónoma.'}
$payloadPath = Join-Path $releaseDir 'profiles.zip'
$payloadStream = [System.IO.File]::Open($payloadPath, [System.IO.FileMode]::Create)
$archive = New-Object System.IO.Compression.ZipArchive($payloadStream, [System.IO.Compression.ZipArchiveMode]::Create)
try {
    foreach ($diameter in @('0.25','0.4','0.6','0.8')) {
        $name = "VERTEX_XL_${diameter}mm.ini"
        [System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile($archive, (Join-Path $profilesDir $name), $name) | Out-Null
    }
    foreach ($asset in @('vertex_xl.svg','vertex_xl_bed.stl')) {
        [System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile($archive, (Join-Path $profilesDir "assets/$asset"), "assets/$asset") | Out-Null
    }
} finally { $archive.Dispose(); $payloadStream.Dispose() }
$compiler = Join-Path $env:WINDIR 'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
$executable = Join-Path $releaseDir $ExecutableName
$logo = Join-Path $sourceDir 'vertex-logo.png'
$icon = Join-Path $sourceDir 'vertex.ico'
$viewer=Join-Path $releaseDir 'viewer.zip'
& $compiler /nologo /target:winexe /platform:x64 /optimize+ "/out:$executable" "/win32icon:$icon" /reference:System.Windows.Forms.dll /reference:System.Drawing.dll /reference:System.Core.dll /reference:System.Web.Extensions.dll /reference:System.IO.Compression.dll /reference:System.IO.Compression.FileSystem.dll "/resource:$payloadPath,profiles.zip" "/resource:$viewer,viewer.zip" "/resource:$logo,vertex-logo.png" "/resource:$icon,vertex.ico" (Join-Path $sourceDir 'Installer.cs') (Join-Path $sourceDir 'DesktopViewer.cs') (Join-Path $sourceDir 'Launcher.cs') (Join-Path $sourceDir 'VertexDistribution.cs')
if ($LASTEXITCODE -ne 0) { throw 'No se pudo compilar el instalador' }
$testPath = Join-Path $env:TEMP ('vertex-installer-test-' + [Guid]::NewGuid().ToString('N'))
$testRun = Start-Process -FilePath $executable -ArgumentList @('--self-test', ('"'+$testPath+'"')) -WindowStyle Hidden -Wait -PassThru
if ($testRun.ExitCode -ne 0) { throw "Falló la validación: $testPath-FAIL.txt" }
Copy-Item -LiteralPath (Join-Path $testPath 'PASS.txt') -Destination (Join-Path $releaseDir 'validacion.txt')
Copy-Item -LiteralPath (Join-Path $sourceDir 'LEEME.txt') -Destination $releaseDir
Copy-Item -LiteralPath (Join-Path (Split-Path (Split-Path $sourceDir)) 'LICENSE') -Destination $releaseDir
Get-FileHash -LiteralPath $executable -Algorithm SHA256 | ForEach-Object { "$($_.Hash)  $ExecutableName" } | Set-Content -LiteralPath (Join-Path $releaseDir 'SHA256.txt')
Write-Output "Compilado y comprobado: $executable"
Write-Output "Prueba aislada: $testPath"
