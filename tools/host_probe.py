"""Install a fresh release ZIP in a disposable project and check Codex discovery.

Run: python -B tools/host_probe.py [--codex codex.cmd] [--work-dir EXISTING_DIR]
Exit 0: verified; 1: discovery failed; 2: host/protocol check blocked.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import tempfile
from zipfile import BadZipFile, ZipFile

if __package__:
    from .package_skill import NAME, ROOT, build
else:
    from package_skill import NAME, ROOT, build

MANIFEST = Path('.agents', 'skills', NAME, 'SKILL.md')
SERVER_ARGS = ['app-server', '--stdio', '--cloud-skills-snapshot', '../cloud.json']


class Blocked(Exception):
    """Only fixed, non-sensitive reason codes go to the caller."""


def prepare(root):
    project = root / 'project'
    home = root / 'home'
    codex = home / '.codex'
    temp = root / 'tmp'
    for directory in (project / '.git', codex, temp, home / 'roaming', home / 'local'):
        directory.mkdir(parents=True)
    # Only install the allowlisted archive built here, never a supplied ZIP.
    try:
        package = build(root / 'package')
        with ZipFile(package['archive']) as archive:
            archive.extractall(project / '.agents' / 'skills')
    except (BadZipFile, OSError, SyntaxError, ValueError) as exc:
        raise Blocked('package_failed') from exc
    (root / 'cloud.json').write_text('{"skills":[]}', encoding='utf-8')
    (codex / 'config.toml').write_text('''cli_auth_credentials_store = "file"
check_for_update_on_startup = false
analytics.enabled = false
feedback.enabled = false
skills.bundled.enabled = false
features.daemon_auto_start = false
features.daemon_updates = false
features.in_app_updates = false
features.api_key_model_discovery = false
features.system_proxy_fallback = false
features.plugins = false
features.remote_plugin = false
features.apps = false
features.hooks = false
features.skill_mcp_dependency_install = false
''', encoding='utf-8')
    # Do not inherit credentials, host overrides, shell startup hooks or user homes.
    keep = ('PATH', 'PATHEXT', 'SystemRoot', 'SystemDrive', 'WINDIR', 'COMSPEC',
            'PROCESSOR_ARCHITECTURE')
    env = {k: os.environ[k] for k in keep if k in os.environ}
    env.update(HOME=str(home), USERPROFILE=str(home), CODEX_HOME=str(codex),
               APPDATA=str(home / 'roaming'), LOCALAPPDATA=str(home / 'local'),
               TMP=str(temp), TEMP=str(temp), TMPDIR=str(temp),
               CODEX_DISABLE_UPDATE_CHECK='1', CODEX_SANDBOX_NETWORK_DISABLED='1')
    for key in ('HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY'):
        env[key] = 'http://127.0.0.1:0'
    return project, env, package['sha256']


def matches(value, expected):
    # Compare absolute names only. Never resolve/stat a path supplied by the host.
    if not isinstance(value, str):
        return False
    if os.name == 'nt':
        value = value.removeprefix('\\\\?\\')
    return Path(value) == expected


def verdict(result, project):
    rows = result.get('data')
    if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict):
        raise Blocked('invalid_list')
    row = rows[0]
    if not matches(row.get('cwd'), project):
        raise Blocked('wrong_cwd')
    for key in ('skills', 'errors'):
        if not isinstance(row.get(key), list) or not all(isinstance(s, dict) for s in row[key]):
            raise Blocked('invalid_list')
    target = project / MANIFEST
    if any(matches(e.get('path'), target) for e in row['errors']):
        return dict(status='FAIL', reason='load_error')
    named = [s for s in row['skills'] if s.get('name') == NAME]
    exact = [s for s in named if matches(s.get('path'), target)]
    if not exact:
        return dict(status='FAIL', reason='wrong_path' if named else 'undiscovered')
    if len(exact) != 1:
        raise Blocked('ambiguous_target')
    skill = exact[0]
    if skill.get('scope') != 'repo':
        return dict(status='FAIL', reason='wrong_scope')
    if not isinstance(skill.get('enabled'), bool):
        raise Blocked('invalid_enabled')
    if not skill['enabled']:
        return dict(status='FAIL', reason='disabled')
    return dict(status='PASS', path=MANIFEST.as_posix(), scope='repo', enabled=True)


def query(proc, project, home):
    def send(**message):
        proc.stdin.write(json.dumps(message) + '\n')
        proc.stdin.flush()

    def request(number, method, params):
        send(id=number, method=method, params=params)
        for line in proc.stdout:
            message = json.loads(line)
            if not isinstance(message, dict):
                raise Blocked('invalid_message')
            if 'method' in message and 'id' not in message:  # notification
                continue
            if 'method' in message or message.get('id') != number:
                raise Blocked('unexpected_message')
            if 'error' in message or not isinstance(message.get('result'), dict):
                raise Blocked(method + '_failed')
            return message['result']
        raise Blocked('server_closed')

    with proc.stdin:  # EOF is app-server's normal shutdown signal.
        init = request(1, 'initialize', dict(clientInfo=dict(name='evolve_project_probe', version='1'),
                                             capabilities=dict(explicitGatewayOauth=True)))
        if not matches(init.get('codexHome'), home):
            raise Blocked('wrong_home')
        send(method='initialized', params={})
        result = request(2, 'skills/list', dict(cwds=[str(project)], forceReload=True))
        report = verdict(result, project)
        version = re.search(r'\b[0-9]+\.[0-9]+\.[0-9]+\b', str(init.get('userAgent', '')))
        if version:
            report['codex_version'] = version.group()
        return report


def stop_tree(proc):
    # A Windows npm shim can have both a Node child and a native grandchild.
    if os.name == 'nt':
        try:
            taskkill = Path(os.environ['SystemRoot']) / 'System32' / 'taskkill.exe'
            subprocess.run([str(taskkill), '/T', '/F', '/PID', str(proc.pid)], timeout=5,
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW)
        finally:
            proc.kill()
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


def discover(executable, project, env, timeout):
    command = [executable, *SERVER_ARGS]
    if os.name == 'nt' and Path(executable).suffix.lower() in ('.cmd', '.bat'):
        # Disable cmd AutoRun and delayed expansion. No project path or user
        # argument is interpolated into the command string, even for spaced paths.
        env = dict(env, PROBE_CLI=executable)
        shell = Path(env['SystemRoot']) / 'System32' / 'cmd.exe'
        command = f'"{shell}" /d /s /v:off /c ""%PROBE_CLI%" {" ".join(SERVER_ARGS)}"'
    opts = (dict(creationflags=subprocess.CREATE_NO_WINDOW) if os.name == 'nt'
            else dict(start_new_session=True))
    with subprocess.Popen(command, cwd=project, env=env, stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          encoding='utf-8', **opts) as proc, ThreadPoolExecutor(1) as pool:
        # Windows anonymous pipes aren't selectable. Bound the whole exchange,
        # not just each read (a stream of notifications must not extend it).
        future = pool.submit(query, proc, project, Path(env['CODEX_HOME']))
        try:
            report = future.result(timeout=timeout)
            if proc.wait(timeout=3) != 0:
                raise Blocked('server_exit')
            return report
        except (FutureTimeout, subprocess.TimeoutExpired):
            raise Blocked('timeout') from None
        finally:
            if proc.poll() is None:
                stop_tree(proc)


def probe(codex='codex', work_dir=None, timeout=15):
    try:
        executable = shutil.which(codex)
        if not executable:
            raise Blocked('cli_not_found')
        if not (ROOT / NAME / 'SKILL.md').is_file():
            raise Blocked('missing_manifest')
        base = Path(work_dir or tempfile.gettempdir()).resolve()
        if base == ROOT or ROOT in base.parents or timeout <= 0:
            raise Blocked('invalid_options')
        with tempfile.TemporaryDirectory(prefix='host-probe-', dir=base) as tmp:
            project, env, archive_sha256 = prepare(Path(tmp))
            digest = hashlib.sha256((project / MANIFEST).read_bytes()).hexdigest()
            report = discover(os.path.abspath(executable), project, env, timeout)
            return dict(report, skill=NAME, method='skills/list',
                        archive_sha256=archive_sha256, skill_md_sha256=digest)
    except Blocked as exc:
        return dict(status='BLOCKED', reason=str(exc))
    except (json.JSONDecodeError, UnicodeError):
        return dict(status='BLOCKED', reason='invalid_message')
    except (OSError, subprocess.SubprocessError, ValueError):
        # Never log raw server output, environment values, or unrelated paths.
        return dict(status='BLOCKED', reason='io_or_protocol_error')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--codex', default='codex', help='Codex executable or Windows npm shim')
    parser.add_argument('--work-dir', type=Path, help='existing parent for disposable files outside the repo')
    parser.add_argument('--timeout', type=int, default=15, help='protocol timeout in seconds')
    result = probe(**vars(parser.parse_args()))
    print(json.dumps(result))
    raise SystemExit({'PASS': 0, 'FAIL': 1, 'BLOCKED': 2}[result['status']])
