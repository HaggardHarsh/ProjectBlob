"""Desktop session startup and a terminal launcher for reconnectable chat."""

import argparse
import os
import shutil
import subprocess
import sys


def open_chat(*, conversation=False):
    chat = [sys.executable, "-m", "blob.client"]
    if conversation:
        chat.append("--conversation")
    if sys.platform == "win32":
        subprocess.run(chat, check=True)
        return
    for terminal, flags in (("xdg-terminal-exec", []), ("ptyxis", ["--"]), ("kgx", ["--"]), ("gnome-terminal", ["--"]),
                            ("konsole", ["-e"]), ("xfce4-terminal", ["-x"]), ("xterm", ["-e"])):
        executable = shutil.which(terminal)
        if executable:
            # The overlay tracks this helper until terminal startup finishes.
            # Some terminals remain attached for the whole chat session.
            subprocess.run([executable, *flags, *chat], start_new_session=True, check=True)
            return
    raise RuntimeError("No terminal launcher found. Open a terminal and run blob-chat (or python -m blob.client).")


def start_session():
    if sys.platform == "win32":
        raise RuntimeError("Use tools/start_windows.ps1 to start the Windows companion.")
    variables = [key for key in ("DISPLAY", "WAYLAND_DISPLAY", "XAUTHORITY", "DBUS_SESSION_BUS_ADDRESS",
                                "XDG_CURRENT_DESKTOP", "XDG_SESSION_TYPE") if key in os.environ]
    if variables:
        subprocess.run(["systemctl", "--user", "import-environment", *variables], check=True)
    subprocess.run(["systemctl", "--user", "restart", "blob-backend.service", "blob-overlay.service"], check=True)


def windows_ready():
    """Check the authenticated backend without importing the interactive client."""
    from blob.config import BlobConfig
    from blob.ipc.auth import ipc_token
    from blob.ipc import blob_service_pb2 as pb, blob_service_pb2_grpc as rpc
    import grpc
    config = BlobConfig.load()
    try:
        token = ipc_token(config.ipc_token_path)
        with grpc.insecure_channel(config.ipc_address) as channel:
            rpc.BlobServiceStub(channel).GetBlobState(
                pb.Empty(), metadata=(("x-blob-token", token),), timeout=1)
        return True
    except (OSError, ValueError, grpc.RpcError):
        return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ready", action="store_true")
    parser.add_argument("--startup", action="store_true")
    parser.add_argument("--conversation", action="store_true", help="Reply to Blob's current invitation")
    args = parser.parse_args()
    if args.ready:
        raise SystemExit(0 if windows_ready() else 1)
    try:
        start_session() if args.startup else open_chat(conversation=args.conversation)
    except (RuntimeError, OSError, subprocess.CalledProcessError) as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
