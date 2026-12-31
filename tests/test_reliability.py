"""Offline tests. Only the stub directory is visible to CLI child processes."""
import asyncio
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import AsyncMock, patch

from aiohttp.test_utils import TestClient, TestServer
import pytest
import yaml

from gui.koalas_forge_server import KoalasForgeServer
from src.core.event_system import EventBus, EventType
from src.core.installer import PackageInstaller

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def cli(tmp_path):
    brew = tmp_path / 'brew'
    brew.write_text("""#!/bin/sh
echo "$@" >> "$HOME/calls"
case "$1 $2 $3" in
  "list --formula git") exit 0 ;;
  "install jq " | "reinstall git ") exit 0 ;;
  "install "*) echo "manager rejected $2" >&2; exit 42 ;;
  *) exit 1 ;;
esac
""")
    brew.chmod(0o755)

    def run(*args, ok=True, stdin=''):
        result = subprocess.run(
            [sys.executable, str(ROOT / 'koala'), *args], cwd=tmp_path,
            env={'HOME': str(tmp_path), 'PATH': str(tmp_path), 'LANG': 'C.UTF-8'},
            text=True, capture_output=True, timeout=20, input=stdin)
        assert 'Traceback' not in result.stderr + result.stdout
        assert (result.returncode == 0) == ok, result.stdout + result.stderr
        return result.stdout + result.stderr

    return run


def test_dry_run_never_calls_manager_or_records_install(cli, tmp_path):
    out = cli('i', 'git', 'python@3.11', '--dry-run')
    assert 'Would run: brew install python@3.11' in out
    assert 'Planned: 2' in out and 'Installed:' not in out
    assert not (tmp_path / 'calls').exists()
    assert not list((tmp_path / '.koalas-forge').rglob('*.json'))


@pytest.mark.parametrize('flags', [[], ['--sequential']])
def test_partial_failure_and_history(cli, tmp_path, flags):
    out = cli('install', 'jq', 'tree', '-y', *flags, ok=False)
    assert 'manager rejected tree' in out and 'Failed: 1' in out
    history = tmp_path / '.koalas-forge/history/install_history.json'
    entries = json.loads(history.read_text())['entries']
    assert {e['package']: e['success'] for e in entries} == {'jq': True, 'tree': False}
    assert 'tree' in cli('history')


def test_already_installed_and_force(cli, tmp_path):
    assert 'already installed' in cli('install', 'git', '-y')
    assert 'install git' not in (tmp_path / 'calls').read_text()
    cli('install', 'git', '-y', '--force')
    assert 'reinstall git' in (tmp_path / 'calls').read_text()


def test_invalid_input_cannot_start_a_command(cli, tmp_path):
    for name in ['git; echo bad > marker', '--help', '$(echo bad > marker)', 'missing']:
        cli('install', '--', name, ok=False)
    assert not (tmp_path / 'marker').exists()
    assert not (tmp_path / 'calls').exists()


@pytest.mark.parametrize('args', [
    ['update', 'git'], ['update', '--all'], ['uninstall', 'git'],
    ['rollback', 'restore', 'missing'], ['plugin', 'reload', 'missing'],
    ['batch', 'missing.txt'], ['preset', 'missing'], ['install', 'docker', '--dry-run'],
    ['verify', 'tree'], ['sync', 'push'], ['sync', 'pull'],
])
def test_errors_are_nonzero(cli, args):
    out = cli(*args, ok=False)
    assert 'has no attribute' not in out


def test_import_batch_and_export(cli, tmp_path):
    cli('export', 'saved.json')
    assert 'brew install git' in cli('import', 'saved.json', '--dry-run')
    (tmp_path / 'apps.txt').write_text('# comment\ntree\n')
    assert 'manager rejected' in cli('batch', 'apps.txt', ok=False)
    (tmp_path / 'bad.yaml').write_text('- missing\n')
    cli('import', 'bad.yaml', '--dry-run', ok=False)


def test_privacy_and_snapshots(cli, tmp_path):
    cli('privacy', 'disable')
    assert 'Tracking Enabled: ❌ No' in cli('privacy')
    cli('install', 'jq', '-y')
    assert 'No history' in cli('history')
    cli('privacy', 'enable')
    cli('privacy', 'set', 'auto_clear_days', '14')
    assert '14 days' in cli('privacy')
    assert 'snapshot_' in cli('rollback', 'list')
    cli('cleanup', '--keep', '0', '--dry-run')
    assert 'snapshot_' in cli('rollback', 'list')


def test_catalog_is_addressable_and_safe():
    installer = PackageInstaller()
    installer.platform_info['os'] = 'Darwin'
    data = yaml.safe_load((ROOT / 'apps.yaml').read_text())
    apps = sum(data['apps'].values(), [])
    assert len(apps) == len(installer.packages_db) == len({a['package'] for a in apps})
    for item in apps:
        pkg = installer.get_package(item['package'])
        assert pkg.name == item['name']
        assert installer._build_install_command(pkg)[-1] == item['package']
        assert not {'pre_install', 'post_install'} & item.keys()
    assert installer.get_package('docker').package == 'docker-desktop'
    assert installer.get_package('skype') is None


def test_invalid_catalog_id_never_reaches_process():
    installer = PackageInstaller()
    with patch('subprocess.run') as probe, patch('asyncio.create_subprocess_exec') as execute:
        for value in ['--force', '../file', 'git;echo', 'git\nother', 'a b']:
            installer.get_package('git').package = value
            assert not asyncio.run(installer.install('git'))['success']
        probe.assert_not_called()
        execute.assert_not_called()


def test_macos_commands_and_failure_event():
    bus = EventBus()
    installer = PackageInstaller(bus)
    installer.platform_info['os'] = 'Darwin'
    installer.is_installed = AsyncMock(return_value=False)
    installer._run_command = AsyncMock(return_value={'success': False, 'error': 'rejected'})
    assert not asyncio.run(installer.install('docker'))['success']
    installer._run_command.assert_awaited_with(['brew', 'install', '--cask', 'docker-desktop'], 'Docker')
    assert bus.get_history()[-1].type == EventType.INSTALL_FAILED
    installer.is_installed.return_value = True
    assert not asyncio.run(installer.update('git'))['success']
    assert not asyncio.run(installer.uninstall('git'))['success']


def test_web_preview_and_failed_install(monkeypatch, tmp_path):
    monkeypatch.setenv('PATH', str(tmp_path))

    async def exercise():
        server = KoalasForgeServer()
        async with TestClient(TestServer(server.app)) as client:
            page = await (await client.get('/')).text()
            assert 'Inspect script' in page
            assert 'installed successfully' not in page
            for data in [{'apps': ['--help']}, {'apps': ['git'], 'dry_run': 'false'}]:
                assert (await client.post('/api/install', json=data)).status == 400
            for dry in [True, False]:
                response = await client.post('/api/install', json={'apps': ['git'], 'dry_run': dry, 'confirmed': True})
                assert response.status == 200
                if server.installation_task:
                    await server.installation_task
                assert server.install_stats['installed'] == 0
                assert server.install_stats['failed'] == int(not dry)
                assert server.install_stats['planned'] == int(dry)
            assert (await client.post('/api/update', json={})).status == 400

    asyncio.run(exercise())


def test_configured_dry_run(cli, tmp_path):
    cli('config', 'set', 'dry_run_by_default', 'true')
    assert 'Planned: 1' in cli('install', 'jq')
    assert not (tmp_path / 'calls').exists()


def test_shell_helpers_preserve_arguments(tmp_path):
    payload = 'git; echo unexpected > marker'
    script = """
        source "$1"
        if validate_installation "$2"; then exit 1; fi
        safe_execute "print one argument" printf '%s' "$2"
    """
    result = subprocess.run(
        ['bash', '-c', script, 'test', str(ROOT / 'scripts/error_handler.sh'), payload],
        cwd=tmp_path, text=True, capture_output=True, check=True)
    assert payload in result.stdout
    assert not (tmp_path / 'marker').exists()


def test_notification_arguments_are_data():
    from plugins.notification_plugin import NotificationPlugin
    plugin = NotificationPlugin(EventBus())
    plugin.system = 'Darwin'
    message = 'package "quoted"'
    with patch('subprocess.run') as run:
        plugin._send_notification('Title', message)
        argv = run.call_args.args[0]
        assert argv[-1] == message
        assert message not in argv[2]


def test_dashboard_propagates_manager_exit():
    from src.dashboard.server import DashboardHandler
    handler = object.__new__(DashboardHandler)
    with patch('subprocess.Popen') as run:
        run.return_value.communicate.return_value = ('failure', '')
        run.return_value.returncode = 1
        result = handler.change_package('install', 'git')
        assert not result['success'] and result['error'] == 'failure'
        assert run.call_args.args[0][-2:] == ['--', 'git']
