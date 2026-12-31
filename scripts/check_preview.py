"""Playwright checks for the offline file and loopback picker at phone size."""
import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
from unittest.mock import patch

from aiohttp.test_utils import TestServer
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gui.koalas_forge_server import KoalasForgeServer
from src.core import profiles
from src.dashboard.server import DashboardServer, DashboardHandler


async def download(page, selector):
    async with page.expect_download() as event:
        await page.locator(selector).click()
    file = await event.value
    return (await file.path()).read_text(encoding='utf-8')


async def check(engine, url, source, expected):
    browser = await engine.launch()
    try:
        page = await browser.new_page(viewport={'width': 402, 'height': 874}, color_scheme='light')
        page.set_default_timeout(8000)
        traffic, errors = [], []
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.on('request', lambda req: traffic.append(req.url))
        response = await page.goto(url + '#v1/apt/git,jq')
        assert "connect-src 'none'" in response.headers['content-security-policy']
        assert len(traffic) == 1 and traffic[0].split('#')[0] == url, traffic
        await page.context.set_offline(True)
        assert await page.locator('#command').text_content() == 'python3 koala apply apt:git,jq'
        assert 'Administrator rights' in await page.locator('#warnText').inner_text()
        await page.keyboard.press('Tab')
        assert await page.evaluate('document.activeElement.id') == 'theme'
        await page.keyboard.press('Space')
        assert await page.locator('html').get_attribute('class') == 'dark'
        await page.locator('#kits button').nth(2).press('Enter')
        assert await page.locator('.app input:checked').count() == 5
        await page.locator('.app input').first.press('Space')
        assert await page.locator('.app input:checked').count() == 4
        await page.locator('#jump').click()
        await page.locator('#tabs button').first.press('Enter')
        assert 'winget:' in await page.locator('#command').inner_text()
        await page.locator('#inspect').press('Enter')
        for summary in await page.locator('summary').all():
            await summary.press('Enter')
            assert await summary.evaluate('n => n.parentNode.open && !!n.nextElementSibling.textContent')
        script = await download(page, 'dialog .primary')
        assert script.splitlines() == await page.locator('summary code').all_text_contents()
        assert 'winget:ffmpeg,audacity,handbrake,vlc' in script
        await page.keyboard.press('Escape')
        await page.locator('#pasteOpen').click()
        paste = page.locator('#captureText')
        await paste.fill('{"packages":["git"],"token":"fake-private-value"}')
        await page.locator('#modal .primary').click()
        assert await page.locator('#modal [role=alert]').inner_text()
        await paste.fill('')
        await paste.focus()
        await page.keyboard.insert_text(json.dumps(source))
        await page.locator('#modal .primary').click()
        assert json.loads(await download(page, 'dialog .primary')) == expected
        await page.locator('#close').click()
        assert await page.evaluate("""() => ![JSON.stringify(localStorage),
            JSON.stringify(sessionStorage)].some(s => s.includes('fake-private-value') || s.includes('hexyl'))""")
        await page.locator('#shareBtn').click()
        link = await page.locator('dialog textarea').input_value()
        assert link == url + '#v1/brew/git,hexyl,jq', link
        html = await download(page, 'dialog button.wide:not(.primary)')
        assert 'data-setup="#v1/brew/git,hexyl,jq"' in html
        assert 'fake-private-value' not in html and '"steps":' not in html
        await page.locator('#close').click()
        await page.evaluate("location.hash='v1/apt/git%3Bbad'")
        await page.locator('#badLink').wait_for()
        assert await page.locator('#copyBtn').is_disabled()
        assert await page.locator('#inspect').is_disabled()
        assert len(traffic) == 1, traffic
        # WebKit blocks direct navigation from HTTP to file. Open as a fresh document.
        await page.close()
        page = await browser.new_page(viewport={'width': 402, 'height': 874}, color_scheme='dark')
        page.set_default_timeout(8000)
        page.on('pageerror', lambda e: errors.append(str(e)))
        page.on('request', lambda req: traffic.append(req.url))
        await page.goto((ROOT / 'gui/koalas_forge.html').as_uri() + '#v1/brew/obs,vlc')
        await page.context.set_offline(True)
        assert await page.locator('#command').text_content() == 'python3 koala apply brew:obs,vlc'
        await page.locator('#inspect').click()
        assert await page.evaluate("""() => [document.documentElement,
            document.querySelector('dialog')].every(e => e.scrollWidth <= e.clientWidth)""")
        assert page.url.startswith('file:')
        # Firefox omits file: navigation from Playwright request events.
        assert all(req.startswith('file:') for req in traffic[1:]), traffic
        with TemporaryDirectory() as temp:
            shared = Path(temp) / 'copy.html'
            shared.write_text(html, encoding='utf-8')
            copy = await browser.new_page(viewport={'width': 402, 'height': 874})
            copy.on('pageerror', lambda e: errors.append(str(e)))
            copy.on('request', lambda req: traffic.append(req.url))
            await copy.goto(shared.as_uri())
            assert await copy.locator('#command').text_content() == 'python3 koala apply brew:git,hexyl,jq'
            assert await copy.locator('#native').is_hidden()
            assert all(req.startswith('file:') for req in traffic[1:]), traffic
        assert not errors, errors
        print(engine.name, browser.version, '402x874: keyboard, dark mode, links, paste, script and offline file passed')
    finally:
        await browser.close()


async def check_dashboard(engine):
    manager = DashboardServer(port=0)
    browser = await engine.launch()
    try:
        with patch.object(DashboardHandler, 'get_installed_packages', return_value={'installed': []}), \
                patch.object(DashboardHandler, 'change_package', return_value={'success': True, 'output': 'test'}) as change:
            manager.start(open_browser=False)
            page = await browser.new_page()
            response = await page.goto(f'http://127.0.0.1:{manager.port}/')
            assert response.headers['x-frame-options'] == 'DENY'
            assert "frame-ancestors 'none'" in response.headers['content-security-policy']
            await page.locator('#search').fill('git')
            install = page.locator('#all-packages .btn-install').first
            page.once('dialog', lambda dialog: dialog.dismiss())
            await install.click()
            change.assert_not_called()
            page.once('dialog', lambda dialog: dialog.accept())
            async with page.expect_response('**/api/install') as result:
                await install.click()
            assert (await result.value).status == 200
            change.assert_called_once()
            print(engine.name, 'dashboard confirmation passed')
    finally:
        await browser.close()
        manager.stop()


async def main():
    source = {'version': 1, 'packages': ['git', 'hexyl', 'jq']}
    async with TestServer(KoalasForgeServer().app) as server, async_playwright() as pw:
        with patch.object(profiles, 'MANAGERS', {profiles.platform.system(): 'brew'}), \
                patch.object(profiles, 'inventory', return_value=({'git', 'jq'}, set(), {'jq'})), \
                patch.object(profiles.shutil, 'which', return_value='brew'):
            expected = profiles.plan(source)
            for engine in (pw.chromium, pw.webkit, pw.firefox):
                await check(engine, str(server.make_url('/')), source, expected)
                await check_dashboard(engine)


if __name__ == '__main__':
    asyncio.run(main())
