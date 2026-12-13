$ErrorActionPreference='Stop'
$workspace=Split-Path (Split-Path $PSScriptRoot)
$viewer=Join-Path $workspace 'visor3d'
$dependencies=Join-Path $PSScriptRoot 'dependencies'
$python=Join-Path $dependencies 'python'
Copy-Item -LiteralPath (Join-Path $dependencies 'pyserial/serial') -Destination $python -Recurse -Force
# Isolated embeddable Python needs its sibling application explicitly on sys.path.
Set-Content -LiteralPath (Join-Path $python 'python313._pth') -Encoding ascii -Value @('python313.zip','.','../visor3d')
$stream=[System.IO.File]::Open((Join-Path $PSScriptRoot 'dist/viewer.zip'),[System.IO.FileMode]::Create)
$zip=New-Object System.IO.Compression.ZipArchive($stream,[System.IO.Compression.ZipArchiveMode]::Create)
try {
    [System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile($zip,(Join-Path $PSScriptRoot 'viewer-service.py'),'viewer-service.py')|Out-Null
    foreach($file in Get-ChildItem $python -File -Recurse | Where-Object {$_.FullName -notmatch '__pycache__'}) {
        $name='python/'+$file.FullName.Substring($python.Length+1).Replace('\','/')
        [System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile($zip,$file.FullName,$name)|Out-Null
    }
    foreach($name in @('server.py','firmware_update.py','firmware.js','slicer.py','extrusion.py','index.html','app.js','lcd.js','filament.js','bed_surface.js','mechanisms.js','style.css','slicer.html','MK404-COPYING')) {
        [System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile($zip,(Join-Path $viewer $name),"visor3d/$name")|Out-Null
    }
    foreach($name in @('model.json','model.bin','alignment.json','collision-check.json','vertex-xl-logo.png','vertex-xl-sheet.svg','vertex-l-logo.svg','vertex-l-sheet.svg','vertex-l-wordmark.svg','extruder-motor-front.png','lcd-font.json','lcd-font-NOTICE.txt','MK404-LICENSE.txt','MK4-knob-GPL-2.0.txt','MK4-knob-NOTICE.txt')) {
        [System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile($zip,(Join-Path $viewer "assets/$name"),"visor3d/assets/$name")|Out-Null
    }
    $three=Join-Path $viewer 'node_modules/three'
    if(!(Test-Path (Join-Path $three 'build/three.module.js'))) {
        $candidates=@(Get-ChildItem (Join-Path $viewer 'node_modules/.pnpm') -Directory -Filter 'three@*' | ForEach-Object {Join-Path $_.FullName 'node_modules/three'} | Where-Object {Test-Path (Join-Path $_ 'build/three.module.js')})
        if($candidates.Count -ne 1){throw 'No se encuentra una única dependencia Three.js válida.'}
        $three=$candidates[0]
    }
    foreach($name in @('build','examples/jsm')) {
        foreach($file in Get-ChildItem (Join-Path $three $name) -File -Recurse) {
            $relative=$file.FullName.Substring($three.Length+1).Replace('\','/')
            [System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile($zip,$file.FullName,"visor3d/node_modules/three/$relative")|Out-Null
        }
    }
    [System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile($zip,(Join-Path $three 'LICENSE'),'visor3d/node_modules/three/LICENSE')|Out-Null
    foreach($license in Get-ChildItem (Join-Path $dependencies 'pyserial') -Filter '*LICENSE*' -File -Recurse) {
        [System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile($zip,$license.FullName,('pyserial-'+$license.Name))|Out-Null
    }
}finally{$zip.Dispose();$stream.Dispose()}
