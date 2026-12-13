"""Local project journal. Reads never create files. Transactions do not span model turns."""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import shutil
import stat
import subprocess
import tempfile
import time
from pathlib import Path, PureWindowsPath


class Busy(ValueError):
    pass


def canonical(obj):
    return json.dumps(
        obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def git_info(root):
    """Share one coordinator across linked worktrees. Do not bind nested projects to parents."""
    marker = root / ".git"
    if not marker.exists():
        return root, None
    if not shutil.which("git"):
        if marker.is_file():
            raise ValueError("Git needed to identify a linked project")
        return root, None
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env["GIT_OPTIONAL_LOCKS"] = "0"

    def read(*args):
        r = subprocess.run(
            ["git", "-C", str(root), "rev-parse", *args],
            env=env,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=8,
        )
        return r.stdout.strip() if r.returncode == 0 else None

    common = read("--path-format=absolute", "--git-common-dir")
    if not common or Path(read("--show-toplevel") or "").resolve() != root:
        raise ValueError("unresolved Git root; check the selected directory")
    common = Path(common).resolve()
    primary = root
    if marker.is_file() and common.name == ".git":
        # A linked checkout should have a two-way registration. Do not follow an
        # arbitrary .git file into some other repository with no matching backlink.
        gitdir = Path(read("--absolute-git-dir") or "").resolve()
        backlink = gitdir / "gitdir"
        if (
            gitdir.parent != common / "worktrees"
            or not backlink.is_file()
            or Path(backlink.read_text(encoding="utf-8").strip()).resolve() != marker
        ):
            raise ValueError("linked checkout cannot be verified")
        primary = common.parent
    return primary, read("--verify", "HEAD")


def check_path(path):
    try:
        st = path.lstat()
    except FileNotFoundError:
        return
    if (
        stat.S_ISLNK(st.st_mode)
        or getattr(st, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    ):
        raise ValueError(f"link or junction not supported in project records or scope: {path.name}")


def snapshot(root, names):
    if not isinstance(names, (tuple, list)) or not names:
        raise ValueError("provide a nonempty list of relative file paths")
    result = {}
    for name in names:
        if not isinstance(name, str) or not name.strip() or PureWindowsPath(name).anchor:
            raise ValueError("scope needs relative files")
        normalized = name.replace("\\", "/")
        while normalized.startswith("./"):
            normalized = normalized[2:]
        parts = normalized.split("/")
        path = root
        for part in parts:
            if (
                not part
                or ":" in part
                or part.endswith((" ", "."))
                or part.casefold() in {".git", ".evolve"}
            ):
                raise ValueError("scope must stay within project files")
            path = path / part
            check_path(path)
        key = "/".join(parts)
        if not path.exists():
            result[key] = None
            continue
        if not path.is_file() or not path.resolve().is_relative_to(root):
            raise ValueError("scope must name regular files inside the project")
        h = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(262144), b""):
                h.update(chunk)
        result[key] = h.hexdigest()
    return result


def drift(root, before):
    if not before:
        return []
    changed = []
    for path, expected in before.items():
        try:
            if snapshot(root, [path])[path] != expected:
                changed.append(path)
        except (ValueError, OSError, KeyError):
            # A former file becoming a directory, link, or unreadable is drift,
            # not a reason to read its new contents or block unrelated work.
            changed.append(path)
    return changed


def _replace(path, contents):
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".saving-")
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(contents)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)


@contextlib.contextmanager
def _exclusive(path):
    check_path(path)
    with path.open("a+b") as handle:
        try:
            if os.name == "nt":
                import msvcrt

                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise Busy("project journal is busy; skip overlapping run") from exc
        yield  # closing the handle also frees the lock if the process crashes


class Store:
    def __init__(self, root):
        self.root = Path(root).resolve(strict=True)
        if not self.root.is_dir():
            raise ValueError("expected a project directory")
        self.primary, self.head = git_info(self.root)
        self.project_id = digest(os.fsencode(os.path.normcase(str(self.primary))))[:24]
        self.folder = self.primary / ".evolve"
        self.file = self.folder / "state.json"
        self.previous = self.folder / "previous.json"
        self.mirror = self.folder / "recovery.json"

    def empty(self):
        return dict(
            schema=1,
            project_id=self.project_id,
            rev=0,
            config={},
            run=None,
            tasks={},
            schedule={},
            operations={},
            history=[],
            ideas=[],
        )

    def _load(self, path):
        check_path(self.folder)
        check_path(path)
        try:
            obj = json.loads(path.read_bytes())
            s = obj["state"]
            if s["schema"] != 1 or obj["sha256"] != digest(canonical(s)):
                raise ValueError("invalid schema or digest")
            for k, v in self.empty().items():
                if k not in s or (v is not None and type(v) is not type(s[k])):
                    raise ValueError(k)
        except (ValueError, KeyError, TypeError) as exc:
            raise ValueError(
                f"invalid {path.name}; preserve it, inspect backup and verify actual effects"
            ) from exc
        if s["project_id"] != self.project_id:
            raise ValueError("record belongs to a different project; reconcile the copy before writing")
        return s

    def read(self):
        check_path(self.folder)
        check_path(self.file)
        if self.file.exists():
            result = self._load(self.file)
            if self.mirror.exists():
                check_path(self.mirror)
                if self.mirror.read_bytes() != self.file.read_bytes():
                    raise ValueError(
                        "incomplete transaction: compare the recovery mirror before proceeding"
                    )
            return result
        if self.previous.exists() or self.mirror.exists():
            raise ValueError("missing state.json; inspect backup before proceeding")
        return self.empty()

    def backup(self):
        # A prior *revision* may be behind a charged round or an external intent.
        # Only the last pre-published generation is eligible for automatic repair.
        return self._load(self.mirror)

    @contextlib.contextmanager
    def _lock(self):
        check_path(self.folder)
        self.folder.mkdir(mode=0o700, exist_ok=True)
        check_path(self.folder)
        with _exclusive(self.folder / "transaction.lock"):
            yield

    def _save(self, state):
        state["rev"] += 1
        state["updated"] = now()
        encoded = canonical({"state": state, "sha256": digest(canonical(state))}) + b"\n"
        check_path(self.mirror)
        _replace(self.mirror, encoded)
        _replace(self.file, encoded)

    @contextlib.contextmanager
    def write(self):
        with self._lock():
            state = self.read()
            original = canonical(state)
            yield state
            if original != canonical(state):
                if self.file.exists():
                    check_path(self.previous)
                    _replace(self.previous, self.file.read_bytes())
                self._save(state)

    def repair(self, expected_rev):
        """Operator recovery only. Never silently fall back across an external effect."""
        with self._lock():
            if self.file.exists():
                try:
                    self.read()
                except ValueError:
                    check_path(self.file)
                else:
                    raise ValueError("refuse to replace readable state")
            s = self.backup()
            if expected_rev != s["rev"]:
                raise ValueError("backup has changed")
            if self.file.exists():
                raw = self.file.read_bytes()
                try:
                    current = self._load(self.file)
                except ValueError:
                    current = None
                if current and current["rev"] >= s["rev"]:
                    raise ValueError(
                        "recovery mirror not newer than conflicting primary; preserve both"
                    )
                _replace(self.folder / ("damaged-" + digest(raw)[:16] + ".json"), raw)
            s["recovery_required"] = True
            self._save(s)
