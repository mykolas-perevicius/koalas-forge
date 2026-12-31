"""Upgrade a real old hexyl on a fresh GitHub-hosted worker only."""
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile

CLI = [sys.executable, '-S', 'koala']


def install_old():
    if shutil.which('hexyl'):
        raise RuntimeError('Refusing to replace a pre-existing tool')
    if sys.platform == 'win32':
        subprocess.run(['winget', 'install', '--id', 'sharkdp.hexyl', '--exact', '--source',
                        'winget', '--version', '0.16.0', '--disable-interactivity'], check=True)
        return (0, 16, 0)

    with tempfile.TemporaryDirectory() as tmp:
        if sys.platform == 'darwin':
            assert platform.machine() == 'arm64', 'Apple Silicon required'
            # Official hexyl.rb at homebrew-core 97fa9c9, arm64_tahoe bottle.
            digest = 'c15731c7c84f60dfc4f741663937e78951f846bf5c31fe78c4a3baf5a2af934e'
            file = Path(tmp) / 'hexyl--0.16.0.arm64_tahoe.bottle.tar.gz'
            url = 'https://ghcr.io/v2/homebrew/core/hexyl/blobs/sha256:' + digest
            # Homebrew's public anonymous GHCR header, no account credentials.
            headers = ['-H', 'Authorization: Bearer QQ==']
            install = ['brew', 'install', '--formula', str(file)]
            expected = (0, 16, 0)
        else:
            digest = 'ac8c7a59025422b7fe901688adcd9639184ae24b0fac37bc330ad83c90076c3b'
            file = Path(tmp) / 'hexyl.deb'
            url = 'https://deb.debian.org/debian/pool/main/r/rust-hexyl/hexyl_0.8.0-2+b13_amd64.deb'
            headers = []
            install = ['sudo', 'dpkg', '--install', str(file)]
            expected = (0, 8, 0)
        subprocess.run(['curl', '-fsSL', '--retry', '3', *headers, url, '-o', file], check=True)
        if hashlib.sha256(file.read_bytes()).hexdigest() != digest:
            raise ValueError('Unexpected package checksum')
        subprocess.run(install, check=True)
        return expected


def version():
    if sys.platform == 'win32':
        roots = [Path(os.environ[key]) / 'WinGet' for key in ('LOCALAPPDATA', 'ProgramFiles')]
        roots.append(Path(os.environ['LOCALAPPDATA']) / 'Microsoft/WinGet')
        binaries = [exe for root in roots for exe in (root / 'Packages').glob('sharkdp.hexyl_*/**/hexyl.exe')]
        assert len(binaries) == 1, 'Expected one WinGet executable'
        exe = binaries[0]
    else:
        exe = 'hexyl'
    value = subprocess.check_output([exe, '--version'], text=True).strip()
    print(value)
    return tuple(map(int, re.fullmatch(r'hexyl (\d+\.\d+\.\d+)', value)[1].split('.')))


def main():
    if os.getenv('GITHUB_ACTIONS') != 'true' or os.getenv('RUNNER_ENVIRONMENT') != 'github-hosted':
        sys.exit('Requires a disposable GitHub-hosted runner')
    print(platform.system(), platform.machine())
    expected = install_old()
    before = version()
    assert before == expected
    with tempfile.TemporaryDirectory() as tmp:
        source, reviewed = Path(tmp) / 'profile.json', Path(tmp) / 'plan.json'
        source.write_text('{"packages":["hexyl"]}')
        args = [*CLI, 'plan', str(source), '--json']
        reviewed.write_bytes(subprocess.check_output(args))
        row, = json.loads(reviewed.read_bytes())['steps']
        print(row)
        assert row['action'] == 'upgrade'
        subprocess.run([*CLI, 'apply', reviewed], input=b'yes\n', check=True)
        assert version() > before
        assert json.loads(subprocess.check_output(args))['steps'][0]['action'] == 'skip'
        print('Verified a newer executable and a no-change plan.')


if __name__ == '__main__':
    main()
