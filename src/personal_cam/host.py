"""Desktop-owned lifecycle. The HTTP viewer never calls capture controls."""
import asyncio
import socket
from dataclasses import dataclass
from datetime import UTC, datetime

from aiohttp import web

from personal_cam.capture import CAPTURE_ERROR, Capture, enumerate_devices
from personal_cam.network import HTTPS_PORT, available_networks, bind_ipv4, suspended_milliseconds
from personal_cam.security import create_tls
from personal_cam.server import ViewerServer


@dataclass(frozen=True)
class Snapshot:
    status: str
    detail: str
    origin: str = ""
    fingerprint: str = ""
    paired: bool = False
    pairing: bool = False
    pending: bool = False
    code: str = ""


class Host:
    def __init__(self, vault, capture=None, networks=available_networks):
        self.vault = vault
        self.capture = capture if capture is not None else Capture()
        self.networks = networks
        self.lan = self.identity = self.runner = self.viewer = None
        self.monitor = self.check = self.starting = None
        self.state = "Stopped"
        self.detail = "Camera and microphone are off."
        self.stopping = False

    async def launch(self):
        self.monitor = asyncio.create_task(self._monitor())

    def snapshot(self):
        viewer = self.viewer
        pairing = viewer.pairing if viewer else None
        enabled = pairing.enabled if pairing else False
        return Snapshot(
            "Phone connected" if self.state == "Ready" and viewer and viewer.connected else self.state,
            self.detail, self.lan.origin if self.lan else "",
            self.identity.fingerprint if self.identity else "",
            bool(self.vault.data.get("phone_verifier")), enabled,
            bool(enabled and pairing.pending and not pairing.approved),
            pairing.code or "" if enabled else "",
        )

    async def _set_network(self, networks):
        selected = self.vault.data.get("interface")
        valid = [n for n in networks if n.index == selected] if selected else networks
        next_lan = valid[0] if len(valid) == 1 else None
        if next_lan == self.lan and self.viewer:
            if datetime.now(UTC) >= self.identity.renew_at:
                try:
                    self.identity = create_tls(self.vault, self.lan.address, self.identity.context)
                except Exception:
                    await self._disconnect("Certificate renewal failed. Check the PC clock and local app data.")
                    self.state = "Error"
            return
        if self.viewer:
            await self._disconnect("Network changed. Camera and microphone are off. Press Start when ready.")
        if next_lan is None:
            if self.state == "Stopped":
                self.detail = (
                    "Choose one Private home network in Settings." if networks
                    else "Connect to your trusted Windows Private home network."
                )
            return
        runner = None
        listener = None
        try:
            identity = create_tls(self.vault, next_lan.address)
            viewer = ViewerServer(self.vault, self.capture, next_lan)
            runner = web.AppRunner(viewer.app, access_log=None, shutdown_timeout=1)
            await runner.setup()
            listener = bind_ipv4(next_lan.address, HTTPS_PORT, socket.SOCK_STREAM, next_lan.index)
            site = web.SockSite(runner, listener, ssl_context=identity.context)
            await site.start()
        except BaseException as error:
            if runner:
                await runner.cleanup()
            if listener:
                listener.close()
            if isinstance(error, asyncio.CancelledError):
                raise
            self.state = "Error"
            self.detail = str(error) if isinstance(error, ValueError) else (
                "The secure viewer could not start. Check that TCP port 45180 is available."
            )
            return
        self.lan, self.identity, self.runner, self.viewer = next_lan, identity, runner, viewer
        if self.state == "Stopped":
            self.detail = "Camera and microphone are off."

    async def _disconnect(self, detail):
        viewer = self.viewer
        if viewer:
            viewer.permitted = False
            viewer.pairing.cancel()
        await self.stop(detail)
        if self.runner:
            await self.runner.cleanup()
        self.viewer = self.runner = self.lan = self.identity = None

    async def _monitor(self):
        loop = asyncio.get_running_loop()
        next_check = 0
        sleep_total = suspended_milliseconds()
        try:
            while True:
                slept = suspended_milliseconds()
                if slept - sleep_total > 500:
                    await self._disconnect("Windows slept. Press Start to resume capture.")
                    next_check = 0
                sleep_total = slept
                if self.check and self.check.done():
                    query, self.check = self.check, None
                    try:
                        networks = query.result()
                    except Exception:
                        await self._disconnect("Windows could not verify the home network. Capture stopped.")
                    else:
                        await self._set_network(networks)
                if not self.check and loop.time() >= next_check:
                    self.check = asyncio.create_task(self.networks())
                    next_check = loop.time() + 3
                if self.state == "Ready" and not self.capture.healthy:
                    await self.stop()
                    self.state, self.detail = "Error", CAPTURE_ERROR
                if self.viewer:
                    await self.viewer.reap()
                await asyncio.sleep(.2)
        finally:
            if self.check:
                self.check.cancel()
                await asyncio.gather(self.check, return_exceptions=True)

    async def settings(self):
        try:
            networks = await self.networks()
        except Exception:
            networks = []
        try:
            devices = await enumerate_devices()
        except Exception:
            devices = {"video": [], "audio": []}
        return networks, devices, dict(self.vault.data.get("settings", {})), self.vault.data.get("interface")

    async def save_settings(self, interface, camera, microphone):
        if self.vault.data.get("interface") != interface:
            await self._disconnect("Network selection changed. Press Start when ready.")
        self.vault.update(interface=interface, settings={"video": camera, "audio": microphone})

    @staticmethod
    def _select(kind, devices, settings, camera=None):
        if settings.get(kind):
            return settings[kind]
        options = devices.get(kind, [])
        if not options:
            return None
        if kind == "audio" and camera:
            label = next((entry[1].lower() for entry in devices["video"] if entry[0] == camera), "")
            if len(label) > 3:
                matching = [entry[0] for entry in options if label in entry[1].lower()]
                if len(matching) == 1:
                    return matching[0]
        return next((entry[0] for entry in options if "usb" in " ".join(entry).lower()), options[0][0])

    async def start(self):
        if self.state not in ("Stopped", "Error") or not self.viewer or self.stopping:
            return
        self.state, self.detail = "Starting", "Opening the camera and microphone…"
        self.starting = asyncio.current_task()
        try:
            # Recheck the network on every explicit start.
            if self.lan not in await self.networks():
                self.state, self.detail = "Error", "Select your trusted Windows Private home network."
                return
            devices = await enumerate_devices()
            settings = self.vault.data.get("settings", {})
            camera = self._select("video", devices, settings)
            await self.capture.start(
                camera, self._select("audio", devices, settings, camera),
            )
            self.state, self.detail = "Ready", "Camera and microphone are on."
        except Exception:
            await self.capture.stop()
            self.state, self.detail = "Error", CAPTURE_ERROR
        finally:
            self.starting = None

    async def stop(self, detail="Camera and microphone are off."):
        if self.stopping:
            return
        self.stopping = True
        self.state, self.detail = "Stopping", "Releasing the camera and microphone…"
        try:
            if self.starting and self.starting is not asyncio.current_task():
                self.starting.cancel()
                await asyncio.gather(self.starting, return_exceptions=True)
            # Stop making frames available before closing the encrypted peer.
            await self.capture.stop()
            if self.viewer:
                await self.viewer.close_peer()
        finally:
            self.state, self.detail = "Stopped", detail
            self.stopping = False

    async def pair_action(self, action):
        if not self.viewer:
            if action == "revoke":
                self.vault.update(phone_verifier=None)
            return
        pairing = self.viewer.pairing
        if action == "open" and not pairing.paired and not pairing.enabled:
            pairing.open()
        elif action == "approve":
            pairing.approve()
        elif action == "cancel":
            pairing.cancel()
        elif action == "revoke":
            await self.viewer.revoke()

    async def certificate(self):
        if not self.identity:
            return None
        return self.identity.root

    async def close(self):
        if self.monitor:
            self.monitor.cancel()
            await asyncio.gather(self.monitor, return_exceptions=True)
        await self._disconnect("Camera and microphone are off.")
