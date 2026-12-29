"""Compare official indexes to a reviewed baseline. Report mode never edits the catalog."""
import argparse
from datetime import date
import json
import lzma
from pathlib import Path
import re
import sqlite3
import zipfile

ROOT = Path(__file__).resolve().parents[1] / 'profiles'
BASE = ROOT / 'versions.json'


def version_key(value):
    return [int(n) for n in re.findall(r'\d+', value)], value


def snapshot(directory):
    mappings = json.loads((ROOT / 'catalog.json').read_bytes())['packages']
    apt = {}
    with lzma.open(directory / 'Packages.xz', 'rt') as index:
        for line in index:
            if line.startswith('Package: '):
                name = line.split()[1]
            elif line.startswith('Version: '):
                apt[name] = line.split()[1]
    ids = {app['winget'] for app in mappings.values()}
    with zipfile.ZipFile(directory / 'source.msix') as index, sqlite3.connect(':memory:') as db:
        db.deserialize(index.read('Public/index.db'))
        db.execute('PRAGMA trusted_schema=OFF')
        winget = {}
        for key, version in db.execute('SELECT ids.id, versions.version FROM manifest '
                                       'JOIN ids ON ids.rowid=manifest.id '
                                       'JOIN versions ON versions.rowid=manifest.version'):
            if key in ids:
                winget[key] = max(winget.get(key, ''), version, key=version_key)
    indexes = {'apt': apt, 'winget': winget}
    for kind, filename, field in [('brew', 'formula.json', 'name'), ('cask', 'cask.json', 'token')]:
        indexes[kind] = {
            entry[field]: ('disabled' if entry['disabled'] else
                           entry['versions']['stable'] if kind == 'brew' else entry['version'])
            for entry in json.loads((directory / filename).read_bytes())
        }
    return {f'{app} / {kind} / {name}': indexes[kind].get(name, 'missing')
            for app, mapping in mappings.items() for kind, name in mapping.items()}


def report(before, after):
    changes = [f"{key}   {before.get(key, 'new')} -> {after.get(key, 'no longer mapped')}"
               for key in sorted(before.keys() | after.keys()) if before.get(key) != after.get(key)]
    return '\n'.join([f'Koala catalog check {date.today()}',
                      f'{len(after)} identifiers checked, {len(changes)} changes', *changes]) + '\n'


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('directory', type=Path)
    parser.add_argument('--report', type=Path)
    args = parser.parse_args()
    current = snapshot(args.directory)
    if args.report:
        args.report.write_text(report(json.loads(BASE.read_bytes()), current), encoding='utf-8')
    else:
        failed = [key for key, value in current.items() if value in ('missing', 'disabled')]
        if failed:
            raise SystemExit('Missing or disabled packages\n' + '\n'.join(failed))
        print(f'Verified {len(current)} identifiers')
