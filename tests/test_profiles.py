"""Standard-library, offline tests. No access to native managers or user state."""
import copy
from argparse import Namespace
from src.core import diagnostics
import json
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from src.core import profile_cli as cli, profiles as p


class Profiles(unittest.TestCase):
    def setUp(self):
        home = tempfile.TemporaryDirectory()
        self.addCleanup(home.cleanup)
        self.home = Path(home.name)
        self.enterContext(patch.object(Path, 'home', return_value=self.home))
        self.enterContext(patch.object(os, 'geteuid', return_value=0, create=True))
        self.system = self.enterContext(patch.object(p.platform, 'system', return_value='Linux'))
        self.which = self.enterContext(patch.object(p.shutil, 'which', return_value='found'))
        self.process = self.enterContext(patch.object(subprocess, 'run', side_effect=self.fake))
        self.prompt = self.enterContext(patch('builtins.input', return_value='yes'))
        self.installed = {'git': '1', 'jq': '2', 'private-local-app': '3'}
        self.candidates = {'git': '2', 'jq': '2', 'tree': '2', 'bat': '2'}
        self.actions = []
        self.failure = None
        self.source = {'packages': ['tree', 'git', 'jq', 'unknown', 'tree']}

    def fake(self, cmd, **kwargs):
        code, text = 0, ''
        if cmd[0] == 'dpkg-query':
            if cmd[2] == '-f=${Version}':
                text = self.installed[cmd[-1]]
            else:
                text = ''.join(f'{pkg}\tii \n' for pkg in self.installed)
                text += 'sqlite3\trc \n/private/example/token\tii \nlicense-key\tii \n'
        elif cmd[0] == 'apt-cache':
            for name in cmd[2:]:
                current = self.installed.get(name, '(none)')
                candidate = self.candidates.get(name, '(none)')
                text += f'{name}:\n  Installed: {current}\n  Candidate: {candidate}\n'
        elif cmd[:2] == ['dpkg', '--remove']:
            self.actions.append(cmd)
            del self.installed[cmd[-1]]
        elif cmd[0] == 'dpkg':
            code = int(int(cmd[2]) >= int(cmd[4]))
        elif cmd[0] == 'apt-get':
            self.assertNotIn('shell', kwargs)
            self.actions.append(cmd)
            name, version = cmd[-1].split('=')
            if self.failure == name:
                code = 100
            else:
                self.installed[name] = version
        else:
            self.fail(f'Unexpected process {cmd!r}')
        return subprocess.CompletedProcess(cmd, code, text, '')

    def test_four_profiles_map_to_all_managers(self):
        self.assertEqual(len(p.READY), 4)
        for name in p.READY:
            ids = p.profile(p.read_document(name))['packages']
            self.assertGreaterEqual(len(ids), 3)
            for app in ids:
                for manager in ('apt', 'brew', 'winget'):
                    self.assertRegex(p.identifier(app, manager), r'^[a-zA-Z0-9][a-zA-Z0-9@+._-]*$')

    def test_all_four_actions_exact_commands_and_no_duplicates(self):
        doc = p.plan(self.source)
        self.assertEqual([r['action'] for r in doc['steps']], ['install', 'upgrade', 'skip', 'cannot-do'])
        for row in doc['steps']:
            self.assertIn(row['action'], p.render(doc))
            if row['argv']:
                self.assertEqual(shlex.split(row['command']), row['argv'])
                self.assertIn(row['command'], p.render(doc))
                self.assertIn('--no-remove', row['argv'])
            else:
                self.assertIsNone(row['command'])
                self.assertTrue(row['reason'])
        self.assertEqual(doc['steps'][1]['argv'][-2:], ['--only-upgrade', 'git=2'])
        self.assertEqual(self.actions, [])

    def test_missing_candidate_and_downgrade(self):
        self.installed['git'] = '3'
        rows = p.plan({'packages': ['node', 'git']})['steps']
        self.assertEqual([r['action'] for r in rows], ['cannot-do', 'skip'])

    def test_cannot_probe_or_find_manager(self):
        self.which.return_value = None
        self.assertTrue(all(r['action'] == 'cannot-do' for r in p.plan(self.source)['steps']))
        self.process.side_effect = FileNotFoundError
        self.assertRaises(p.InventoryError, p.capture)
        self.assertTrue(all(not r['argv'] for r in p.plan(self.source)['steps']))

    def test_hostile_profiles(self):
        for value in ['--help', '../file', 'git;echo', '$(echo bad)', 'git\n', None, {}]:
            self.assertRaises(ValueError, p.plan, {'packages': [value]})
        self.assertRaises(ValueError, p.plan, {'packages': [], 'command': 'remove'})
        self.process.assert_not_called()

    def test_capture_only_emits_catalog_keys(self):
        data = p.capture()
        self.assertEqual(data, {'version': 1, 'packages': ['git', 'jq']})
        self.assertEqual(p.profile(data), data)
        self.assertEqual(self.actions, [])

    def test_approved_subset_only(self):
        doc = p.plan(self.source)
        self.assertEqual(cli.apply_document(doc), 1)  # one unsupported app
        self.prompt.assert_called_once()
        self.assertEqual(self.actions, [r['argv'] for r in doc['steps'][:2]])
        self.assertIn('private-local-app', self.installed)

    def test_decline_and_noop(self):
        self.prompt.return_value = 'n'
        self.assertEqual(cli.apply_document(self.source), 1)
        self.assertEqual(cli.apply_document({'packages': ['jq']}), 0)
        self.prompt.assert_called_once()
        self.assertFalse(self.actions)

    def test_failed_step_resumes_and_skips_completed_work(self):
        doc = p.plan({'packages': ['tree', 'git', 'bat']})
        self.failure = 'git'
        self.assertRaises(p.InventoryError, cli.apply_document, doc)
        self.assertEqual([a[-1] for a in self.actions], ['tree=2', 'git=2'])
        self.failure = None
        self.assertEqual(cli.apply_document(doc, resume=True), 0)
        self.assertEqual([a[-1] for a in self.actions], ['tree=2', 'git=2', 'git=2', 'bat=2'])
        self.assertEqual(self.prompt.call_count, 2)
        self.assertRaises(ValueError, cli.apply_document, doc, True)

    def test_interruption_and_drift(self):
        doc = p.plan({'packages': ['tree']})
        with patch.object(cli, 'execute', side_effect=KeyboardInterrupt):
            self.assertRaises(KeyboardInterrupt, cli.apply_document, doc)
        self.candidates['tree'] = '4'
        self.assertRaises(ValueError, cli.apply_document, doc, True)
        self.assertFalse(self.actions)

    def test_saved_argv_cannot_be_replaced(self):
        doc = p.plan(self.source)
        edited = copy.deepcopy(doc)
        edited['steps'][0]['argv'] = ['apt-get', 'remove', 'git']
        self.assertRaises(ValueError, cli.apply_document, edited)
        self.prompt.assert_not_called()
        self.assertFalse(self.actions)

    def test_false_manager_success_stops(self):
        with patch.object(cli, 'inventory', return_value=(set(), set(), set())):
            self.assertRaises(p.InventoryError, cli.apply_document, {'packages': ['tree', 'bat']})
        self.assertEqual(len(self.actions), 1)

    def test_brew_matches_kind_and_updates(self):
        self.system.return_value = 'Darwin'
        with patch.object(p, 'query', side_effect=[
                'git\nvlc\nprivate-item\n', 'firefox\n', '',
                json.dumps({'formulae': [{'name': 'git'}], 'casks': []})]):
            rows = p.plan({'packages': ['git', 'vlc', 'firefox']})['steps']
        self.assertEqual(rows[0]['command'], 'brew upgrade --formula git')
        self.assertEqual(rows[1]['command'], 'brew install --cask vlc')
        self.assertEqual(rows[2]['action'], 'skip')
        with patch.object(p, 'query', side_effect=['git\n/private/path\n', 'vlc\n', '']):
            self.assertEqual(p.capture()['packages'], ['git', 'vlc'])

    def test_winget_exact_ids_and_upgrade(self):
        self.system.return_value = 'Windows'
        header = 'Name    Id    Version\n---------------------------\n'
        line = 'Git client  Git.Git  1.0\n'
        other = 'Personal program  example.private  1\nBeta  Mozilla.Firefox.Beta  1\n'
        with patch.object(p, 'query', side_effect=[header + line + other, header + line, header + line + other]):
            rows = p.plan({'packages': ['git', 'firefox']})['steps']
            self.assertEqual(p.capture()['packages'], ['git'])
        self.assertEqual(rows[0]['action'], 'upgrade')
        self.assertEqual(rows[1]['argv'][:5], ['winget', 'install', '--id', 'Mozilla.Firefox', '--exact'])

    def test_doctor_reports_commands_and_shadow_without_mutation(self):
        tools = [self.home / 'bin' / 'git', self.home / 'other' / 'git']
        with patch.object(diagnostics, 'binaries', side_effect=lambda cmd: tools if cmd == 'git' else []):
            text = diagnostics.doctor(self.source)
        self.assertIn('Outdated', text)
        self.assertIn('Missing from', text)
        self.assertIn('Shadowed', text)
        self.assertIn(str(tools[1].parent), text)
        for row in p.plan(self.source)['steps']:
            if row['argv']:
                self.assertIn(row['command'], text)
        self.assertFalse(self.actions)
        self.assertEqual(list(self.home.iterdir()), [])

    def test_diff_omits_extras_duplicates_and_unavailable_apps(self):
        have = {'packages': ['jq', 'git']}
        want = {'packages': ['tree', 'tree', 'unknown', 'jq', 'node']}
        result, rejected = diagnostics.diff(have, want)
        self.assertEqual(result['packages'], ['tree'])
        self.assertEqual(set(rejected), {'unknown', 'node'})
        self.assertFalse(self.actions)
        result, rejected = diagnostics.diff(have, want, 'windows')
        self.assertEqual(result['packages'], ['tree', 'node'])
        self.assertEqual(set(rejected), {'unknown'})
        self.assertEqual(diagnostics.diff(have, have)[0]['packages'], [])

    def test_capture_file_excludes_planted_private_values(self):
        fake = ['fake-person-name', '/home/fake-person-name', r'C:\\Users\\fake-person-name',
                'fake-token-9876', 'FAKE-LICENCE-1111-2222-3333']
        self.installed.update(dict.fromkeys(fake, '1'))
        output = self.home / 'capture.json'
        with patch.dict(os.environ, dict(zip(('USER', 'HOME', 'USERPROFILE', 'TOKEN', 'LICENSE_KEY'), fake))):
            self.assertEqual(cli.run(Namespace(command='capture', output=str(output))), 0)
        text = output.read_text()
        for value in fake:
            self.assertNotIn(value, text)
        self.assertEqual(json.loads(text), {'version': 1, 'packages': ['git', 'jq']})

    def undo(self, *packages):
        return cli.run(Namespace(command='undo', packages=list(packages)))

    def test_undo_excludes_skips_upgrades_and_preexisting(self):
        cli.apply_document({'packages': ['git', 'jq', 'tree']})
        self.prompt.reset_mock()
        self.assertEqual(self.undo('git'), 1)
        self.assertEqual(self.undo('tree', 'jq'), 1)
        self.assertEqual(self.undo('private-local-app'), 1)
        self.prompt.assert_not_called()
        self.prompt.return_value = 'no'
        self.assertEqual(self.undo(), 1)
        self.assertIn('tree', self.installed)
        self.prompt.return_value = 'yes'
        self.assertEqual(self.undo(), 0)
        self.assertEqual(self.actions[-1], ['dpkg', '--remove', 'tree'])
        self.assertEqual(self.installed, {'git': '2', 'jq': '2', 'private-local-app': '3'})
        self.assertEqual(self.undo(), 1)

    def test_undo_only_latest_run_and_rechecks_after_prompt(self):
        cli.apply_document({'packages': ['tree']})
        cli.apply_document({'packages': ['bat']})
        self.assertEqual(self.undo('tree'), 1)

        def replaced(prompt):
            self.installed['bat'] = '9'
            return 'yes'

        self.prompt.side_effect = replaced
        self.assertEqual(self.undo(), 1)
        self.assertIn('bat', self.installed)
        self.assertEqual(len(self.actions), 2)

    def test_undo_partial_resume_does_not_claim_failed_steps(self):
        self.failure = 'bat'
        source = {'packages': ['tree', 'bat']}
        self.assertRaises(p.InventoryError, cli.apply_document, source)
        self.assertEqual(self.undo('bat'), 1)
        self.failure = None
        cli.apply_document(source, resume=True)
        self.assertEqual(self.undo(), 0)
        self.assertEqual([cmd[-1] for cmd in self.actions[-2:]], ['bat', 'tree'])

    def test_preexisting_receipt_entry_is_never_removable(self):
        receipt = {'manager': 'apt', 'installed': {'git': ['git', '1', None]}, 'before': ['git']}
        self.assertRaises(ValueError, cli.receipts.removal, 'git', receipt)
        self.process.assert_not_called()

    def test_mac_python_brings_sqlite_without_claiming_it(self):
        self.system.return_value = 'Darwin'
        installed = set()
        commands = []
        directory = self.home / '.koalas-forge' / 'apply'

        def brew(argv, **kwargs):
            args = list(argv)
            self.assertEqual(args[0], 'brew')
            text = ''
            if args[1] == 'install':
                name = args[-1]
                commands.append(name)
                if name == 'python@3.13':
                    installed.add('sqlite')
                if name == 'r':
                    checkpoint, = [f for f in directory.glob('*.json') if f.name != 'last.json']
                    self.assertIn('sqlite', json.loads(checkpoint.read_bytes())['done'])
                installed.add(name)
            elif args[1] == 'outdated':
                text = '{"formulae": [], "casks": []}'
            elif '--versions' in args:
                text = f'{args[-1]} 1.0'
            elif '--formula' in args:
                text = '\n'.join(installed)
            return subprocess.CompletedProcess(args, 0, text, '')

        self.process.side_effect = brew
        self.assertEqual(cli.apply_document(p.read_document('python-and-data')), 0)
        self.assertEqual(commands, ['python@3.13', 'r', 'git', 'jq'])
        self.assertEqual(set(json.loads((directory / 'last.json').read_bytes())['installed']),
                         {'python', 'r', 'git', 'jq'})
        self.assertEqual(self.undo('sqlite'), 1)

    def test_install_rechecks_initial_receipt_after_confirmation(self):
        def change_before_run(prompt):
            self.installed['tree'] = '2'
            return 'yes'

        self.prompt.side_effect = change_before_run
        with self.assertRaises(p.InventoryError):
            cli.apply_document({'packages': ['tree']})
        self.assertFalse(self.actions)

    def test_held_apt_package_is_skipped(self):
        with patch.object(p, 'query', side_effect=[
                'git\thi \n', 'git:\n  Installed: 1\n  Candidate: 2\n', '']):
            row, = p.plan({'packages': ['git']})['steps']
        self.assertEqual(row['action'], 'skip')
        self.assertIn('Held', row['reason'])

    def test_held_undo_refused(self):
        cli.apply_document({'packages': ['tree']})
        self.prompt.reset_mock()
        with patch.object(cli.receipts, 'inventory', return_value=({'tree'}, {'tree'}, set())):
            self.assertEqual(self.undo('tree'), 1)
        self.prompt.assert_not_called()
        self.assertIn('tree', self.installed)

    def test_resume_rejects_new_hold(self):
        source = {'packages': ['git']}
        self.failure = 'git'
        self.assertRaises(p.InventoryError, cli.apply_document, source)
        with patch.object(p, 'inventory', return_value=({'git'}, {'git'}, set())):
            self.assertRaises(ValueError, cli.apply_document, source, True)

    def test_resume_rejects_superseded_run(self):
        source = {'packages': ['tree']}
        self.failure = 'tree'
        self.assertRaises(p.InventoryError, cli.apply_document, source)
        self.failure = None
        cli.apply_document({'packages': ['bat']})
        self.assertRaisesRegex(ValueError, 'superseded', cli.apply_document, source, True)
        self.assertNotIn('tree', self.installed)

    def test_wrong_apt_version_stops_apply(self):
        with patch.object(cli, 'query', return_value='1'):
            self.assertRaisesRegex(p.InventoryError, 'version', cli.apply_document,
                                   {'packages': ['tree', 'bat']})
        self.assertNotIn('bat', self.installed)

    def test_second_apply_is_locked_out(self):
        with cli.exclusive(self.home / '.koalas-forge' / 'apply'):
            self.assertRaisesRegex(ValueError, 'Another apply', cli.apply_document, self.source)
        self.process.assert_not_called()

    def test_pinned_formula_does_not_block_other_apps(self):
        self.system.return_value = 'Darwin'

        def query(*args, **kwargs):
            if '--pinned' in args:
                return 'git\n'
            if 'outdated' in args:
                return '{"formulae":[{"name":"git","pinned":true}],"casks":[]}'
            return 'git\n' if '--formula' in args else ''

        with patch.object(p, 'query', query):
            git, jq = p.plan({'packages': ['git', 'jq']})['steps']
            self.assertEqual((git['action'], jq['action']), ('skip', 'install'))
            self.assertIn('git', p.inventory('brew', updates=False)[1])

    def check_windows_install(self, listed, version):
        self.system.return_value = 'Windows'
        installed = False
        header = 'Name  Id  Version\n------------------\n'
        exact = []

        def winget(args, **kwargs):
            nonlocal installed
            text, code = '', 0
            if args[1] == 'install':
                installed = True
            elif '--exact' in args:
                exact.append(args[args.index('--id') + 1])
                if installed:
                    text = header + f'Git client  Git.Git  {version}\n'
                else:
                    code = 0x8A150014
            elif installed and '--upgrade-available' not in args:
                text = header + f'Git client  {listed}  {version}\n'
            else:
                code = 0x8A150014
            return subprocess.CompletedProcess(args, code, text, '')

        self.process.side_effect = winget
        self.assertEqual(cli.apply_document({'packages': ['git']}), 0)
        receipt = json.loads((self.home / '.koalas-forge/apply/last.json').read_bytes())
        self.assertIn('git', receipt['installed'])
        self.assertIn('Git.Git', exact)
        cmd = cli.receipts.removal('git', receipt)
        self.assertIn('Git.Git', cmd)
        if version == 'Unknown':
            self.assertNotIn('--version', cmd)

    def test_truncated_winget_id(self):
        self.check_windows_install('Git.G…', '1.2')

    def test_unknown_winget_version(self):
        self.check_windows_install('Git.Git', 'Unknown')
