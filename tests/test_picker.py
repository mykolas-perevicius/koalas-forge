"""Run the JavaScript shipped in the HTML, offline, against the actual CLI plan handler."""
from argparse import Namespace
import contextlib
import io
import json
from pathlib import Path
import random
import re
import shlex
import subprocess
import sys

import pytest

from src.core import profile_cli, profiles
from scripts.check_profile_catalog import report

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / 'gui/koalas_forge.html').read_text(encoding='utf-8')


def javascript(test, data):
    code = re.search(r'<script id="picker-core">(.+?)</script>', PAGE, re.S)[1]
    code += "\nconst input = JSON.parse(require('node:fs').readFileSync(0,'utf8'));\n" + test
    result = subprocess.run(['node', '-e', code], input=json.dumps(data), text=True,
                            check=True, capture_output=True, timeout=25)
    return json.loads(result.stdout)


def test_every_profile_and_500_choices_match_plan(monkeypatch):
    ready = [profiles.read_document(name)['packages'] for name in profiles.READY]
    rng = random.Random(17387)
    catalog = list(profiles.CATALOG)
    choices = ready + [catalog] + [rng.sample(catalog, rng.randint(1, len(catalog))) for _ in range(500)]
    output = javascript("""
        const choices = [...input, ...Object.values(kits).map(kit => kit[1])];
        const examples = choices.flatMap(items => Object.keys(systems).map(system => {
            const {ids, manager} = decodeLink('#v1/'+system+'/'+items.join(','));
            return [ids, manager, command(ids, manager), scriptText(ids, manager)];
        }));
        console.log(JSON.stringify([Object.keys(apps), choices, examples]));
    """, choices)
    names, all_choices, examples = output
    assert set(names) == set(catalog) and len(names) == 29
    assert all_choices[:len(choices)] == choices
    assert len(examples) == len(all_choices) * 3
    monkeypatch.setattr(profiles.shutil, 'which', lambda *_: 'present')
    monkeypatch.setattr(profiles.os, 'geteuid', lambda: 1000, raising=False)
    monkeypatch.setattr(profiles, 'query', lambda *a, **kw: '')
    monkeypatch.setattr(profiles, 'apt_policies', lambda ids: {
        profiles.identifier(app, 'apt'): 'Installed: 1\nCandidate: 2\n' for app in ids
        if app != 'node'})
    captured = []
    monkeypatch.setattr(profile_cli, 'apply_document', lambda doc: captured.append(doc) or 0)
    monkeypatch.setattr(sys, 'argv', ['setup.py'])
    monkeypatch.setattr(sys, 'path', sys.path.copy())
    seen = set()
    for index, (ids, manager, command, script) in enumerate(examples):
        assert ids == all_choices[index // 3]
        assert manager == ('winget', 'brew', 'apt')[index % 3]
        system = next(os for os, target in profiles.MANAGERS.items() if target == manager)
        monkeypatch.setattr(profiles.platform, 'system', lambda: system)
        installed = {profiles.identifier(a, manager) for a in catalog[::2]}
        outdated = {profiles.identifier(a, manager) for a in catalog[::4]}
        monkeypatch.setattr(profiles, 'inventory', lambda _: (installed, set(), outdated))
        with contextlib.redirect_stdout(io.StringIO()) as stdout:
            profile_cli.run(Namespace(command='plan', profile=manager+':'+','.join(ids), json=True))
        expected = json.loads(stdout.getvalue())
        seen.update(step['action'] for step in expected['steps'])
        args = shlex.split(command)
        assert args[:-1] == (['py', '-3'] if manager == 'winget' else ['python3']) + ['koala', 'apply']
        assert profiles.read_document(args[-1]) == {'version': 1, 'packages': ids}
        with pytest.raises(SystemExit) as status:
            exec(compile(script, 'downloaded-setup.py', 'exec'), {})
        sys.path.pop(0)
        assert status.value.code == 0 and captured.pop() == expected
    assert seen == {'skip', 'cannot-do', 'install', 'upgrade'}


def test_untrusted_links_never_generate_code():
    bad = ['git;whoami', 'git%0Aecho', '%252e%252e', '__proto__', 'constructor', '../git', '-x',
           'git,git', 'git,', 'git\\n', 'git\n', 'git\u2028', 'gіt', 'git" + x', 'a'*501,
           'git#x', 'jq%2Ctree', 'git$(id)', '<svg/onload=alert(1)>', '%', 'git\x00']
    assert javascript("""
        const rejected = fn => {try {fn(); return false} catch {return true}};
        console.log(JSON.stringify(input.every(x =>
          rejected(()=>decodeLink('#v1/apt/'+x)) &&
          rejected(()=>decodeLink('#v1/'+x+'/git')) &&
          rejected(()=>scriptText([x],'brew')) &&
          rejected(()=>command(['git'],x)))));
    """, bad)
    for val in bad:
        with pytest.raises(ValueError):
            profiles.read_document('apt:'+val)
    with pytest.raises(ValueError):
        profiles.read_document('winget:git')


def test_sizes_and_shared_dependencies():
    sizes = json.loads(re.search(r'<script type="application/json" id="sizes">(.+?)</script>', PAGE)[1])
    assert javascript("""
        const ids=Object.keys(apps);
        const all=Object.keys(systems).every(m=>ids.every(id=>bytes([id],m,input)>0));
        console.log(JSON.stringify(all && bytes(ids,'apt',input) === input.apt.reduce((n,item)=>n+item[1],0)
            && bytes(ids,'apt',input)<ids.reduce((n,id)=>n+bytes([id],'apt',input),0)));
    """, sizes)


def test_weekly_report_is_a_diff():
    before = {'a': '1', 'b': '2', 'c': '3'}
    message = report(before, {'a': '1', 'b': '3', 'c': 'disabled', 'd': 'missing'})
    assert 'a   ' not in message and 'b   2 -> 3' in message
    assert '3 -> disabled' in message and 'new -> missing' in message
    assert '0 changes' in report(before, before)
