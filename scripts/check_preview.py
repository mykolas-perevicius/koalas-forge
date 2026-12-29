"""Exercise the real web page with a deterministic local inventory and no external requests."""
import asyncio
import json
from pathlib import Path
import sys
from unittest.mock import patch

from aiohttp.test_utils import TestServer
from playwright.async_api import async_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gui.koalas_forge_server import KoalasForgeServer
from src.core import profiles


async def check(engine, url, source, expected):
    browser = await engine.launch()
    try:
        page = await browser.new_page(viewport={'width': 402, 'height': 874})
        page.set_default_timeout(7000)
        traffic, errors = [], []
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.on('request', lambda req: traffic.append(req.url))
        response = await page.goto(url)
        assert "connect-src 'none'" in response.headers['content-security-policy']
        assert traffic == [url], traffic
        await page.context.set_offline(True)
        paste = page.locator('#captureText')
        await paste.fill('{"packages":["git"],"token":"fake-private-value"}')
        await page.locator('#reviewPaste').click()
        assert await page.locator('#pasteError').inner_text()
        await paste.fill('')
        await paste.focus()
        await page.keyboard.insert_text(json.dumps(source))
        await page.locator('#reviewPaste').click()
        assert not await paste.input_value()
        assert await page.locator('.plan-step strong').all_text_contents() == [
            row['action'] for row in expected['steps']]
        assert await page.locator('.plan-step code').all_text_contents() == [
            row['command'] for row in expected['steps'] if row['command']]
        assert await page.evaluate("""() => [document.documentElement,
            document.querySelector('#installModal .modal-content')].every(e => e.scrollWidth <= e.clientWidth)""")
        async with page.expect_download() as event:
            await page.locator('#savePlan').click()
        download = await event.value
        assert json.loads((await download.path()).read_bytes()) == expected
        await page.locator('#installModal .close-btn').click()
        assert await page.evaluate("""() => ![JSON.stringify(localStorage),
            JSON.stringify(sessionStorage)].some(s => s.includes('fake-private-value') || s.includes('hexyl'))""")
        assert not errors, errors
        assert traffic == [url], traffic
        print(engine.name, browser.version, '402x874: local preview and saved plan match, no extra requests')
    finally:
        await browser.close()


async def main():
    source = {'version': 1, 'packages': ['git', 'hexyl', 'jq', 'unmapped']}
    async with TestServer(KoalasForgeServer().app) as server, async_playwright() as pw:
        with patch.object(profiles, 'MANAGERS', {profiles.platform.system(): 'brew'}), \
                patch.object(profiles, 'inventory', return_value=({'git', 'jq'}, set(), {'jq'})), \
                patch.object(profiles.shutil, 'which', return_value='brew'):
            expected = profiles.plan(source)
            for engine in (pw.chromium, pw.webkit, pw.firefox):
                await check(engine, str(server.make_url('/')), source, expected)


if __name__ == '__main__':
    asyncio.run(main())
