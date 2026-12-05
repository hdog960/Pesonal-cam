"""HTTPS viewer and authenticated signaling. Desktop controls are in-process."""
import asyncio
import secrets
import time
from dataclasses import dataclass
from pathlib import Path

from aiohttp import web

from personal_cam.media import make_answer
from personal_cam.security import COOKIE, PENDING_COOKIE, Pairing

ASSETS = Path(__file__).parent / "viewer"
ASSET_TYPES = {
    "index.html": "text/html", "viewer.css": "text/css",
    "viewer.js": "text/javascript", "manifest.webmanifest": "application/manifest+json",
    "icon.png": "image/png",
}
HEADERS = {
    "Cache-Control": "no-store",
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; "
        "connect-src 'self'; media-src 'self' blob:; manifest-src 'self'; "
        "frame-ancestors 'none'; base-uri 'none'; form-action 'none'; object-src 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Cross-Origin-Resource-Policy": "same-origin",
    "X-Frame-Options": "DENY",
}
LEASE_SECONDS = 12


@dataclass
class Lease:
    peer: object
    token: str
    ip: str
    deadline: float


class ViewerServer:
    def __init__(self, vault, capture, lan, *, allow_loopback=False):
        self.capture = capture
        self.lan = lan
        self.origin = lan.origin
        self.allow_loopback = allow_loopback
        self.pairing = Pairing(vault)
        self.lock = asyncio.Lock()
        self.lease = None
        self.attempts = {}
        self.permitted = True
        self.app = web.Application(middlewares=[self.guard], client_max_size=28 * 1024)
        self.app.router.add_get("/", self.asset)
        for filename in ASSET_TYPES.keys() - {"index.html"}:
            self.app.router.add_get("/" + filename, self.asset)
        self.app.router.add_get("/api/state", self.state)
        self.app.router.add_post("/api/pair", self.pair)
        self.app.router.add_post("/api/finish", self.finish)
        self.app.router.add_post("/api/offer", self.offer)
        self.app.router.add_post("/api/heartbeat", self.heartbeat)
        self.app.router.add_post("/api/leave", self.leave)

    @web.middleware
    async def guard(self, request, handler):
        try:
            if not self.permitted or not request.secure:
                raise web.HTTPServiceUnavailable()
            if request.headers.get("Host") != self.origin.removeprefix("https://"):
                raise web.HTTPMisdirectedRequest()
            if not self.lan.permits(request.remote, allow_loopback=self.allow_loopback):
                raise web.HTTPForbidden()
            if request.method == "POST":
                if request.headers.get("Origin") != self.origin:
                    raise web.HTTPForbidden()
                if request.content_type != "application/json":
                    raise web.HTTPUnsupportedMediaType()
            public = request.path in ("/api/pair", "/api/finish")
            if request.path.startswith("/api/") and not public:
                if not self.pairing.authenticated(request.cookies.get(COOKIE, "")):
                    raise web.HTTPUnauthorized()
            response = await handler(request)
        except web.HTTPException as exc:
            exc.headers.update(HEADERS)
            raise
        response.headers.update(HEADERS)
        return response

    async def asset(self, request):
        name = request.path.removeprefix("/") or "index.html"
        if name not in ASSET_TYPES:
            raise web.HTTPNotFound()
        return web.Response(body=(ASSETS / name).read_bytes(), content_type=ASSET_TYPES[name])

    async def _data(self, request):
        try:
            data = await request.json()
        except (ValueError, UnicodeError, RecursionError):
            raise web.HTTPBadRequest()
        if not isinstance(data, dict):
            raise web.HTTPBadRequest()
        return data

    def _limit(self, resource, interval, limit):
        now = time.monotonic()
        times = [t for t in self.attempts.get(resource, ()) if now - t < interval]
        if len(times) >= limit:
            raise web.HTTPTooManyRequests()
        self.attempts[resource] = times + [now]

    async def state(self, request):
        return web.json_response({"state": "ready" if self.capture.healthy else "waiting"})

    async def pair(self, request):
        self._limit("pair", 10, 20)
        code = (await self._data(request)).get("code")
        if not isinstance(code, str) or len(code) != 8 or not code.isascii() or not code.isdecimal():
            raise web.HTTPBadRequest()
        pending = self.pairing.request(code)
        if not pending:
            raise web.HTTPForbidden()
        response = web.json_response({"state": "approve_on_pc"}, status=202)
        self._cookie(response, PENDING_COOKIE, pending, 120)
        return response

    async def finish(self, request):
        self._limit("finish", 10, 20)
        await self._data(request)
        pending = request.cookies.get(PENDING_COOKIE, "")
        if not self.pairing.waiting(pending):
            raise web.HTTPForbidden()
        credential = self.pairing.finish(pending)
        if not credential:
            return web.json_response({"state": "approve_on_pc"}, status=202)
        response = web.json_response({"state": "paired"})
        self._cookie(response, COOKIE, credential, 34560000)
        self._cookie(response, PENDING_COOKIE, "", 0)
        return response

    @staticmethod
    def _cookie(response, key, value, age):
        response.set_cookie(key, value, secure=True, httponly=True, samesite="Strict", path="/", max_age=age)

    async def offer(self, request):
        data = await self._data(request)
        sdp = data.get("sdp")
        if not isinstance(sdp, str) or data.get("type") != "offer":
            raise web.HTTPBadRequest()
        self._limit("offer", 10, 6)
        async with self.lock:
            # Recheck the credential after waiting for another operation.
            if not self.permitted or not self.pairing.authenticated(request.cookies.get(COOKIE, "")):
                raise web.HTTPUnauthorized()
            await self._reap()
            if self.lease:
                raise web.HTTPConflict()
            if not self.capture.healthy:
                raise web.HTTPServiceUnavailable()
            tracks = self.capture.subscribe()
            try:
                async with asyncio.timeout(5):
                    peer, answer = await make_answer(
                        sdp, self.lan.address, request.remote, self.lan.subnet, tracks,
                        allow_loopback=self.allow_loopback,
                        interface_index=self.lan.index,
                    )
                if not self.permitted or not self.capture.healthy:
                    await peer.close()
                    raise web.HTTPServiceUnavailable()
            except (ValueError, TypeError, AttributeError, AssertionError, IndexError, KeyError, OverflowError):
                self.capture.unsubscribe()
                raise web.HTTPBadRequest()
            except (TimeoutError, OSError):
                self.capture.unsubscribe()
                raise web.HTTPServiceUnavailable()
            except BaseException:
                self.capture.unsubscribe()
                raise
            token = secrets.token_urlsafe(24)
            self.lease = Lease(peer, token, request.remote, time.monotonic() + LEASE_SECONDS)
            return web.json_response({"type": answer.type, "sdp": answer.sdp, "lease": token})

    async def heartbeat(self, request):
        data = await self._data(request)
        lease = self.lease
        if not self.capture.healthy or not self._owns(lease, request.remote, data.get("lease")):
            raise web.HTTPGone()
        lease.deadline = time.monotonic() + LEASE_SECONDS
        return web.json_response({"state": "ready"})

    async def leave(self, request):
        data = await self._data(request)
        async with self.lock:
            if self._owns(self.lease, request.remote, data.get("lease")):
                await self._close_peer()
        return web.Response(status=204)

    @staticmethod
    def _owns(lease, ip, token):
        return bool(lease and isinstance(token, str) and token.isascii()
                    and len(token) == 32 and lease.ip == ip
                    and secrets.compare_digest(lease.token, token))

    async def _reap(self):
        lease = self.lease
        if lease and (
            lease.deadline <= time.monotonic() or not self.capture.healthy
            or lease.peer.connectionState in ("failed", "closed")
        ):
            await self._close_peer()

    async def reap(self):
        async with self.lock:
            await self._reap()

    async def _close_peer(self):
        lease, self.lease = self.lease, None
        if lease:
            self.capture.unsubscribe()
            await lease.peer.close()

    async def close_peer(self):
        async with self.lock:
            await self._close_peer()

    async def revoke(self):
        self.pairing.revoke()
        await self.close_peer()

    @property
    def connected(self):
        return bool(self.lease and self.lease.peer.connectionState == "connected")
