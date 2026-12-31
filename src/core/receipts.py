"""Local ownership records for the last confirmed, mutating profile apply."""
import os
from pathlib import Path
import platform
import shlex
import subprocess
import uuid

from .profiles import CATALOG, MANAGERS, InventoryError, identifier, inventory, query, winget_version


def start_receipt(doc):
    manager = doc['manager']
    installed, _, _ = inventory(manager, updates=False)
    return {'run': uuid.uuid4().hex, 'manager': manager,
            'before': [app for app in CATALOG if identifier(app, manager) in installed],
            'installed': {}}


def identity(app, manager):
    """Never infer ownership from a name in PATH."""
    name = identifier(app, manager)
    if manager == 'apt':
        version = query('dpkg-query', '-W', '-f=${Version}', name).strip()
        files = Path('/var/lib/dpkg/info') / (name + '.list')
        return [name, version, files.stat().st_mtime_ns if files.exists() else None]
    if manager == 'brew':
        kind = '--cask' if 'cask' in CATALOG[app] else '--formula'
        value = query('brew', 'list', kind, '--versions', name).strip().split()
        if len(value) == 2 and value[0] == name:
            return [name, value[1]]
    if manager == 'winget':
        version = winget_version(name)
        if version is not None:
            return [name, version]
    raise InventoryError(f'Cannot confirm a unique installed version of {app}')


def check_absent(row, receipt):
    """False means a prior step satisfied this install without giving us ownership."""
    manager = receipt['manager']
    name = row['package']
    if row['action'] == 'install' and row['id'] in receipt['before']:
        raise InventoryError(f"{row['id']} was already present. Review a new plan.")
    if manager == 'winget':
        present = winget_version(name) is not None
    else:
        installed, held, _ = inventory(manager, updates=False)
        if name in held:
            raise InventoryError(f"{row['id']} is held. Review a new plan.")
        present = name in installed
    if row['action'] == 'upgrade':
        if not present:
            raise InventoryError(f"{row['id']} is no longer installed. Review a new plan.")
        return True
    return not present


def removal(app, receipt):
    manager = MANAGERS.get(platform.system())
    if (not manager or receipt['manager'] != manager or app not in CATALOG
            or app in receipt['before'] or app not in receipt['installed']):
        raise ValueError(f'Refusing {app}. No new install by the last apply on this system.')
    name = identifier(app, manager)
    if manager != 'winget':
        installed, held, _ = inventory(manager, updates=False)
        if name not in installed or name in held:
            raise ValueError(f'Refusing {app}. The package is held or absent.')
    if identity(app, manager) != receipt['installed'][app]:
        raise ValueError(f'Refusing {app}. The package has changed.')
    if manager == 'apt':
        # dpkg refuses dependency breakage instead of removing dependents.
        return ([] if os.geteuid() == 0 else ['sudo']) + ['dpkg', '--remove', name]
    if manager == 'brew':
        return ['brew', 'uninstall', '--cask' if 'cask' in CATALOG[app] else '--formula', name]
    cmd = ['winget', 'uninstall', '--id', name, '--exact', '--source', 'winget',
           '--disable-interactivity']
    version = receipt['installed'][app][1]
    if version != 'Unknown':
        cmd.extend(['--version', version])
    return cmd


def undo(receipt, requested, save):
    apps = list(dict.fromkeys(requested)) or list(reversed(receipt['installed']))
    if not apps:
        raise ValueError('No new packages remain from the last apply.')
    # Check the entire selection before prompting, then recheck immediately before each removal.
    commands = {app: removal(app, receipt) for app in apps}
    for cmd in commands.values():
        if cmd[0] == 'winget' and '--version' not in cmd:
            print('WinGet reports Unknown. Only the exact package ID can be checked.')
        print(shlex.join(cmd))
    if input('Remove only these new installs? [y/N] ').strip().lower() not in ('yes', 'y'):
        print('Cancelled. Nothing was removed.')
        return 1
    for app, cmd in commands.items():
        if removal(app, receipt) != cmd:
            raise ValueError('Removal plan changed')
        result = subprocess.run(cmd, env={**os.environ, 'HOMEBREW_NO_AUTOREMOVE': '1',
                                          'HOMEBREW_NO_AUTO_UPDATE': '1'})
        manager = receipt['manager']
        name = identifier(app, manager)
        present = (winget_version(name) is not None if manager == 'winget'
                   else name in inventory(manager, updates=False)[0])
        if result.returncode or present:
            raise InventoryError(f'Could not verify removal of {app}. Stopping.')
        del receipt['installed'][app]
        receipt['undone'] = True
        save(receipt)
        print(f'Removed {app}')
    return 0
