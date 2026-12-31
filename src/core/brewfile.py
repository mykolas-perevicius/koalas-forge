"""Read literal Brew Bundle entries as data. Never evaluate Ruby."""
from pathlib import Path
import re

from .profiles import CATALOG, profile


LITERAL = re.compile(
    r"""(brew|cask)\s+(["'])([A-Za-z0-9][A-Za-z0-9@+._/-]*)\2\s*(?:#.*)?"""
)


def is_brewfile(path):
    name = Path(path).name.lower()
    return name == 'brewfile' or name.startswith('brewfile.') or name.endswith('.brewfile')


def parse(path):
    path = Path(path)
    if not path.is_file() or path.stat().st_size > 262144:
        raise ValueError('Choose a Brewfile under 256 KiB')
    lookup = {(kind, names[kind]): app for app, names in CATALOG.items()
              for kind in ('brew', 'cask') if kind in names}
    packages, warnings = [], []
    for number, raw in enumerate(path.read_text(encoding='utf-8-sig').splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith('#'):
            continue
        match = LITERAL.fullmatch(line)
        if match:
            kind, _, name = match.groups()
            prefix = 'homebrew/core/' if kind == 'brew' else 'homebrew/cask/'
            app = lookup.get((kind, name.removeprefix(prefix)))
            if app:
                if app not in packages:
                    packages.append(app)
                continue
            reason = f'no portable match for {kind} {name}'
        else:
            # Don't echo arbitrary Ruby, tap credentials or local paths.
            directive = re.match(r'[a-z_]+', line)
            label = directive[0] if directive and directive[0] in (
                'brew', 'cask', 'tap', 'mas', 'vscode', 'go', 'cargo', 'whalebrew'
            ) else 'Ruby'
            reason = f'unsupported {label} statement or options'
        warnings.append(f'Line {number} skipped: {reason}')
    return profile({'packages': packages}), warnings
