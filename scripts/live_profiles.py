"""Hosted-runner proof. Never import this test harness from Koala itself."""
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

SYSTEMS = {'linux': 'apt', 'darwin': 'brew', 'win32': 'winget'}
MANAGER = SYSTEMS[sys.platform]
CLI = [sys.executable, '-S', 'koala']


def read(*args):
    return json.loads(subprocess.check_output([*CLI, *args]))


def exercise_cli():
    """Record every mutation and inject a manager error only in this child."""
    original = subprocess.run
    calls = []

    def observe(argv, *args, **kwargs):
        if 'install' in argv or 'upgrade' in argv:
            calls.append(argv)
            if sys.argv[0] == 'koala' and fail and len(calls) == 2:
                # A real CLI parse error, with no possibility of a partial install.
                argv = [*argv, '--koala-deliberately-invalid-option']
        return original(argv, *args, **kwargs)

    fail = sys.argv[2] == 'fail'
    trace = Path(sys.argv[3])
    sys.argv = ['koala', 'apply', *sys.argv[4:]]
    try:
        with patch('subprocess.run', observe):
            runpy.run_path('koala', run_name='__main__')
    finally:
        trace.write_text(json.dumps(calls))


def apply(path, expected, mode='normal'):
    trace = path.with_suffix('.calls')
    trace.unlink(missing_ok=True)
    args = [sys.executable, '-S', __file__, 'child', mode, str(trace), str(path)]
    if mode == 'resume':
        args.append('--resume')
    result = subprocess.run(args, input=b'yes\n', capture_output=True, timeout=420)
    if result.returncode != (1 if mode == 'fail' else 0):
        # Avoid dumping raw manager output, which can include home directories.
        for line in (result.stderr + result.stdout).decode(errors='replace').splitlines():
            if line.startswith(('Error:', 'Stopped.', 'cannot-do', 'No applicable', 'No package')):
                print(line[:200])
        raise RuntimeError(f'{mode} returned {result.returncode}')
    assert json.loads(trace.read_text()) == expected, 'Unexpected manager commands'
    assert result.stdout.count(b'[y/N]') == int(bool(expected))
    print(mode, 'verified', len(expected), 'commands:', expected)


def live():
    with TemporaryDirectory() as tmp:
        path = Path(tmp) / 'tiny.json'
        choices = ['hexyl', 'hyperfine', 'fd', 'bat', 'ripgrep', 'jq']
        if MANAGER == 'brew':
            # Intel bottles avoid building Rust from source on hosted macOS.
            choices = ['hexyl', 'duf', 'sd', 'tree']
        path.write_text(json.dumps({'packages': choices}))
        rows = read('plan', path, '--json')['steps']
        print('Candidates:', [(r['id'], r['action'], r['reason']) for r in rows])
        fresh = [r for r in rows if r['action'] == 'install']
        assert len(fresh) >= 3, 'Need three absent tools'
        first, second, third = fresh[:3]
        before = set(read('capture')['packages'])
        path.write_text(json.dumps({'packages': [first['id']]}))
        apply(path, [first['argv']])
        once = read('capture')
        assert set(once['packages']) == before | {first['id']}
        assert read('plan', path, '--json')['steps'][0]['action'] == 'skip'
        apply(path, [])
        assert read('capture') == once
        print('Second apply issued no mutations and capture stayed identical')
        path.write_text(json.dumps({'packages': [second['id'], third['id']]}))
        apply(path, [second['argv'], third['argv']], 'fail')
        assert set(read('capture')['packages']) == set(once['packages']) | {second['id']}
        apply(path, [third['argv']], 'resume')
        assert all(r['action'] == 'skip' for r in read('plan', path, '--json')['steps'])
        result = read('capture')
        assert set(result['packages']) == before | {r['id'] for r in fresh[:3]}
        catalog = json.loads(Path('profiles/catalog.json').read_bytes())['packages']
        assert set(result) == {'version', 'packages'} and set(result['packages']) <= catalog.keys()
        Path(f'{MANAGER}.json').write_text(json.dumps(result))
        print(f'Confirmed failure, resume and capture on {MANAGER}')

        # The first tool was present before the second apply and must survive.
        rejected = subprocess.run([*CLI, 'undo', first['id']], input=b'yes\n', capture_output=True)
        assert rejected.returncode == 1 and b'Refusing' in rejected.stderr
        declined = subprocess.run([*CLI, 'undo'], input=b'n\n', capture_output=True)
        assert declined.returncode == 1 and b'[y/N]' in declined.stdout
        assert read('capture') == result
        undone = subprocess.run([*CLI, 'undo'], input=b'yes\n', capture_output=True, timeout=180)
        assert undone.returncode == 0, 'Confirmed undo failed'
        assert read('capture') == once, 'Undo changed the original inventory'
        print('Undo refused the earlier tool, respected cancellation and restored the previous capture')


def cross():
    for other in sorted(set(SYSTEMS.values()) - {MANAGER}):
        path = Path('captures') / (other + '.json')
        doc = read('plan', path, '--json')
        assert doc['manager'] == MANAGER
        assert doc['profile'] == json.loads(path.read_bytes())
        assert doc['steps'] and any(row['action'] != 'cannot-do' for row in doc['steps'])
        delta = read('diff', Path('captures') / (MANAGER + '.json'), path)
        current = json.loads((Path('captures') / (MANAGER + '.json')).read_bytes())
        assert delta['packages'] == [r['id'] for r in doc['steps']
                                     if r['id'] not in current['packages'] and r['action'] != 'cannot-do']
        print(f'{other} -> {MANAGER}:', [(row['id'], row['action']) for row in doc['steps']])
        Path(f'{other}-to-{MANAGER}.json').write_text(json.dumps(doc, indent=2))


if __name__ == '__main__':
    if os.getenv('GITHUB_ACTIONS') != 'true' or os.getenv('RUNNER_ENVIRONMENT') != 'github-hosted':
        sys.exit('This installs software. Run only in a disposable GitHub-hosted job.')
    {'child': exercise_cli, 'live': live, 'cross': cross}[sys.argv[1]]()
