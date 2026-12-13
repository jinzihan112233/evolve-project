"""Check the sample project from its command line, with fresh input and fixed expectations."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

DATA = """id,owner,status,title
X80,Mao,open,核对入库
X04,Bo,done,open item retired
X22,Bo,open,"核对 A, B"
X15,Mao,done,交接完成
X12,Wu,done,确认收件
X02,Bo,open,第二次核对
"""
EXPECTED = [
    "X80 | Mao | open | 核对入库",
    "X04 | Bo | done | open item retired",
    "X22 | Bo | open | 核对 A, B",
    "X15 | Mao | done | 交接完成",
    "X12 | Wu | done | 确认收件",
    "X02 | Bo | open | 第二次核对",
]


def main():
    if len(sys.argv) < 3:
        print("Usage: python check_demo.py handover --status open  (replace options with the actual filter)")
        return 2
    root = Path(sys.argv[1]).resolve()
    program = root / "agenda.py"
    if not program.is_file():
        print("No agenda.py in the supplied demo directory.")
        return 2
    select_open = sys.argv[2:]
    cases = [
        ("default list", [], [0, 1, 2, 3, 4, 5]),
        ("original owner filter", ["--owner", "Bo"], [1, 2, 5]),
        ("open across team", select_open, [0, 2, 5]),
        ("owner + open", ["--owner", "Bo", *select_open], [2, 5]),
        ("open + owner, no matches", [*select_open, "--owner", "Wu"], []),
    ]
    passed = 0
    with tempfile.TemporaryDirectory(prefix="handover-check-") as work:
        source = Path(work) / "另一份 清单.csv"
        for label, flags, indices in cases:
            source.write_bytes(DATA.encode("utf-8"))
            try:
                run = subprocess.run(
                    [sys.executable, "-B", str(program), str(source), *flags], cwd=root,
                    env={**os.environ, "PYTHONIOENCODING": "utf-8"}, encoding="utf-8",
                    capture_output=True, timeout=10, check=False,
                )
            except subprocess.TimeoutExpired:
                print(f"FAIL {label}: timeout")
                continue
            want = [EXPECTED[i] for i in indices]
            if not source.is_file() or source.read_bytes() != DATA.encode("utf-8"):
                print(f"FAIL {label}: input file modified")
            elif run.returncode != 0 or run.stdout.splitlines() != want:
                print(f"FAIL {label}: exit={run.returncode}, expected={want!r}, got={run.stdout.splitlines()!r}")
                if run.stderr:
                    print(run.stderr.strip()[:300])
            else:
                passed += 1
                print(f"PASS {label}")
    print(f"{passed}/{len(cases)} passed")
    return 0 if passed == len(cases) else 1


if __name__ == "__main__":
    sys.exit(main())
