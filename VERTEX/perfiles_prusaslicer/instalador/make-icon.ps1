$ErrorActionPreference="Stop"
$reference=Join-Path (Split-Path (Split-Path $PSScriptRoot)) "vertex_slicer/reference/vertex.ico"
Copy-Item -LiteralPath $reference -Destination (Join-Path $PSScriptRoot "vertex.ico") -Force
