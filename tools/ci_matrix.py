"""Print the GitHub Actions matrix for the build job, from every build.yaml.

    python tools/ci_matrix.py            JSON on one line: {"include": [...]}
    python tools/ci_matrix.py --pretty   the same, indented
    python tools/ci_matrix.py --names    the build names on one line (used by the Makefile)
    python tools/ci_matrix.py --commands test|run [--only NAME]
                                         shell lines for the local Makefile: one per build, run from the repo root

Each entry has: name, path, install, test, run, extra_steps (newline-joined, may be empty),
workdir ("." unless ci.run_from_folder), timeout_minutes, skip_diff_check.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from buildmeta import find_repo_root, load_builds  # noqa: E402

DEFAULT_TIMEOUT = 30


def relative_to_folder(command: str, path: str) -> str:
    """Rewrite a repo-root command so it runs from inside the build folder."""
    command = command.replace(path + "/", "")
    return re.sub(rf"(?<![\w/.-]){re.escape(path)}(?![\w/-])", ".", command)


def entry(build: dict) -> dict:
    ci = build.get("ci") or {}
    path = build["path"]
    in_folder = bool(ci.get("run_from_folder", False))
    test, run = build["test"], build["run"]
    steps = list(ci.get("extra_steps", []))
    if in_folder:
        test, run = relative_to_folder(test, path), relative_to_folder(run, path)
        steps = [relative_to_folder(s, path) for s in steps]
    return {
        "name": build["name"],
        "path": path,
        "install": f"pip install -r {path}/requirements.txt",
        "test": test,
        "run": run,
        "extra_steps": "\n".join(steps),
        "workdir": path if in_folder else ".",
        "timeout_minutes": int(ci.get("timeout_minutes", DEFAULT_TIMEOUT)),
        "skip_diff_check": bool(ci.get("skip_diff_check", False)),
    }


def build_matrix(root: Path) -> dict:
    return {"include": [entry(b) for b in sorted(load_builds(root), key=lambda b: b["name"])]}


def shell_lines(matrix: dict, kind: str, only: str | None = None) -> list[str]:
    """One shell line per build for `make test` and `make run`. `run` includes the extra steps."""
    lines = []
    for e in matrix["include"]:
        if only and e["name"] != only:
            continue
        commands = [e["test"]] if kind == "test" else [e["run"], *[c for c in e["extra_steps"].split("\n") if c]]
        for command in commands:
            lines.append(f'(cd "{e["workdir"]}" && {command})')
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", help="repo root (default: found from this file)")
    parser.add_argument("--pretty", action="store_true")
    parser.add_argument("--names", action="store_true")
    parser.add_argument("--commands", choices=("test", "run"))
    parser.add_argument("--only", help="with --commands: a single build name")
    args = parser.parse_args(argv)
    root = Path(args.root).resolve() if args.root else find_repo_root()
    try:
        matrix = build_matrix(root)
    except (ValueError, FileNotFoundError) as exc:
        print(f"ci_matrix: {exc}", file=sys.stderr)
        return 1
    if args.names:
        print(" ".join(e["name"] for e in matrix["include"]))
        return 0
    if args.commands:
        lines = shell_lines(matrix, args.commands, args.only)
        if args.only and not lines:
            print(f"ci_matrix: no build named {args.only}", file=sys.stderr)
            return 1
        print("\n".join(lines))
        return 0
    print(json.dumps(matrix, indent=2 if args.pretty else None, separators=None if args.pretty else (",", ":")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
