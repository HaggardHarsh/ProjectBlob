"""Build a relocatable Windows x64 bundle with its own Python runtime."""

import argparse
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile

PYTHON_VERSION = "3.14.10"
PYTHON_SHA256 = "90905e64a840557d8c1bc4f5b74db3d7ee85e3ffb217611cac1c7813acea4159"
ROOT = Path(__file__).resolve().parents[1]


def build(args):
    if sys.platform != "win32":
        raise SystemExit("Build the Windows bundle on Windows.")
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    cache = ROOT / ".runtime/windows/downloads"
    cache.mkdir(parents=True, exist_ok=True)
    archive = args.python_archive or cache / f"python-{PYTHON_VERSION}-embed-amd64.zip"
    if not archive.exists():
        urllib.request.urlretrieve(
            f"https://www.python.org/ftp/python/{PYTHON_VERSION}/{archive.name}", archive)
    if hashlib.sha256(archive.read_bytes()).hexdigest() != PYTHON_SHA256:
        raise SystemExit("The Python runtime checksum does not match the pinned release.")
    with tempfile.TemporaryDirectory(dir=output.parent, prefix="blob-build-") as temporary:
        stage = Path(temporary)
        bundle = stage / "Blob-Windows-x64"
        runtime = bundle / "runtime"
        runtime.mkdir(parents=True)
        with zipfile.ZipFile(archive) as package:
            package.extractall(runtime)
        (runtime / "python314._pth").write_text(
            "python314.zip\n.\nLib/site-packages\nimport site\n", encoding="utf-8")
        wheels = stage / "wheels"
        subprocess.run([sys.executable, "-m", "build", str(ROOT / "backend_python"),
                        "--wheel", "--outdir", str(wheels)], check=True)
        wheel = next(wheels.glob("blob_backend-*.whl"))
        wheelhouse = cache / "wheels"
        wheelhouse.mkdir(exist_ok=True)
        pip = [sys.executable, "-m", "pip", "--python", str(runtime / "python.exe")]
        constraints = str(ROOT / "requirements/windows-py314.lock")
        subprocess.run([*pip, "download", "--only-binary=:all:", "--dest", str(wheelhouse),
                        "--constraint", constraints, str(wheel)], check=True)
        subprocess.run([*pip, "install", "--no-index", "--find-links", str(wheelhouse),
                        "--no-compile", "--target", str(runtime / "Lib/site-packages"),
                        "--constraint", constraints, str(wheel)], check=True)
        app = bundle / "app"
        app.mkdir()
        shutil.copy2(args.native_dir / "blob_overlay.exe", app)
        libraries = list(args.native_dir.glob("*.dll"))
        if not libraries:
            raise SystemExit("No app-local DLLs found. Build with vcpkg's app-local deployment enabled.")
        for library in libraries:
            shutil.copy2(library, app)
        for name in ("msvcp140.dll", "vcruntime140.dll", "vcruntime140_1.dll"):
            if not (app / name).is_file():
                raise SystemExit(f"The app-local Microsoft runtime is missing {name}. Rebuild the native app.")
        # Native Python wheels also need the C++ runtime next to python.exe.
        for library in app.glob("*.dll"):
            if library.name.lower().startswith(("msvcp", "vcruntime", "concrt", "vcomp")):
                if not (runtime / library.name).exists():
                    shutil.copy2(library, runtime)
        shutil.copy2(ROOT / "LICENSE", bundle)
        shutil.copy2(ROOT / "docs/windows.md", bundle / "README.md")
        licenses = bundle / "licenses/native"
        for notice in args.licenses_dir.rglob("*"):
            if notice.is_file() and (notice.name.lower().startswith(("copyright", "license", "copying")) or "licenses" in notice.relative_to(args.licenses_dir).parts):
                destination = licenses / notice.relative_to(args.licenses_dir)
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(notice, destination)
        if not licenses.exists():
            raise SystemExit("Native dependency license notices were not found.")
        (bundle / "Run Blob.cmd").write_text(
            '@echo off\nsetlocal\ncd /d "%~dp0"\n'
            '"%~dp0runtime\\python.exe" -m blob.windows --overlay "%~dp0app\\blob_overlay.exe"\n'
            'if errorlevel 1 pause\n', encoding="utf-8")
        (bundle / ".env.example").write_text("NEBIUS_API_KEY=\n", encoding="utf-8")
        with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as package:
            for item in sorted(bundle.rglob("*")):
                if item.is_file():
                    package.write(item, item.relative_to(stage))
    print(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native-dir", type=Path, required=True)
    parser.add_argument("--licenses-dir", type=Path, required=True)
    parser.add_argument("--python-archive", type=Path)
    parser.add_argument("--output", type=Path, default=ROOT / ".runtime/windows/Blob-Windows-x64.zip")
    build(parser.parse_args())


if __name__ == "__main__":
    main()
