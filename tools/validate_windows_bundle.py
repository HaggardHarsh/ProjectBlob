"""Check an extracted Windows bundle without developer tools or a provider key."""

import argparse
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time


def verify(bundle):
    for directory in (bundle / "app", bundle / "runtime"):
        for name in ("msvcp140.dll", "vcruntime140.dll", "vcruntime140_1.dll"):
            assert (directory / name).is_file(), f"Missing app-local runtime: {directory / name}"
    import grpc
    import psutil
    from blob.config import BlobConfig, default_resource
    from blob.ipc.auth import ipc_token
    from blob.ipc import blob_service_pb2 as pb, blob_service_pb2_grpc as rpc

    assert Path(default_resource("blob_personality.yaml")).is_file()
    with tempfile.TemporaryDirectory(prefix="blob-verify-") as temporary:
        state = Path(temporary) / "Données 本地"
        with socket.socket() as port:
            port.bind(("127.0.0.1", 0))
            address = f"127.0.0.1:{port.getsockname()[1]}"
        environment = {key: value for key, value in os.environ.items()
                       if not key.startswith(("BLOB_", "NEBIUS_", "OPENAI_"))}
        environment.update(BLOB_DATA_DIR=str(state), BLOB_IPC_ADDRESS=address,
                           SDL_VIDEODRIVER="dummy", BLOB_CAMERA_ENABLED="false",
                           ANONYMIZED_TELEMETRY="False", PYTHONUTF8="1",
                           PATH=str(Path(os.environ["SystemRoot"]) / "System32"))
        command = [str(bundle / "runtime/python.exe"), "-m", "blob.windows",
                   "--overlay", str(bundle / "app/blob_overlay.exe")]
        log = Path(temporary) / "launcher.log"
        for attempt in range(2):
            with log.open("w", encoding="utf-8") as output:
                launcher = subprocess.Popen(command, cwd=bundle, env=environment,
                                            stdout=output, stderr=output)
                try:
                    token_path = state / "private/ipc.token"
                    deadline = time.monotonic() + 90
                    with grpc.insecure_channel(address) as channel:
                        stub = rpc.BlobServiceStub(channel)
                        while True:
                            if launcher.poll() is not None:
                                raise RuntimeError(log.read_text(encoding="utf-8"))
                            try:
                                token = ipc_token(token_path)
                                metadata = (("x-blob-token", token),)
                                stub.GetBlobState(pb.Empty(), metadata=metadata, timeout=1)
                                break
                            except (ValueError, OSError, grpc.RpcError):
                                if time.monotonic() > deadline:
                                    raise RuntimeError("Bundle backend startup timed out.")
                                time.sleep(.25)
                        with_error = False
                        try:
                            stub.GetBlobState(pb.Empty(), timeout=3)
                        except grpc.RpcError as exc:
                            with_error = exc.code() == grpc.StatusCode.UNAUTHENTICATED
                        assert with_error, "The backend accepted an unauthenticated request."
                        privacy = stub.SendUserMessage(pb.UserMessage(text="/privacy status"),
                                                       metadata=metadata, timeout=5)
                        assert not json.loads(privacy.text)["cloud_enabled"]
                    duplicate = subprocess.run(command, cwd=bundle, env=environment,
                                               capture_output=True, timeout=15)
                    assert duplicate.returncode != 0, "A second desktop session started."
                    children = psutil.Process(launcher.pid).children(recursive=True)
                    backend = next(p for p in children if p.name().lower() == "python.exe")
                    overlays = [p for p in children if p.name().lower() == "blob_overlay.exe"]
                    assert len(overlays) == 1, "The native character did not start."
                    overlays[0].terminate()
                    launcher.wait(timeout=20)
                    assert not backend.is_running(), "The launcher left its backend running."
                finally:
                    if launcher.poll() is None:
                        for child in psutil.Process(launcher.pid).children(recursive=True):
                            child.kill()
                        launcher.kill()
                        launcher.wait(timeout=10)
    print("PASS Windows bundle imports, authenticated startup, Unicode paths, duplicate prevention, shutdown and restart")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--inside-runtime", action="store_true")
    args = parser.parse_args()
    bundle = args.bundle.resolve()
    if args.inside_runtime:
        verify(bundle)
    else:
        subprocess.run([str(bundle / "runtime/python.exe"), str(Path(__file__).resolve()),
                        "--bundle", str(bundle), "--inside-runtime"], check=True)


if __name__ == "__main__":
    main()
