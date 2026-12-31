"""Read-only diagnostics and additive comparisons of portable app IDs."""
import os
from pathlib import Path
import platform
import shlex
import shutil

from .profiles import CATALOG, MANAGERS, identifier, plan, profile

TARGETS = {'linux': 'apt', 'macos': 'brew', 'windows': 'winget'}
# Only check tools that are expected to have a command-line entry point.
TOOLS = {
    'git': 'git', 'node': 'node', 'jq': 'jq', 'ripgrep': 'rg', 'python': 'python3',
    'sqlite': 'sqlite3', 'ffmpeg': 'ffmpeg', 'hexyl': 'hexyl', 'hyperfine': 'hyperfine',
    'duf': 'duf', 'sd': 'sd', 'fd': 'fd', 'tree': 'tree', 'neovim': 'nvim', 'gh': 'gh', 'go': 'go', 'bat': 'bat',
}


def binaries(command):
    """Enumerate distinct executables in search order, ignoring symlink duplicates."""
    matches = {}
    for directory in os.get_exec_path():
        found = shutil.which(command, path=directory)
        if found:
            matches.setdefault(Path(found).resolve(), Path(found).absolute())
    return list(matches.values())


def prefer(directory):
    if os.name == 'nt':
        escaped = str(directory).replace("'", "''")
        return f"$env:Path = '{escaped};' + $env:Path"
    return f'export PATH={shlex.quote(str(directory))}:"$PATH"'


def doctor(source=None):
    doc = plan(source if source is not None else {'packages': list(CATALOG)})
    lines = [f"Checking {doc['manager']} and the command search path. No changes will be made."]
    names = TOOLS.copy()
    if doc['manager'] == 'apt':
        names.update(fd='fdfind', bat='batcat')
    elif doc['manager'] == 'winget':
        names.update(python='python')
    for row in doc['steps']:
        app = row['id']
        action = row['action']
        command = names.get(app)
        hits = binaries(command) if command else []
        if action in ('install', 'upgrade'):
            status = 'Missing from the package manager' if action == 'install' else 'Outdated'
            lines.append(f"{app} — {status}. Suggested command: {row['command']}")
            if hits and action == 'install':
                lines.append(f"  {hits[0]} already provides {command}. Check before installing another copy.")
        elif action == 'cannot-do':
            tip = 'No automatic fix available.'
            if 'No APT candidate' in row['reason']:
                tip = 'Refresh package lists with sudo apt-get update, then check again.'
            lines.append(f"{app} — Cannot check or install. {row['reason']}. {tip}")
        elif command and not hits:
            lines.append(f"{app} — Installed, but {command} is missing from PATH. "
                         f"Locate it with {location_command(doc['manager'], row['package'])}.")
        else:
            lines.append(f"{app} — {row['reason']}.")
        for later in hits[1:]:
            lines.append(f"  Shadowed: {hits[0]} runs before {later}. "
                         f"To prefer the latter in this session, run {prefer(later.parent)}")
    return '\n'.join(lines)


def location_command(manager, name):
    if manager == 'apt':
        return f'dpkg-query -L {name}'
    if manager == 'brew':
        return f'brew list {name}'
    return f'winget list --exact --id {name}'


def diff(current, desired, target=None):
    """Shortest additive profile for membership-only captures, in desired order."""
    have = set(profile(current)['packages'])
    missing = [app for app in profile(desired)['packages'] if app not in have]
    native = MANAGERS.get(platform.system())
    manager = TARGETS[target] if target else native
    rejected = {app: 'No package mapping' for app in missing if not identifier(app, manager)}
    if native and manager == native:
        for row in plan({'packages': missing})['steps']:
            if row['action'] == 'cannot-do':
                rejected[row['id']] = row['reason']
    return profile({'packages': [app for app in missing if app not in rejected]}), rejected
