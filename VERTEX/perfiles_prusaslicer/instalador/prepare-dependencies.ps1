$ErrorActionPreference='Stop'
$folder=Join-Path $PSScriptRoot 'dependencies'
New-Item -ItemType Directory -Force -Path $folder|Out-Null
if(!(Test-Path (Join-Path $folder 'python/python.exe'))) {
    Invoke-WebRequest 'https://www.python.org/ftp/python/3.13.11/python-3.13.11-embed-amd64.zip' -OutFile (Join-Path $folder 'python.zip')
    Expand-Archive -LiteralPath (Join-Path $folder 'python.zip') -DestinationPath (Join-Path $folder 'python') -Force
}
if(!(Test-Path (Join-Path $folder 'pyserial/serial/__init__.py'))) {
    $metadata=Invoke-RestMethod 'https://pypi.org/pypi/pyserial/3.5/json'
    $wheel=@($metadata.urls|Where-Object {$_.filename -eq 'pyserial-3.5-py2.py3-none-any.whl'})[0]
    $zip=Join-Path $folder 'pyserial.zip'
    Invoke-WebRequest $wheel.url -OutFile $zip
    if((Get-FileHash $zip -Algorithm SHA256).Hash.ToLowerInvariant() -ne $wheel.digests.sha256){throw 'Hash de pyserial incorrecto'}
    Expand-Archive -LiteralPath $zip -DestinationPath (Join-Path $folder 'pyserial') -Force
}
