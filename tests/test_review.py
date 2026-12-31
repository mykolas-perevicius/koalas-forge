"""Regression tests for the localhost servers. Never start a browser or installer."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading
import time
from unittest.mock import AsyncMock, Mock, patch

from aiohttp.test_utils import TestClient, TestServer
import pytest

from gui.koalas_forge_server import KoalasForgeServer
from src.core.installer import PackageInstaller
from src.dashboard import server as dash

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize('name', ['launch_gui.sh', 'start_sync.sh'])
def test_launchers_only_forward_to_protected_server(name):
    text = (ROOT / name).read_text()
    assert 'launch.sh' in text and '"$@"' in text and 'gui_server.py' not in text
    assert not (ROOT / 'gui/gui_server.py').exists()


@pytest.fixture
def handler():
    return object.__new__(dash.DashboardHandler)


@pytest.fixture
def installer(monkeypatch):
    obj = PackageInstaller()
    monkeypatch.setattr(dash, 'get_installer', lambda: obj)
    return obj


@pytest.mark.parametrize('system, count', [('Darwin', 208), ('Linux', 80), ('Windows', 0)])
def test_dashboard_compatibility(handler, installer, system, count):
    installer.platform_info['os'] = system
    data = handler.get_packages()
    assert data['total'] == count
    for row in data['packages']:
        installer._build_install_command(installer.get_package(row['name']))


def test_bulk_brew_inventory(handler, installer):
    installer.platform_info['os'] = 'Darwin'
    calls = []

    def brew(args, **kwargs):
        calls.append(args)
        stdout = 'git\nvlc\n' if '--formula' in args else 'firefox\n'
        return subprocess.CompletedProcess(args, 0, stdout, '')

    with patch('subprocess.run', side_effect=brew):
        result = handler.get_installed_packages()
    assert calls == [['brew', 'list', '--formula', '-1'], ['brew', 'list', '--cask', '-1']]
    assert set(result['installed']) == {'git', 'firefox'}


@pytest.mark.parametrize('method,verb', [('update', 'upgrade'), ('uninstall', 'uninstall')])
def test_brew_linux_changes(installer, method, verb):
    installer.platform_info['os'] = 'Linux'
    installer._run_command = AsyncMock(return_value={'success': True})
    assert asyncio.run(getattr(installer, method)('git'))['success']
    installer._run_command.assert_awaited_once_with(['brew', verb, '--formula', 'git'], 'Git')
    assert not asyncio.run(getattr(installer, method)('docker'))['success']


@pytest.fixture
def dashboard(installer):
    manager = dash.DashboardServer(port=0)
    with patch.object(dash.webbrowser, 'open'):
        server = manager.start()
        try:
            yield server.server_address
        finally:
            manager.stop()


def request(address, path='/', data=None, headers=None):
    connection = HTTPConnection(*address, timeout=3)
    try:
        connection.request('POST' if data else 'GET', path, json.dumps(data) if data else None,
                           {'Content-Type': 'application/json', **(headers or {})})
        response = connection.getresponse()
        return response.status, response.headers, response.read()
    finally:
        connection.close()


def frame_protection(headers):
    assert headers.get('X-Frame-Options') == 'DENY'
    assert "frame-ancestors 'none'" in headers.get('Content-Security-Policy', '')


def test_dashboard_headers(dashboard):
    frame_protection(request(dashboard)[1])


def test_confirmation_precedes_install(dashboard):
    html = request(dashboard)[2].decode()
    install = html.split('function installPackage(packageName)')[1].split('function uninstallPackage')[0]
    assert install.index('confirm(') < install.index('fetch(')


@pytest.mark.parametrize('headers', [{'Host': 'foreign.invalid'}, {'Origin': 'https://foreign.invalid'}])
def test_foreign_dashboard_request(dashboard, headers):
    with patch.object(dash.DashboardHandler, 'change_package', return_value={}) as change:
        assert request(dashboard, '/api/install', {'package': 'git'}, headers)[0] == 403
        change.assert_not_called()


def test_picker_headers_and_foreign_requests():
    async def check():
        server = KoalasForgeServer()
        async with TestClient(TestServer(server.app)) as client:
            with patch('gui.koalas_forge_server.plan', return_value={}):
                for headers in ({'Host': 'other.invalid'}, {'Origin': 'https://other.invalid'}):
                    response = await client.post('/api/install', json={'apps': ['git'], 'dry_run': True},
                                                 headers=headers)
                    assert response.status == 403
                frame_protection((await client.get('/')).headers)
    asyncio.run(check())


def test_slow_install_does_not_block_reads_or_allow_concurrent_change(dashboard):
    entered = threading.Event()
    release = threading.Event()

    def slow(*args):
        entered.set()
        release.wait(4)
        return {'success': True}

    with patch.object(dash.DashboardHandler, 'change_package', side_effect=slow) as change, \
            ThreadPoolExecutor(3) as pool:
        first = pool.submit(request, dashboard, '/api/install', {'package': 'git', 'confirmed': True})
        try:
            assert entered.wait(1)
            assert pool.submit(request, dashboard, '/api/packages').result(timeout=1)[0] == 200
            second = pool.submit(request, dashboard, '/api/uninstall', {'package': 'git', 'confirmed': True})
            assert second.result(timeout=1)[0] == 409
            assert change.call_count == 1
        finally:
            release.set()
        assert first.result()[0] == 200


def test_install_has_no_input_and_a_separate_session(handler):
    proc = Mock(returncode=0)
    proc.communicate.return_value = ('ok', '')
    with patch('subprocess.Popen', return_value=proc) as spawn, patch('subprocess.run'):
        handler.change_package('install', 'git')
        assert spawn.call_args.kwargs['stdin'] == subprocess.DEVNULL
        assert spawn.call_args.kwargs['start_new_session'] is True


def test_timeout_kills_process_group_and_reaps_child(handler):
    proc = Mock(pid=12345)
    expired = subprocess.TimeoutExpired('koala', 1)
    proc.communicate.side_effect = [expired, ('', '')]
    with patch('subprocess.Popen', return_value=proc), patch('subprocess.run', side_effect=expired), \
            patch('os.killpg') as kill:
        result = handler.change_package('install', 'git')
    assert not result['success']
    assert any(c.args == (proc.pid, signal.SIGKILL) for c in kill.call_args_list)
    assert proc.communicate.call_count >= 2


def test_actual_timeout_contains_a_harmless_grandchild(handler, tmp_path, monkeypatch):
    # Launch only this fixture, even if the implementation regresses.
    marker = tmp_path / 'survived'
    started = tmp_path / 'started'
    child = ("import time,signal,pathlib; signal.signal(signal.SIGTERM, signal.SIG_IGN); "
             f"pathlib.Path({str(started)!r}).touch(); time.sleep(1); pathlib.Path({str(marker)!r}).touch()")
    parent = ("import subprocess,sys,time; "
              f"subprocess.Popen([sys.executable, '-c', {child!r}]); time.sleep(2)")
    popen = subprocess.Popen

    def fake_child(args, **kwargs):
        return popen([sys.executable, '-c', parent], **kwargs)

    monkeypatch.setattr(dash, 'INSTALL_TIMEOUT', 0.55, raising=False)
    with patch('subprocess.Popen', side_effect=fake_child):
        result = handler.change_package('install', 'git')
    assert started.exists()
    time.sleep(1.1)
    assert not result['success'] and not marker.exists()


def test_dashboard_requires_explicit_confirmation(dashboard):
    with patch.object(dash.DashboardHandler, 'change_package', return_value={}) as change:
        for data in ({'package': 'git'}, {'package': 'git', 'confirmed': 'yes'}):
            assert request(dashboard, '/api/install', data)[0] == 400
        change.assert_not_called()


def test_picker_rejects_unconfirmed_install():
    async def check():
        server = KoalasForgeServer()
        async with TestClient(TestServer(server.app)) as client:
            with patch.object(server, 'run_installation') as run:
                response = await client.post('/api/install', json={'apps': ['git']})
                assert response.status == 400
                run.assert_not_called()
    asyncio.run(check())


def test_change_lock_is_shared_between_handlers(dashboard):
    entered = threading.Event()
    release = threading.Event()

    def slow(*args):
        entered.set()
        release.wait(2)
        return {'success': True}

    with patch.object(dash.DashboardHandler, 'change_package', side_effect=slow), ThreadPoolExecutor(2) as pool:
        first = pool.submit(request, dashboard, '/api/install', {'package': 'git', 'confirmed': True})
        try:
            assert entered.wait(1)
            second = pool.submit(request, dashboard, '/api/install', {'package': 'jq', 'confirmed': True})
            assert second.result(timeout=1)[0] == 409
        finally:
            release.set()
        assert first.result()[0] == 200
