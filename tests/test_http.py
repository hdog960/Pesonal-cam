import ssl
from ipaddress import IPv4Network

import aiohttp
import pytest
from aiohttp import web

from personal_cam.network import Lan
from personal_cam.security import COOKIE, Vault, create_tls
from personal_cam.server import ViewerServer


class Stopped:
    healthy = False


@pytest.mark.asyncio
async def test_trusted_https_pairing_origin_and_revocation(tmp_path):
    vault = Vault(tmp_path)
    identity = create_tls(vault, "127.0.0.1")
    lan = Lan(1, "Test interface", "127.0.0.1", IPv4Network("127.0.0.0/8"))
    viewer = ViewerServer(vault, Stopped(), lan, allow_loopback=True)
    runner = web.AppRunner(viewer.app, access_log=None)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0, ssl_context=identity.context)
    await site.start()
    port = runner.addresses[0][1]
    origin = f"https://127.0.0.1:{port}"
    viewer.origin = origin
    client_tls = ssl.create_default_context(cadata=ssl.DER_cert_to_PEM_cert(identity.root))
    try:
        async with aiohttp.ClientSession(
            cookie_jar=aiohttp.CookieJar(unsafe=True),
            connector=aiohttp.TCPConnector(ssl=client_tls),
        ) as phone:
            async with phone.get(origin + "/") as response:
                assert response.status == 200
                assert response.headers["Cache-Control"] == "no-store"
                assert "camera=()" in response.headers["Permissions-Policy"]
            async with phone.get(origin + "/api/state", headers={"Host": "evil.test"}) as response:
                assert response.status == 421
            async with phone.post(origin + "/api/offer", json={}, headers={"Origin": origin}) as response:
                assert response.status == 401
            code = viewer.pairing.open()
            async with phone.post(origin + "/api/pair", json={"code": code},
                                  headers={"Origin": "https://evil.test"}) as response:
                assert response.status == 403
            async with phone.post(origin + "/api/pair", json={"code": code},
                                  headers={"Origin": origin}) as response:
                assert response.status == 202
            async with phone.post(origin + "/api/finish", json={}, headers={"Origin": origin}) as response:
                assert response.status == 202
            viewer.pairing.approve()
            async with phone.post(origin + "/api/finish", json={}, headers={"Origin": origin}) as response:
                assert response.status == 200
                assert response.cookies[COOKIE]["httponly"] and response.cookies[COOKIE]["secure"]
            async with phone.get(origin + "/api/state") as response:
                assert await response.json() == {"state": "waiting"}
            await viewer.revoke()
            async with phone.get(origin + "/api/state") as response:
                assert response.status == 401
    finally:
        await runner.cleanup()
