param([string]$VcpkgRoot = $env:VCPKG_ROOT, [string]$Python = "python")
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
Set-Location -LiteralPath $root
if (-not $VcpkgRoot) { throw "Set VCPKG_ROOT to a bootstrapped vcpkg checkout. See docs/windows.md." }
$toolchain = Join-Path $VcpkgRoot "scripts/buildsystems/vcpkg.cmake"
if (-not (Test-Path -LiteralPath $toolchain)) { throw "The vcpkg toolchain was not found at $toolchain" }
function Invoke-Checked {
    param([string]$Program, [string[]]$Arguments)
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Program failed with exit code $LASTEXITCODE. Review the output above." }
}
Invoke-Checked $Python @("-c", "import sys,sysconfig; assert sys.version_info[:2] == (3,14) and sysconfig.get_platform() == 'win-amd64', 'Use Windows x64 Python 3.14, including on ARM through x64 emulation.'")
New-Item -ItemType Directory -Force ".runtime/windows/temp", ".runtime/windows/pip-cache" | Out-Null
$env:TEMP = Join-Path $root ".runtime/windows/temp"
$env:TMP = $env:TEMP
$env:PIP_CACHE_DIR = Join-Path $root ".runtime/windows/pip-cache"
Invoke-Checked $Python @("-m", "venv", ".venv")
$pythonExe = Join-Path $root ".venv/Scripts/python.exe"
Invoke-Checked $pythonExe @("-m", "pip", "install", "--upgrade", "pip")
Invoke-Checked $pythonExe @("-m", "pip", "install", "-c", "requirements/windows-py314.lock", "-e", "backend_python[dev]")
if (-not $env:VCPKG_MAX_CONCURRENCY) { $env:VCPKG_MAX_CONCURRENCY = "2" }
Invoke-Checked cmake @("-S", "frontend_cpp", "-B", "frontend_cpp/build-windows", "-A", "x64", "-DCMAKE_TOOLCHAIN_FILE=$toolchain", "-DVCPKG_TARGET_TRIPLET=x64-windows", "-DVCPKG_OVERLAY_TRIPLETS=$root/frontend_cpp/triplets")
Invoke-Checked cmake @("--build", "frontend_cpp/build-windows", "--config", "Release", "--parallel", "2")
Write-Host "Setup complete. Open Run Blob.cmd or run tools/start_windows.ps1."
