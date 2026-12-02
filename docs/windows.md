# Blob on Windows 11

## Run the Windows bundle

Download the Blob-Windows-x64 artifact from the Windows 11 companion workflow for the commit you want to run. Extract the downloaded artifact, then extract the Blob-Windows-x64.zip inside it completely. Open Run Blob.cmd inside Blob-Windows-x64.

The bundle includes Python, the backend, the animated character, and their native libraries. It runs as your Windows user account. Double-click Blob to open chat and close the character to end its session.

For AI replies, copy .env.example to .env in the extracted folder, set NEBIUS_API_KEY, restart Blob, then use /privacy explain and /privacy cloud on in chat. Local features start without a key. Hosted replies require provider access and internet connectivity. The first memory search downloads its local embedding model.

## Windows compatibility

| Environment | Execution |
| --- | --- |
| Windows 11 on Intel or AMD x64 | Bundled x64 runtime and character |
| Windows 11 on ARM64 | The same bundle through Windows x64 emulation |
| Graphics | SDL accelerated rendering with a software fallback |
| Paths | Spaces and non-ASCII account and folder names |
| Hardware | Core chat and animation use the CPU and ordinary desktop graphics |

Microsoft documents x64 emulation on Windows 11 ARM. The ARM CI job runs the actual x64 bundle on the Windows 11 ARM runner. [Microsoft documentation](https://learn.microsoft.com/en-us/windows/arm/apps-on-arm-x86-emulation)

The workflow builds on Windows Server 2022 and 2025 runners and runs rendering and console tests. The extracted bundle is checked under a different Unicode path with developer tools removed from PATH. Checks cover authenticated startup, privacy defaults, duplicate-session rejection, shutdown, and restart. CI results for a specific commit establish which checks passed.

Windows must allow ordinary desktop applications to run. Organization policies and individual hardware or driver configurations can affect execution. Compatibility with every Windows 11 device cannot be guaranteed from these tests.

## Local data and supported features

Settings, logs, reminders, documents, and memories default to %LOCALAPPDATA%\ProjectBlob. IPC credentials and privacy settings use a private subfolder protected by a Windows access list restricted to the owner, SYSTEM, and administrators. Existing explicit config.yaml and BLOB_* path overrides remain supported. BLOB_DATA_DIR selects another data directory.

Windows supports chat, local memory and reminders, attachments, character animation, and terminal chat launched by a double-click. Screen awareness and protected command skills report unavailable. Camera access defaults to off in the launcher. Robot hardware integration is a separate milestone.

Only one launcher can own a data directory. An authenticated existing backend is reused. On exit the launcher stops the backend it started.

## Build from source

Install Windows x64 Python 3.14, Git, CMake, and Visual Studio 2022 Build Tools with Desktop development with C++ and a Windows SDK. Use x64 Python on ARM systems through emulation. Create and bootstrap a vcpkg checkout, then run from the repository root in PowerShell.

    $env:VCPKG_ROOT = "C:\path\to\vcpkg"
    .\tools\setup_windows.ps1
    .\tools\start_windows.ps1

The manifest pins the native dependency baseline. Setup uses a release-only vcpkg triplet because it builds the Release companion. requirements/windows-py314.lock pins the core Python dependency versions. The source launcher accepts -PythonPath and -DataDirectory.

## Validate and package

    ctest --test-dir frontend_cpp/build-windows -C Release --output-on-failure
    .\.venv\Scripts\python -m pytest backend_python/tests/test_windows_core.py backend_python/tests/test_config.py
    .\.venv\Scripts\python tools/build_windows_bundle.py --native-dir frontend_cpp/build-windows/Release --licenses-dir frontend_cpp/build-windows/vcpkg_installed/x64-windows/share
    .\.venv\Scripts\python tools/validate_windows_bundle.py --bundle "C:\extracted\Blob-Windows-x64"

The builder verifies the embedded Python download against its pinned SHA-256 and includes dependency license notices. Local profiles, tokens, .env files, logs, and developer environments are excluded.

## Troubleshooting

If Blob is already running, use the existing character or close it before starting another session. Read backend.err.log in the data directory for startup failures. Missing native libraries usually indicate incomplete ZIP extraction. Extract the entire bundle into a fresh folder and retry. Preserve the data folder when replacing the bundle so your settings and memories remain available.
