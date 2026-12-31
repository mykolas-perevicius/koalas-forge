"""Portable, allowlisted profile IDs. Inventory never supplies executable names."""
import json
import os
from pathlib import Path
import platform
import re
import shlex
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[2] / 'profiles'
CATALOG = json.loads((ROOT / 'catalog.json').read_bytes())['packages']
READY = ('web-developer', 'python-and-data', 'video-and-streaming', 'family-laptop')
MANAGERS = {'Darwin': 'brew', 'Linux': 'apt', 'Windows': 'winget'}


def profile(data):
    if (not isinstance(data, dict) or data.get('version', 1) != 1
            or set(data) - {'version', 'packages'} or not isinstance(data.get('packages'), list)):
        raise ValueError('Expected a version 1 profile with a packages list')
    ids = data['packages']
    if len(ids) > 256 or any(not isinstance(name, str) or not re.fullmatch(
            r'[a-z0-9][a-z0-9@.+_-]{0,79}', name) for name in ids):
        raise ValueError('Expected up to 256 portable app IDs')
    return {'version': 1, 'packages': list(dict.fromkeys(ids))}


def read_document(name):
    # Shareable selections are platform-bound IDs, never commands or paths.
    manager, separator, ids = str(name).partition(':')
    if separator and manager in MANAGERS.values():
        if manager != MANAGERS.get(platform.system()):
            raise ValueError('Choose the command for this operating system')
        names = ids.split(',')
        if (len(names) > len(CATALOG) or len(names) != len(set(names))
                or any(app not in CATALOG for app in names)):
            raise ValueError('Invalid app selection')
        return profile({'packages': names})
    path = ROOT / (name + '.json') if name in READY else Path(name)
    if not path.is_file() or path.stat().st_size > 262144:
        raise ValueError('Choose a ready profile or a JSON file under 256 KiB')
    return json.loads(path.read_bytes())


def identifier(app, manager):
    mapping = CATALOG.get(app, {})
    return mapping.get(manager) or (mapping.get('cask') if manager == 'brew' else None)


class InventoryError(Exception):
    pass


def query(*argv, empty_code=None):
    try:
        result = subprocess.run(argv, capture_output=True, encoding='utf-8', errors='replace',
                                timeout=60, stdin=subprocess.DEVNULL,
                                env={**os.environ, 'LC_ALL': 'C', 'HOMEBREW_NO_AUTO_UPDATE': '1'})
    except (OSError, subprocess.TimeoutExpired):
        raise InventoryError(f'Could not run {argv[0]}') from None
    if result.returncode == empty_code:
        return None
    if result.returncode:
        raise InventoryError(f'{argv[0]} inventory failed (exit {result.returncode})')
    return result.stdout


def winget_version(name):
    """Verify one catalog ID independently of the width of the bulk listing."""
    text = query('winget', 'list', '--exact', '--id', name, '--source', 'winget',
                 '--disable-interactivity', empty_code=0x8A150014)
    if text is None:
        return None
    # Unknown is a valid WinGet version field. Never pass it as --version.
    matches = re.findall(r'[ \t]+' + re.escape(name) + r'[ \t]+(Unknown|[0-9][\w.+~-]*)(?=\s|$)',
                         text, flags=re.IGNORECASE)
    if len(matches) != 1:
        raise InventoryError(f'Cannot verify a unique WinGet entry for {name}')
    return matches[0] if matches[0].lower() != 'unknown' else 'Unknown'


def winget_ids(upgrades=False):
    args = ['winget', 'list', '--source', 'winget', '--disable-interactivity']
    if upgrades:
        args.append('--upgrade-available')
    # APPINSTALLER_CLI_ERROR_NO_APPLICATIONS_FOUND is a normal empty result.
    text = query(*args, empty_code=0x8A150014)
    if text is None:
        return set()
    table = re.split(r'(?m)^-{5,}\s*$', text, maxsplit=1)
    if len(table) != 2:
        raise InventoryError('Unrecognized winget list output')
    # Ignore localized headings, progress banners and display names. Require
    # an exact ID between the display name and version, never a substring.
    found = {item['winget'] for item in CATALOG.values()
            if re.search(r'(?m)^.+?[ \t]+' + re.escape(item['winget']) + r'[ \t]+\S+', table[1])}

    # Resolve shortened display IDs through an exact query before reporting
    # them as absent. Only trusted catalog IDs become command arguments.
    if '…' in table[1] or '...' in table[1]:
        for mapping in CATALOG.values():
            name = mapping['winget']
            if name not in found and any(name.casefold().startswith(prefix.casefold())
                    for prefix in re.findall(r'[ \t]([\w.-]+?)(?:…|\.\.\.)[ \t]', table[1])):
                if winget_version(name) is not None:
                    found.add(name)
    return found


def inventory(manager, *, updates=True):
    """Return installed IDs, held IDs and outdated IDs using read-only probes."""
    if manager == 'apt':
        rows = query('dpkg-query', '-W', '-f=${Package}\\t${db:Status-Abbrev}\\n')
        pairs = [line.split() for line in rows.splitlines()]
        installed = {p[0] for p in pairs if len(p) == 2 and p[1] in ('ii', 'hi')}
        held = {p[0] for p in pairs if len(p) == 2 and p[1] == 'hi'}
        return installed, held, set()
    if manager == 'brew':
        installed = set()
        for kind in ('brew', 'cask'):
            flag = '--formula' if kind == 'brew' else '--cask'
            names = set(query('brew', 'list', flag, '-1').splitlines())
            installed.update(item[kind] for item in CATALOG.values() if item.get(kind) in names)
        held = set(query('brew', 'list', '--pinned').splitlines())
        outdated = set()
        if updates:
            try:
                data = json.loads(query('brew', 'outdated', '--json=v2'))
                held.update(pkg['name'] for pkg in data['formulae'] if pkg.get('pinned'))
                outdated = {pkg['name'] for key in ('formulae', 'casks') for pkg in data[key]}
            except (ValueError, TypeError, KeyError):
                raise InventoryError('Unrecognized Homebrew outdated output') from None
        return installed, held, outdated
    if manager == 'winget':
        installed = winget_ids()
        outdated = winget_ids(True) if updates and installed else set()
        return installed, set(), outdated
    raise InventoryError('Unsupported operating system')


def capture():
    manager = MANAGERS.get(platform.system())
    installed, _, _ = inventory(manager, updates=False)
    # Emit only keys from the reviewed catalog. Never copy free text, manager
    # output, environment, filesystem locations, versions or profile metadata.
    return profile({'packages': sorted(app for app in CATALOG if identifier(app, manager) in installed)})


def apt_policies(ids):
    names = [identifier(app, 'apt') for app in ids if app in CATALOG]
    if not names:
        return {}
    text = query('apt-cache', 'policy', *names)
    parts = re.split(r'(?m)^([a-z0-9.+-]+)(?::[a-z0-9-]+)?:[ \t]*$', text)
    return dict(zip(parts[1::2], parts[2::2]))


def apt_step(name, present, policy):
    candidate = re.search(r'^\s*Candidate:\s*(\S+)', policy, re.M)
    if not candidate or candidate[1] == '(none)':
        return ('skip', [], 'Already installed, no candidate') if present else (
            'cannot-do', [], 'No APT candidate in local indexes')
    version = candidate[1]
    if not re.fullmatch(r'[0-9][A-Za-z0-9.+:~-]*', version):
        raise InventoryError('Invalid APT candidate')
    if present:
        current = re.search(r'^\s*Installed:\s*(\S+)', policy, re.M)
        if not current or current[1] == '(none)':
            raise InventoryError('APT and dpkg disagree')
        if current[1] == version:
            return 'skip', [], 'Already at candidate'
        # dpkg understands epochs and Debian revision ordering.
        if query('dpkg', '--compare-versions', current[1], 'lt', version, empty_code=1) is None:
            return 'skip', [], 'Newer than candidate'
    prefix = [] if os.geteuid() == 0 else ['sudo']
    if prefix and not shutil.which('sudo'):
        return 'cannot-do', [], 'sudo unavailable'
    argv = prefix + ['apt-get', 'install', '-y', '--no-remove', '--no-install-recommends']
    argv += ['--only-upgrade'] if present else ['--no-upgrade']
    return 'upgrade' if present else 'install', argv + [f'{name}={version}'], ''


def step(app, manager, name, state, policies):
    installed, held, outdated = state
    if name in held:
        return 'skip', [], 'Held by package manager'
    if manager == 'apt':
        return apt_step(name, name in installed, policies.get(name, ''))
    if name in installed and name not in outdated:
        return 'skip', [], 'No upgrade reported'
    action = 'upgrade' if name in installed else 'install'
    if manager == 'brew':
        kind = '--cask' if 'cask' in CATALOG[app] else '--formula'
        return action, ['brew', action, kind, name], ''
    argv = ['winget', action, '--id', name, '--exact', '--source', 'winget',
            '--disable-interactivity']
    if action == 'install':
        argv.append('--no-upgrade')
    return action, argv, ''


def plan(data):
    source = profile(data)
    manager = MANAGERS.get(platform.system(), 'unsupported')
    error = None
    try:
        state = inventory(manager)
        policies = apt_policies(source['packages']) if manager == 'apt' else {}
        tool = 'apt-get' if manager == 'apt' else manager
        if not shutil.which(tool):
            error = f'{tool} unavailable'
    except InventoryError as exc:
        error = str(exc)
    rows = []
    for app in source['packages']:
        name = identifier(app, manager)
        if not name or error:
            action, argv, reason = 'cannot-do', [], error or 'No catalog mapping'
        else:
            try:
                action, argv, reason = step(app, manager, name, state, policies)
            except InventoryError as exc:
                action, argv, reason = 'cannot-do', [], str(exc)
        rows.append({'id': app, 'package': name, 'action': action, 'argv': argv,
                     'command': shlex.join(argv) if argv else None, 'reason': reason})
    return {'version': 1, 'manager': manager, 'profile': source, 'steps': rows}


def render(document):
    lines = [f"Package manager: {document['manager']}"]
    for row in document['steps']:
        detail = row['command'] or f"No command ({row['reason']})"
        lines.append(f"{row['action']:<10} {row['id']:<16} {detail}")
    if not document['steps']:
        lines.append('Empty profile')
    return '\n'.join(lines)
