"""Read-only CLI smoke test for CI. Keep the runner inventory out of logs."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


def koala(*args):
    return subprocess.run([sys.executable, '-S', 'koala', *args], check=True,
                          stdout=subprocess.PIPE, timeout=180).stdout


with TemporaryDirectory() as directory:
    saved = Path(directory) / 'captured.json'
    preview = json.loads(koala('plan', 'web-developer', '--json'))
    assert len(preview['steps']) == len(preview['profile']['packages']) > 0
    koala('capture', str(saved))
    captured = json.loads(saved.read_bytes())
    assert set(captured) == {'version', 'packages'}
    replay = json.loads(koala('plan', str(saved), '--json'))
    assert replay['profile'] == captured
    assert all(row['action'] != 'install' for row in replay['steps'])
    print('Profile round trip passed on', preview['manager'])
