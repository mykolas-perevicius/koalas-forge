"""Check the portable catalog against downloaded official snapshots, offline."""
import json
import lzma
from pathlib import Path
import sqlite3
import sys
import zipfile


def verify(directory):
    catalog = json.loads((Path(__file__).resolve().parents[1] / 'profiles/catalog.json').read_text())
    with lzma.open(directory / 'Packages.xz', 'rt') as index:
        apt = {line.split()[1] for line in index if line.startswith('Package: ')}
    with zipfile.ZipFile(directory / 'source.msix') as index, sqlite3.connect(':memory:') as db:
        db.deserialize(index.read('Public/index.db'))
        winget = {row[0] for row in db.execute('SELECT id FROM ids')}
    indexes = {'apt': apt, 'winget': winget}
    for kind, filename, field in [('brew', 'formula.json', 'name'), ('cask', 'cask.json', 'token')]:
        indexes[kind] = {entry[field] for entry in json.loads((directory / filename).read_bytes())
                         if not entry['disabled']}
    failed = []
    for app, mapping in catalog['packages'].items():
        for kind, name in mapping.items():
            if name not in indexes[kind]:
                failed.append(f'{app} / {kind} / {name}')
    if failed:
        raise SystemExit('Missing or disabled packages\n' + '\n'.join(failed))
    print(f"Verified {len(catalog['packages'])} portable app mappings")


if __name__ == '__main__':
    verify(Path(sys.argv[1]))
