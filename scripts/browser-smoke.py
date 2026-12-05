"""Desktop browser check of the real viewer with generated sources only."""
import argparse
import asyncio
import tempfile
import sys
from ipaddress import IPv4Network
from pathlib import Path

from aiohttp import web
from playwright.async_api import async_playwright, expect

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "src"), str(root / "tests")]

from personal_cam.network import Lan
from personal_cam.security import Vault, create_tls
from personal_cam.server import ViewerServer
from synthetic import synthetic_tracks


class Capture:
    healthy = False

    def subscribe(self):
        self.tracks = synthetic_tracks()
        return self.tracks

    def unsubscribe(self):
        for track in self.tracks.values():
            track.stop()


async def check(directory, engine, media_check):
    vault = Vault(directory)
    authority = create_tls(vault, "127.0.0.1")
    lan = Lan(1, "Browser test", "127.0.0.1", IPv4Network("127.0.0.0/8"))
    capture = Capture()
    server = ViewerServer(vault, capture, lan, allow_loopback=True)
    runner = web.AppRunner(server.app, access_log=None)
    await runner.setup()
    site = web.TCPSite(runner, lan.address, 0, ssl_context=authority.context)
    await site.start()
    server.origin = f"https://127.0.0.1:{runner.addresses[0][1]}"
    try:
        async with async_playwright() as playwright:
            if engine == "webkit":
                browser = await playwright.webkit.launch()
            else:
                browser = await playwright.chromium.launch(
                    channel="msedge", args=["--allow-loopback-in-peer-connection"],
                )
            async with browser:
                # The certificate chain is verified separately by test_http.
                context = await browser.new_context(ignore_https_errors=True)
                await context.add_init_script("Object.defineProperty(navigator, 'standalone', { value: true });")
                page = await context.new_page()
                errors = []
                offers = []
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.on("response", lambda response: offers.append(response.status)
                        if response.url.endswith("/api/offer") else None)
                await page.goto(server.origin)
                assert (await page.locator("img").evaluate("(img) => img.naturalWidth")) == 512
                code = server.pairing.open()
                await page.get_by_label("Code shown on your PC").fill(code)
                await page.get_by_role("button", name="Request pairing").click()
                await expect(page.get_by_text("Approve this phone on your PC.")).to_be_visible()
                server.pairing.approve()
                await expect(page.get_by_text("Waiting for you to press Start on your PC.")).to_be_visible()
                await page.reload()
                await expect(page.get_by_text("Waiting for you to press Start on your PC.")).to_be_visible()
                if media_check:
                    capture.healthy = True
                    try:
                        await expect(page.locator("#feed")).to_be_visible(timeout=16000)
                    except AssertionError as error:
                        raise AssertionError(f"Offer response codes: {offers}; script errors: {errors}") from error
                    button = page.get_by_role("button", name="Tap to watch and listen")
                    if await button.is_visible():
                        await button.click()
                    await page.wait_for_function("() => document.querySelector('#feed').currentTime > 0.5")
                    additional = await context.new_page()
                    await additional.goto(server.origin)
                    await expect(additional.get_by_text("The feed is open on another screen. Retrying…")).to_be_visible(timeout=16000)
                    await additional.close()
                    await page.bring_to_front()
                    capture.healthy = False
                    await server.close_peer()
                    await expect(page.locator("#feed")).to_be_hidden(timeout=12000)
                assert not errors, errors
                await server.revoke()
                await page.reload()
                await expect(page.get_by_label("Code shown on your PC")).to_be_visible()
            print(f"{engine}: assets, pairing, reload, revocation" + (", video and Stop passed" if media_check else " passed"))
    finally:
        await server.close_peer()
        await runner.cleanup()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--engine", choices=["edge", "webkit"], default="edge")
    parser.add_argument("--media", action="store_true")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as folder:
        asyncio.run(check(Path(folder), args.engine, args.media))
