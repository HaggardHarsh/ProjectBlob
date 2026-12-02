"""Run the Windows companion and own its backend for this desktop session."""

import argparse
import msvcrt
import os
from pathlib import Path
import subprocess
import sys
import time

from blob.config import BlobConfig, user_data_path
from blob.desktop import windows_ready


def run(overlay, data_directory=None, *, timeout=90):
    if data_directory:
        os.environ["BLOB_DATA_DIR"] = str(Path(data_directory).expanduser().resolve())
    config = BlobConfig.load()
    state = Path(user_data_path("")).resolve()
    state.mkdir(parents=True, exist_ok=True)
    overlay = Path(overlay).resolve()
    if not overlay.is_file():
        raise RuntimeError("Blob's character is missing. Extract the entire Windows bundle or run setup_windows.ps1.")
    os.environ["BLOB_CHAT_PYTHON"] = sys.executable
    os.environ.setdefault("BLOB_CAMERA_ENABLED", "false")
    os.environ.setdefault("PYTHONUTF8", "1")
    backend = None
    with (state / "session.lock").open("a+b") as lock:
        if os.fstat(lock.fileno()).st_size == 0:
            lock.write(b"0")
            lock.flush()
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            raise RuntimeError("Blob is already running. Close its current character window first.") from exc
        try:
            with (state / "backend.out.log").open("a", encoding="utf-8") as output, (state / "backend.err.log").open("a", encoding="utf-8") as error:
                if not windows_ready():
                    if not config.nebius_api_key:
                        print("Starting local features. Add NEBIUS_API_KEY to .env and restart Blob for AI replies.", flush=True)
                    backend = subprocess.Popen([sys.executable, "-m", "blob.main", "--daemon"],
                        stdin=subprocess.DEVNULL, stdout=output, stderr=error,
                        creationflags=subprocess.CREATE_NO_WINDOW)
                    deadline = time.monotonic() + timeout
                    while not windows_ready():
                        if backend.poll() is not None:
                            raise RuntimeError(f"Blob's backend stopped. See {state / 'backend.err.log'}")
                        if time.monotonic() >= deadline:
                            raise RuntimeError(f"Blob's backend did not become ready. See {state / 'backend.err.log'}")
                        time.sleep(.25)
                return subprocess.call([str(overlay), "--settings", str(state / "frontend.conf")])
        finally:
            if backend is not None and backend.poll() is None:
                backend.terminate()
                backend.wait(timeout=15)
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--overlay", type=Path, required=True)
    parser.add_argument("--data-dir", type=Path)
    args = parser.parse_args()
    try:
        return run(args.overlay, args.data_dir)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        print(f"Blob: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
