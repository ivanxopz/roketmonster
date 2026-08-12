[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$python = Join-Path $projectRoot ".venv\Scripts\python.exe"
$spec = Join-Path $projectRoot "roketmonster.spec"
$distTarget = Join-Path $projectRoot "dist\ROKETMONSTER"
$executableName = "ROKETMONSTER-0.3.2.exe"
$archive = Join-Path $projectRoot "output\ROKETMONSTER-0.3.2-windows-x64.zip"

if (-not (Test-Path -LiteralPath $python)) {
    throw "No existe .venv. Cree el entorno e instale .[dev] antes de construir."
}

& $python -c "import PyInstaller" 2>$null
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller no está instalado. Ejecute: .venv\Scripts\pip install -e .[dev]"
}

Push-Location $projectRoot
try {
    & $python -m PyInstaller --noconfirm --clean $spec
    if ($LASTEXITCODE -ne 0) {
        throw "PyInstaller no pudo construir ROKETMONSTER."
    }
    if (-not (Test-Path -LiteralPath (Join-Path $distTarget $executableName))) {
        throw "La construcción no produjo $executableName."
    }
    New-Item -ItemType Directory -Force -Path (Split-Path $archive) | Out-Null
    Compress-Archive -Path (Join-Path $distTarget "*") -DestinationPath $archive -Force
    $hash = Get-FileHash -Algorithm SHA256 -LiteralPath $archive
    $hashLine = "$($hash.Hash) *$([System.IO.Path]::GetFileName($archive))"
    Set-Content -LiteralPath "$archive.sha256" -Value $hashLine -Encoding ascii
    Write-Output "Paquete creado: $archive"
    Write-Output "SHA-256: $($hash.Hash)"
}
finally {
    Pop-Location
}
