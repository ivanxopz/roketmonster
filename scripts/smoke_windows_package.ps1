[CmdletBinding()]
param()

$ErrorActionPreference = "Stop"
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$executable = Join-Path $projectRoot "dist\ROKETMONSTER\ROKETMONSTER-0.3.2.exe"
$testData = Join-Path $projectRoot "tmp\package-smoke-data"

if (-not (Test-Path -LiteralPath $executable)) {
    throw "Primero ejecute scripts\build_windows.ps1."
}

$resolvedProject = [System.IO.Path]::GetFullPath($projectRoot)
$resolvedTestData = [System.IO.Path]::GetFullPath($testData)
if (-not $resolvedTestData.StartsWith($resolvedProject, [System.StringComparison]::OrdinalIgnoreCase)) {
    throw "La carpeta temporal está fuera del proyecto."
}
if (Test-Path -LiteralPath $resolvedTestData) {
    Remove-Item -LiteralPath $resolvedTestData -Recurse -Force
}
New-Item -ItemType Directory -Path $resolvedTestData | Out-Null

$previousDataDirectory = $env:ROKETMONSTER_DATA_DIR
try {
    $env:ROKETMONSTER_DATA_DIR = $resolvedTestData
    $process = Start-Process -FilePath $executable -ArgumentList "--smoke-test" -Wait -PassThru -WindowStyle Hidden
    $resultFile = Join-Path $resolvedTestData "smoke-result.json"
    $result = if (Test-Path -LiteralPath $resultFile) {
        Get-Content -LiteralPath $resultFile -Raw
    }
    else {
        "No se generó diagnóstico."
    }
    if ($process.ExitCode -ne 0) {
        throw "El ejecutable terminó con código $($process.ExitCode): $result"
    }
    $database = Join-Path $resolvedTestData "data\roketmonster.db"
    if (-not (Test-Path -LiteralPath $database)) {
        throw "El ejecutable no creó su base persistente."
    }
    Write-Output "Smoke test aprobado: $result"
}
finally {
    $env:ROKETMONSTER_DATA_DIR = $previousDataDirectory
}
