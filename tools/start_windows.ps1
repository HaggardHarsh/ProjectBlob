param([string]$PythonPath = "", [string]$DataDirectory = "")
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
Set-Location -LiteralPath $root
$python = if ($PythonPath) { $PythonPath } else { Join-Path $root ".venv/Scripts/python.exe" }
$overlay = Join-Path $root "frontend_cpp/build-windows/Release/blob_overlay.exe"
if (-not (Test-Path -LiteralPath $python) -or -not (Test-Path -LiteralPath $overlay)) {
    throw "Run tools/setup_windows.ps1 first, or download and extract the Windows bundle."
}
$arguments = @("-m", "blob.windows", "--overlay", $overlay)
if ($DataDirectory) { $arguments += @("--data-dir", $DataDirectory) }
& $python @arguments
exit $LASTEXITCODE
