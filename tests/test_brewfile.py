"""Brewfile input must never reach Ruby, a shell or the classic install path."""
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

from src.core import brewfile

ROOT = Path(__file__).resolve().parents[1]


def test_brewfile_is_only_a_plan(tmp_path):
    source = tmp_path / 'Brewfile'
    source.write_text("""# a comment
brew "git"
brew 'git'
cask "firefox" # browser
brew "python@3.13"
tap "third/party"
brew "no-such-tool"
mas "Example", id: 42
brew "jq", link: false
system("touch unexpected")
""")
    brew = tmp_path / 'brew'
    brew.write_text('#!/bin/sh\necho "$@" >> calls\nexit 1\n')
    brew.chmod(0o755)
    for args in (['import', source], ['brewfile', source], ['plan', source]):
        result = subprocess.run([sys.executable, '-S', str(ROOT / 'koala'), *args, '--json'],
                                env={'HOME': str(tmp_path), 'PATH': str(tmp_path)},
                                input='', capture_output=True, text=True, cwd=tmp_path, timeout=10)
        assert result.returncode == 0, result.stderr
        assert json.loads(result.stdout)['profile']['packages'] == ['git', 'firefox', 'python']
        assert 'no-such-tool' in result.stderr
        for number in range(6, 11):
            assert f'Line {number}' in result.stderr
    assert not (tmp_path / 'unexpected').exists()
    assert not (tmp_path / '.koalas-forge').exists()
    assert not (tmp_path / 'calls').exists()


def test_only_literal_catalog_entries_are_mapped(tmp_path):
    source = tmp_path / 'tools.rb'
    source.write_text("""brew 'homebrew/core/node'
cask "homebrew/cask/handbrake-app"
brew "third/party/git"
brew "firefox"
brew "#{some_variable}"
brew "jq"; puts "private"
""")
    with patch('subprocess.run') as run:
        data, warnings = brewfile.parse(source)
        run.assert_not_called()
    assert data == {'version': 1, 'packages': ['node', 'handbrake']}
    assert [warning.split()[1] for warning in warnings] == ['3', '4', '5', '6']
    assert not any('private' in warning or 'some_variable' in warning for warning in warnings)
