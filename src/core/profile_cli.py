"""CLI and resumable execution for the portable profile planner."""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile

from . import brewfile, diagnostics, receipts
from .profiles import (InventoryError, READY, capture, inventory, plan, profile,
                       query, read_document, render, winget_ids)


def add_commands(commands):
    doctor = commands.add_parser('doctor', help='Read-only app and PATH diagnostics')
    doctor.add_argument('profile', nargs='?', help='Limit checks to a profile')
    diff = commands.add_parser('diff', help='Add missing apps to the first computer')
    diff.add_argument('current')
    diff.add_argument('desired')
    diff.add_argument('--target', choices=diagnostics.TARGETS, help='Destination OS (default: this OS)')
    diff.add_argument('-o', '--output', default='-', help='New profile file or - for stdout')
    undo = commands.add_parser('undo', help='Remove only newly installed apps from the last apply')
    undo.add_argument('packages', nargs='*', help='Optional subset of portable IDs')
    options = 'Ready profiles: ' + ', '.join(READY)
    preview = commands.add_parser('plan', help='Preview a profile', description=options)
    preview.add_argument('profile', help='Ready name, JSON profile or Brewfile')
    bundle = commands.add_parser('brewfile', help='Preview a Brewfile without installing')
    bundle.add_argument('profile', metavar='FILE')
    bundle.add_argument('--json', action='store_true', help='Emit a reviewable plan')
    preview.add_argument('--json', action='store_true', help='Emit a reviewable plan')
    apply = commands.add_parser('apply', help='Run a reviewed plan', description=options)
    apply.add_argument('profile', help='Ready name, JSON profile or saved JSON plan')
    apply.add_argument('--resume', action='store_true', help='Continue an interrupted run')
    save = commands.add_parser('capture', help='Write a portable JSON profile')
    save.add_argument('output', nargs='?', default='-', help='New file or - for stdout')


def write_atomic(path, data):
    with tempfile.NamedTemporaryFile('w', dir=path.parent, delete=False) as temp:
        json.dump(data, temp)
    os.replace(temp.name, path)


@contextmanager
def exclusive(directory):
    """Release the machine-local lock even if the applying process is killed."""
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    with (directory / 'apply.lock').open('a+b') as lock:
        try:
            if os.name == 'nt':
                import msvcrt
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise ValueError('Another apply is in progress') from None
        yield


def execute(row, manager):
    env = {**os.environ, 'HOMEBREW_NO_AUTO_UPDATE': '1',
           'HOMEBREW_NO_INSTALL_CLEANUP': '1', 'HOMEBREW_NO_AUTOREMOVE': '1',
           'HOMEBREW_NO_INSTALL_UPGRADE': '1', 'HOMEBREW_NO_INSTALLED_DEPENDENTS_CHECK': '1'}
    # No shell, no rollback command and no implicit retry.
    result = subprocess.run(row['argv'], env=env)
    if result.returncode:
        raise InventoryError(f"{row['id']} failed (exit {result.returncode})")
    if manager == 'winget':
        confirmed = receipts.identity(row['id'], manager)
        if row['action'] == 'upgrade' and row['package'] in winget_ids(True):
            raise InventoryError(f"Could not verify {row['id']}")
        return confirmed
    installed, _, outdated = inventory(manager, updates=row['action'] == 'upgrade')
    if row['package'] not in installed or row['package'] in outdated:
        raise InventoryError(f"Could not verify {row['id']}")
    if manager == 'apt':
        actual = query('dpkg-query', '-W', '-f=${Version}', row['package']).strip()
        if actual != row['argv'][-1].split('=', 1)[1]:
            raise InventoryError(f"Unexpected version for {row['id']}")


def apply_document(document, resume=False):
    saved = 'steps' in document if isinstance(document, dict) else False
    source = profile(document['profile'] if saved and 'profile' in document else document)
    key = hashlib.sha256(json.dumps(source, sort_keys=True).encode()).hexdigest()
    directory = Path.home() / '.koalas-forge' / 'apply'
    checkpoint = directory / (key + '.json')
    last = directory / 'last.json'
    with exclusive(directory):
        current = plan(source)
        if resume:
            if not checkpoint.exists():
                raise ValueError('No unfinished run for this profile')
            progress = json.loads(checkpoint.read_bytes())
            original = progress['plan']
            receipt = json.loads(last.read_bytes())
            if receipt.get('undone') or progress.get('run') != receipt['run']:
                raise ValueError('This run was undone or superseded. Review a fresh plan.')
            if saved and original != document:
                raise ValueError('Saved plan does not match the interrupted run')
        else:
            if saved and current != document:
                raise ValueError('Plan changed or was edited. Run plan again.')
            original = current
            progress = {'plan': original, 'done': []}

        # Even on resume, execute only freshly generated argv. Never treat a
        # profile, saved plan or checkpoint as executable input.
        if original['profile'] != source or original['manager'] != current['manager']:
            raise ValueError('Profile or manager changed')
        pending = []
        for before, now in zip(original['steps'], current['steps'], strict=True):
            if before['id'] != now['id']:
                raise ValueError('Profile order changed')
            if before['action'] not in ('install', 'upgrade') or before['id'] in progress['done']:
                continue
            if now['action'] == 'skip' and now['reason'] != 'Held by package manager':
                continue
            if now != before:
                raise ValueError(f"Plan changed for {now['id']}. Review a fresh plan.")
            pending.append(now)

        blocked = any(row['action'] == 'cannot-do' for row in original['steps'])
        print(render(original if not resume else {**current, 'steps': pending}))
        if blocked:
            print('Some apps cannot be set up. They will be left alone.', file=sys.stderr)
        if pending:
            answer = input(f'Run these {len(pending)} command(s)? [y/N] ')
            if answer.strip().lower() not in ('y', 'yes'):
                print('Cancelled. No commands ran.', file=sys.stderr)
                return 1
            if not resume:
                receipt = receipts.start_receipt(current)
                progress['run'] = receipt['run']
                write_atomic(last, receipt)
            write_atomic(checkpoint, progress)
            for row in pending:
                try:
                    if receipts.check_absent(row, receipt):
                        print(row['command'], flush=True)
                        verified = execute(row, current['manager'])
                        if row['action'] == 'install':
                            app = row['id']
                            receipt['installed'][app] = verified or receipts.identity(app, current['manager'])
                            write_atomic(last, receipt)
                    else:
                        print(f"{row['id']} became available during this run. Skipping without claiming it.")
                except (InventoryError, OSError, KeyboardInterrupt):
                    print('Stopped. Use apply with the same input and --resume.', file=sys.stderr)
                    raise
                progress['done'].append(row['id'])
                write_atomic(checkpoint, progress)
        if resume or pending:
            checkpoint.unlink(missing_ok=True)
        return 1 if blocked else 0


def run(args):
    try:
        if args.command == 'doctor':
            print(diagnostics.doctor(read_document(args.profile) if args.profile else None))
            return 0
        if args.command == 'undo':
            directory = Path.home() / '.koalas-forge' / 'apply'
            last = directory / 'last.json'
            with exclusive(directory):
                if not last.is_file():
                    raise ValueError('No recorded apply to undo.')
                return receipts.undo(json.loads(last.read_bytes()), args.packages,
                                     lambda data: write_atomic(last, data))
        if args.command in ('capture', 'diff'):
            if args.command == 'capture':
                result = capture()
            else:
                result, rejected = diagnostics.diff(read_document(args.current),
                                                    read_document(args.desired), args.target)
                for app, reason in rejected.items():
                    print(f'No match for {app}: {reason}', file=sys.stderr)
            text = json.dumps(result, indent=2)
            if args.output == '-':
                print(text)
            else:
                with Path(args.output).open('x', encoding='utf-8') as out:
                    print(text, file=out)
        elif args.command in ('plan', 'brewfile'):
            if args.command == 'brewfile' or brewfile.is_brewfile(args.profile):
                source, warnings = brewfile.parse(args.profile)
                for warning in warnings:
                    print(warning, file=sys.stderr)
            else:
                source = read_document(args.profile)
            result = plan(source)
            print(json.dumps(result, indent=2) if args.json else render(result))
        else:
            signal.signal(signal.SIGINT, signal.default_int_handler)
            signal.signal(signal.SIGTERM, signal.default_int_handler)
            return apply_document(read_document(args.profile), args.resume)
        return 0
    except KeyboardInterrupt:
        print('Interrupted.', file=sys.stderr)
        return 130
    except EOFError:
        print('Confirmation required. No commands ran.', file=sys.stderr)
        return 1
    except (InventoryError, ValueError, OSError, KeyError, TypeError) as exc:
        print(f'Error: {exc}', file=sys.stderr)
        return 1
