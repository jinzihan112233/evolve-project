"""Build and re-open an explicitly allowlisted, reproducible Skill archive."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import tempfile
from zipfile import ZipFile, ZipInfo, ZIP_STORED

ROOT = Path(__file__).resolve().parents[1]
NAME = "evolve-project"
SOURCE = ROOT / NAME
FILES = [
    "SKILL.md",
    "agents/openai.yaml",
    *(
        "references/" + name + ".md"
        for name in (
            "product",
            "execution",
            "verification",
            "capabilities",
            "policy",
            "recovery",
            "scheduling",
        )
    ),
    *("scripts/" + name + ".py" for name in ("evolve", "settings", "journal", "workflow", "dispatch")),
]


def check_files(root):
    if root.is_symlink() or not root.is_dir():
        raise ValueError("missing skill folder")
    files = {}
    for name in FILES:
        path = root / name
        if not path.is_file() or path.is_symlink() or path.resolve() != path.absolute():
            raise ValueError("unexpected file type: " + name)
        text = path.read_text(encoding="utf-8")
        if "\x00" in text or "\ufffd" in text or "[TODO:" in text:
            raise ValueError("unfinished or malformed file: " + name)
        if name.endswith(".py"):
            compile(text, name, "exec")
        if name.endswith(".md"):
            for ref in re.findall(r"\]\(([^)]+)\)", text):
                target = (path.parent / ref).resolve().relative_to(root.resolve()).as_posix()
                if target not in FILES:
                    raise ValueError("unpackaged reference: " + ref)
        files[NAME + "/" + name] = text.encode("utf-8")
    guide = files[NAME + "/SKILL.md"].decode("utf-8")
    if not guide.startswith("---\nname: " + NAME + "\ndescription: ") or not all(
        name in guide for name in FILES if name.startswith("references/")
    ):
        raise ValueError("unexpected entrypoint or unreachable reference")
    ui = files[NAME + "/agents/openai.yaml"].decode("utf-8")
    if "$" + NAME not in ui or "default_prompt:" not in ui:
        raise ValueError("metadata lacks invocation")
    return files


def build(destination):
    files = check_files(SOURCE)
    destination.mkdir(exist_ok=True, parents=True)
    target = destination / (NAME + ".zip")
    with tempfile.TemporaryDirectory(dir=destination) as tmp:
        artifact = Path(tmp) / target.name
        with ZipFile(artifact, "w") as archive:
            for name, data in sorted(files.items()):
                info = ZipInfo(name, date_time=(2020, 1, 1, 0, 0, 0))
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                # The bundle is small. STORE avoids version-dependent zlib output.
                archive.writestr(info, data, compress_type=ZIP_STORED)
        with ZipFile(artifact) as archive:
            if archive.testzip() or sorted(archive.namelist()) != sorted(files):
                raise ValueError("package contents invalid")
            archive.extractall(tmp)
        if check_files(Path(tmp) / NAME) != files:
            raise ValueError("extracted files differ")
        checksum = hashlib.sha256(artifact.read_bytes()).hexdigest()
        artifact.replace(target)
    (destination / "SHA256SUMS").write_bytes(f"{checksum}  {target.name}\n".encode("ascii"))
    return {"files": len(files), "sha256": checksum, "archive": str(target)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "dist")
    print(json.dumps(build(parser.parse_args().out.resolve()), indent=2))
