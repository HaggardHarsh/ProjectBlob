"""Windows security and core transport checks without a model provider."""
import asyncio
import os
from types import SimpleNamespace
import grpc
import pytest
from blob.config import BlobConfig
from blob.ipc.auth import ipc_token
from blob.ipc.server import start_grpc_server
from blob.ipc.event_dispatcher import EventDispatcher
from blob.ipc import blob_service_pb2 as pb, blob_service_pb2_grpc as rpc
from blob.privacy.controls import PrivacyControls, PrivacyBlocked
from blob.privacy.sandbox import sandbox_command

pytestmark = pytest.mark.skipif(os.name != "nt", reason="Windows core")

def test_windows_paths_and_overrides(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert BlobConfig().ipc_token_path == str(tmp_path / "ProjectBlob/private/ipc.token")
    monkeypatch.setenv("BLOB_IPC_TOKEN_PATH", str(tmp_path / "custom/token"))
    assert BlobConfig.load(str(tmp_path / "absent.yaml")).ipc_token_path == str(tmp_path / "custom/token")

def test_private_token_reuse(tmp_path):
    path = tmp_path / "private/token"
    token = ipc_token(path, create=True)
    assert ipc_token(path) == token


def test_existing_foreign_owned_token_is_not_adopted(tmp_path, monkeypatch):
    import win32security
    path = tmp_path / "private/token"
    token = ipc_token(path, create=True)
    original = win32security.GetNamedSecurityInfo
    foreign = win32security.SECURITY_DESCRIPTOR()
    foreign.SetSecurityDescriptorOwner(win32security.CreateWellKnownSid(win32security.WinWorldSid), False)
    def descriptor(name, *args):
        return foreign if os.path.normcase(name) == os.path.normcase(str(path)) else original(name, *args)
    monkeypatch.setattr(win32security, "GetNamedSecurityInfo", descriptor)
    with pytest.raises(ValueError, match="owned by the current Windows account"):
        ipc_token(path, create=True)
    assert path.read_text().strip() == token


def test_rejects_broad_windows_access_list(tmp_path, monkeypatch):
    import ntsecuritycon
    import win32security
    from blob.ipc.windows_acl import current_user, validate
    acl = win32security.ACL()
    everyone = win32security.CreateWellKnownSid(win32security.WinWorldSid)
    acl.AddAccessAllowedAce(win32security.ACL_REVISION, ntsecuritycon.FILE_ALL_ACCESS, everyone)
    descriptor = win32security.SECURITY_DESCRIPTOR()
    descriptor.SetSecurityDescriptorOwner(current_user(), False)
    descriptor.SetSecurityDescriptorDacl(True, acl, False)
    monkeypatch.setattr(win32security, "GetNamedSecurityInfo", lambda *_: descriptor)
    with pytest.raises(ValueError, match="another Windows account"):
        validate(tmp_path / "token")


def test_privacy_can_be_saved_and_commands_blocked(tmp_path):
    path = tmp_path / "private/privacy.json"
    controls = PrivacyControls(path)
    controls.update(cloud_enabled=True)
    assert PrivacyControls(path).cloud_enabled
    with pytest.raises(PrivacyBlocked, match="unavailable on Windows"):
        sandbox_command(["echo", "hello"], controls)

@pytest.mark.asyncio
async def test_authenticated_chat_and_expression(tmp_path):
    dispatcher = EventDispatcher()
    async def reply(message):
        await dispatcher.broadcast(pb.BackendEvent(emote=pb.EmoteCommand(emote=pb.EmoteCommand.HAPPY)))
        await dispatcher.broadcast(pb.BackendEvent(notification=pb.NotificationBubble(text="Hello from Blob")))
        return "Hello from Blob"
    orchestrator = SimpleNamespace(screen_sampler=None, handle_user_message=reply)
    config = SimpleNamespace(ipc_address="127.0.0.1:0", ipc_token_path=str(tmp_path / "private/token"))
    # Reserve a local port for the production start routine.
    import socket
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        config.ipc_address = f"127.0.0.1:{probe.getsockname()[1]}"
    server, service = await start_grpc_server(config, orchestrator, dispatcher)
    try:
        with pytest.raises(RuntimeError):
            await start_grpc_server(config, orchestrator, EventDispatcher())
        async with grpc.aio.insecure_channel(config.ipc_address) as channel:
            stub = rpc.BlobServiceStub(channel)
            with pytest.raises(grpc.aio.AioRpcError) as error:
                await stub.SendUserMessage(pb.UserMessage(text="hello"), timeout=3)
            assert error.value.code() == grpc.StatusCode.UNAUTHENTICATED
            metadata = (("x-blob-token", ipc_token(config.ipc_token_path)),)
            stream = stub.EventStream(metadata=metadata)
            pending = asyncio.create_task(stream.read())
            for _ in range(100):
                if dispatcher.clients:
                    break
                await asyncio.sleep(.01)
            response = await stub.SendUserMessage(pb.UserMessage(text="hello"), metadata=metadata, timeout=3)
            assert response.text == "Hello from Blob"
            event = await asyncio.wait_for(pending, 3)
            assert event.emote.emote == pb.EmoteCommand.HAPPY
            assert (await stream.read()).notification.text == response.text
            stream.cancel()
            executable = os.environ.get("BLOB_CPP_SMOKE")
            if executable:
                process = await asyncio.create_subprocess_exec(executable, config.ipc_address,
                    env={**os.environ, "BLOB_IPC_TOKEN_PATH": config.ipc_token_path})
                assert await asyncio.wait_for(process.wait(), 15) == 0
    finally:
        await service.close_streams()
        await server.stop(0)


def test_chat_uses_owning_windows_console(monkeypatch):
    import subprocess
    import sys
    from blob.desktop import open_chat
    calls = []
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: calls.append((args, kwargs)))
    open_chat(conversation=True)
    assert calls[0][0][0] == [sys.executable, "-m", "blob.client", "--conversation"]
    assert "creationflags" not in calls[0][1]

@pytest.mark.asyncio
async def test_windows_terminal_input_can_be_cancelled(monkeypatch):
    import threading
    from blob.main import read_cli_line
    released = threading.Event()
    monkeypatch.setattr("builtins.input", lambda *_: released.wait(2))
    task = asyncio.create_task(read_cli_line())
    try:
        await asyncio.sleep(.01)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(task, .5)
    finally:
        released.set()


def test_unavailable_capture_does_not_mask_windows_character():
    from blob.ipc.servicer import _shield_active
    controls = SimpleNamespace(paused=False)
    shield = SimpleNamespace(is_capture_blocked=lambda: True)
    orchestrator = SimpleNamespace(controls=controls, screen_sampler=SimpleNamespace(privacy_shield=shield))
    assert not _shield_active(orchestrator)
    controls.paused = True
    assert _shield_active(orchestrator)
