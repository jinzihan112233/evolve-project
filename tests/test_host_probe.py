"""Offline checks. Set EVOLVE_TEST_CODEX=codex (or codex.cmd) for real host cases."""
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest

TOOLS = Path(__file__).resolve().parents[1] / 'tools'
sys.path.insert(0, str(TOOLS))
import host_probe as host


class VerdictTests(unittest.TestCase):
    def setUp(self):
        self.project = Path.cwd() / 'project'
        self.target = dict(name='evolve-project', path=str(self.project / host.MANIFEST),
                           enabled=True, scope='repo')
        self.other = dict(self.target, path=str(self.project / 'elsewhere' / 'SKILL.md'))

    def check(self, *skills):
        row = dict(cwd=str(self.project), skills=list(skills), errors=[])
        return host.verdict(dict(data=[row]), self.project)

    def test_only_the_exact_local_entry_counts(self):
        self.assertEqual(self.check()['reason'], 'undiscovered')
        self.assertEqual(self.check(self.other)['reason'], 'wrong_path')
        self.assertEqual(self.check(self.other, self.target)['status'], 'PASS')
        self.assertEqual(self.check(self.other, dict(self.target, enabled=False))['reason'], 'disabled')
        self.assertEqual(self.check(dict(self.target, scope='user'))['reason'], 'wrong_scope')
        self.assertEqual(self.check(dict(self.target, name='different'))['reason'], 'undiscovered')

    def test_ambiguous_or_malformed_reports_never_pass(self):
        with self.assertRaises(host.Blocked):
            self.check(self.target, self.target)
        with self.assertRaises(host.Blocked):
            self.check(dict(self.target, enabled='true'))
        with self.assertRaisesRegex(host.Blocked, 'wrong_cwd'):
            host.verdict(dict(data=[dict(cwd='.', skills=[self.target], errors=[])]), self.project)


# Exercise the process boundary, including a Windows shim in a spaced, non-ASCII path.
FAKE_HOST = '''
import json, os, sys
from pathlib import Path
assert sys.argv[1:] == ['app-server', '--stdio', '--cloud-skills-snapshot', '../cloud.json']
assert json.loads(Path('../cloud.json').read_text()) == {'skills': []}
project = Path.cwd()
home = Path(os.environ['CODEX_HOME'])
assert home == project.parent / 'home' / '.codex'
assert 'PROBE_PARENT_ONLY' not in os.environ
assert not (home / 'auth.json').exists()
manifest = project / '.agents/skills/evolve-project/SKILL.md'
assert manifest.is_file()

def reply(**data):
    print(json.dumps(data), flush=True)

init = json.loads(input())
assert init['method'] == 'initialize'
reply(method='notice', params={'text': 'PRIVATE_SENTINEL'})
reply(id=init['id'], result=dict(codexHome=str(home), userAgent='probe/1.2.3 PRIVATE_SENTINEL'))
assert json.loads(input()) == {'method': 'initialized', 'params': {}}
req = json.loads(input())
assert req['method'] == 'skills/list'
assert req['params'] == {'cwds': [str(project)], 'forceReload': True}
print('PRIVATE_SENTINEL', file=sys.stderr)
'''


class ProcessTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix='probe 项目 & ')
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name).resolve()
        self.script = self.base / 'stub.py'
        if os.name == 'nt':
            self.cli = self.base / 'codex.cmd'
            self.cli.write_text(f'@"{sys.executable}" -I -B "%~dp0stub.py" %*\n', encoding='utf-8')
        else:
            self.cli = self.base / 'codex'
            self.cli.write_text(f'#!/bin/sh\nexec {shlex.quote(sys.executable)} -I -B '
                                f'{shlex.quote(str(self.script))} "$@"\n', encoding='utf-8')
            self.cli.chmod(0o700)

    def invoke(self, script, rc, timeout=5):
        self.script.write_text(script, encoding='utf-8')
        cmd = [sys.executable, '-B', str(TOOLS / 'host_probe.py'), '--codex', str(self.cli),
               '--work-dir', str(self.base), '--timeout', str(timeout)]
        result = subprocess.run(cmd, capture_output=True, encoding='utf-8', timeout=12,
                                env=dict(os.environ, PROBE_PARENT_ONLY='1'))
        self.assertEqual(result.returncode, rc, result.stdout)
        self.assertEqual(result.stderr, '')
        self.assertNotIn('PRIVATE_SENTINEL', result.stdout)
        self.assertFalse(list(self.base.glob('host-probe-*')))
        return json.loads(result.stdout)

    def test_stdout_is_a_target_only_summary_and_stdin_closes(self):
        report = self.invoke(FAKE_HOST + '''
skill = dict(name='evolve-project', scope='repo', path=str(manifest), enabled=True)
row = dict(cwd=str(project), skills=[{'name': 'PRIVATE_SENTINEL'}, skill],
           errors=[dict(path='unrelated', message='PRIVATE_SENTINEL')])
reply(id=req['id'], result=dict(data=[row]))
assert sys.stdin.read() == ''
''', 0)
        self.assertEqual(report['status'], 'PASS')
        self.assertEqual(report['codex_version'], '1.2.3')
        self.assertEqual(report['path'], host.MANIFEST.as_posix())
        self.assertRegex(report['archive_sha256'], r'^[0-9a-f]{64}$')
        original = (host.ROOT / host.NAME / 'SKILL.md').read_text(encoding='utf-8').encode('utf-8')
        self.assertEqual(report['skill_md_sha256'], hashlib.sha256(original).hexdigest())

    def test_discovery_failure_and_protocol_error_are_distinct(self):
        report = self.invoke(FAKE_HOST + '''
reply(id=req['id'], result=dict(data=[dict(cwd=str(project), skills=[], errors=[])]))
''', 1)
        self.assertEqual(report['reason'], 'undiscovered')
        error = self.invoke(FAKE_HOST + "reply(id=req['id'], error={'message':'PRIVATE_SENTINEL'})", 2)
        self.assertEqual(error['status'], 'BLOCKED')

    def test_missing_cli_or_unparseable_output_is_blocked(self):
        missing = host.probe(str(self.base / 'not-installed'), self.base)
        self.assertEqual(missing, dict(status='BLOCKED', reason='cli_not_found'))
        report = self.invoke("input(); print('PRIVATE_SENTINEL')", 2)
        self.assertEqual(report, dict(status='BLOCKED', reason='invalid_message'))

    def test_unisolated_host_is_rejected_before_listing(self):
        report = self.invoke(FAKE_HOST.replace('codexHome=str(home)', "codexHome='.'"), 2)
        self.assertEqual(report['reason'], 'wrong_home')

    def test_hung_shim_tree_is_stopped(self):
        report = self.invoke('import time; time.sleep(6); open(__file__ + ".late", "w").close()', 2, 1)
        self.assertEqual(report['reason'], 'timeout')
        self.assertFalse((self.base / 'stub.py.late').exists())


@unittest.skipUnless(os.environ.get('EVOLVE_TEST_CODEX'), 'opt in with EVOLVE_TEST_CODEX')
class RealCodexTests(unittest.TestCase):
    def setUp(self):
        self.cli = shutil.which(os.environ['EVOLVE_TEST_CODEX'])
        self.assertIsNotNone(self.cli)
        folder = tempfile.TemporaryDirectory(prefix='codex 项目 ')
        self.addCleanup(folder.cleanup)
        self.project, self.env, _ = host.prepare(Path(folder.name).resolve())
        self.manifest = self.project / host.MANIFEST
        self.home = Path(self.env['CODEX_HOME'])

    def check(self, failure=None):
        report = host.discover(os.path.abspath(self.cli), self.project, self.env, 15)
        self.assertEqual(report['status'], 'FAIL' if failure else 'PASS', report)
        self.assertEqual(report.get('reason'), failure)

    def test_installed(self):
        self.check()

    def test_disabled_in_disposable_home(self):
        with (self.home / 'config.toml').open('a', encoding='utf-8') as config:
            path = json.dumps(str(self.manifest), ensure_ascii=False)
            config.write(f'\n[[skills.config]]\npath = {path}\nenabled = false\n')
        self.check('disabled')

    def test_undiscovered(self):
        self.manifest.unlink()
        self.check('undiscovered')

    def test_same_name_in_disposable_home_only(self):
        other = self.home / 'skills' / host.NAME / 'SKILL.md'
        other.parent.mkdir(parents=True)
        self.manifest.rename(other)
        self.check('wrong_path')

    def test_invalid_manifest(self):
        self.manifest.write_text('missing frontmatter', encoding='utf-8')
        self.check('load_error')
