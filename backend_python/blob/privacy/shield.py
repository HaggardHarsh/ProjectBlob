import asyncio
import sys
import logging
from blob.privacy.window_monitor import WindowMonitor
from blob.privacy.blacklist import BlacklistManager
from blob.privacy.screen_filter import sensitive_window

logger = logging.getLogger(__name__)


def capture_block_message(shield):
    """Explain a real shield decision; retain compatibility with simple samplers."""
    reason = getattr(shield, "capture_block_reason", None)
    message = reason() if callable(reason) else None
    return message if isinstance(message, str) and message else "Screen capture is blocked by the privacy shield."


class PrivacyShield:
    def __init__(self, config, event_dispatcher=None, controls=None):
        self.config = config
        self.monitor = WindowMonitor()
        self.blacklist = BlacklistManager(config.blacklist_path)
        self.is_active = False
        self.event_dispatcher = event_dispatcher
        self.controls = controls
        self.awareness = None

    async def _broadcast_state(self, active: bool, reason: str = ""):
        if active and getattr(self, "awareness", None):
            self.awareness.clear("Privacy shield active")
        if not self.event_dispatcher:
            return
        from blob.ipc import blob_service_pb2
        event = blob_service_pb2.BackendEvent()
        event.privacy.activated = active
        event.privacy.reason = reason
        if getattr(self, "controls", None):
            event.privacy.controls_available = True
            event.privacy.manual_pause = self.controls.paused
            event.privacy.cloud_enabled = self.controls.cloud_enabled
        await self.event_dispatcher.broadcast(event)

    def is_capture_blocked(self) -> bool:
        """Recheck the active window at capture time, not only at poll time."""
        return bool(self.capture_block_reason())

    def capture_block_reason(self):
        """Distinguish missing desktop integration from sensitive content or pause."""
        if getattr(self, "controls", None) and self.controls.paused:
            return "Screen capture is blocked by the privacy shield while privacy is paused. Use /privacy resume to continue."
        if sys.platform == "win32":
            return "Screen awareness is unavailable in the Windows core companion."
        window_info = self.monitor.get_active_window()
        if not window_info or not window_info.title or not window_info.process_name:
            return ("Screen capture is blocked by the privacy shield because the active window could not be verified. "
                    "On GNOME Wayland, check that Blob's screen bridge is installed and loaded. "
                    "A newly installed bridge needs a desktop logout/login; restarting Blob alone won't load it.")
        if self.blacklist.is_blacklisted(window_info) or sensitive_window(window_info):
            return ("Screen capture is blocked by the privacy shield because the active window is marked sensitive. "
                    "Switch to a non-sensitive window and try again.")
        return None

    async def run(self):
        while True:
            try:
                window_info = self.monitor.get_active_window() if sys.platform != "win32" else None
                if ((getattr(self, "controls", None) and self.controls.paused) or
                        (sys.platform != "win32" and
                         (not window_info or not window_info.title or not window_info.process_name or
                          self.blacklist.is_blacklisted(window_info) or sensitive_window(window_info)))):
                    if not self.is_active:
                        self.is_active = True
                        logger.info("Privacy Shield ACTIVE")
                        await self._broadcast_state(True, "Sensitive or unverified window")
                else:
                    if self.is_active:
                        self.is_active = False
                        logger.info("Privacy Shield INACTIVE")
                        await self._broadcast_state(False)
            except Exception as e:
                logger.error(f"Error in privacy shield: {e}")
            await asyncio.sleep(self.config.privacy_poll_interval_ms / 1000.0)
