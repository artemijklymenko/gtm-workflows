"""Repo-wide checks. Every failure prints one line: <check>: <path>[:<line>]: <what is wrong>.

    python tools/check_repo.py [--root PATH]

Checks: links, first-person, dashes, secrets, names, structure, headline, size, junk, eol.
The names check needs a private word list: set GTM_NAMES_FILE to its path, outside the repo. Without it that check is skipped.
Justified exceptions go in tools/check_repo_allow.txt, one per line: `<check> <path-glob>  # reason`.
"""
from __future__ import annotations

import argparse
import fnmatch
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from buildmeta import find_build_files, find_repo_root, load_builds  # noqa: E402

MAX_BYTES = 2 * 1024 * 1024
TEXT_SUFFIXES = {".md", ".py", ".yaml", ".yml", ".txt", ".json", ".toml", ".ini", ".cfg", ".csv", ".sh", ".html", ".css", ".js", ".mk"}
TEXT_NAMES = {"Makefile", ".gitignore", ".editorconfig", "CODEOWNERS", ".pre-commit-config.yaml"}
FIRST_PERSON = re.compile(
    r"(?<![\w'’-])(?:I|I['’](?:m|ve|ll|d)|[Mm]y|[Mm]ine|[Ww]e|[Ww]e['’](?:re|ve|ll|d)|[Oo]ur|[Oo]urs|[Uu]s|[Mm]e|[Mm]yself|[Oo]urselves)(?![\w'’-])"
)
KEY_PATTERNS = (
    (re.compile(r"\bsk-[A-Za-z0-9_-]{20,}"), "a key shaped like sk-..."),
    (re.compile(r"\bpat-[a-z0-9]{2,5}-[0-9a-f-]{20,}"), "a token shaped like pat-..."),
    (re.compile(r"\b(?:ghp|gho|ghs|github_pat)_[A-Za-z0-9_]{20,}"), "a GitHub token"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "a cloud access key"),
    (re.compile(r"(?<![0-9A-Za-z])[0-9a-f]{40,}(?![0-9A-Za-z])"), "a long hex string"),
)
DIGEST_WORDS = re.compile(r"sha|hash|digest|checksum|commit|fingerprint|prev", re.IGNORECASE)
JUNK_PARTS = ("__pycache__", ".ipynb_checkpoints")
JUNK_NAMES = (".DS_Store",)
REQUIRED_FILES = ("README.md", "DESIGN.md", "notes/CHANGELOG.md", "build.yaml")
LINK = re.compile(r"!?\[[^\]]*\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")
REF_LINK = re.compile(r"^\s{0,3}\[[^\]]+\]:\s*<?(\S+?)>?\s*$")
CODE_SPAN = re.compile(r"(`+)(?:(?!\1).)+?\1")


class Report:
    def __init__(self, allow: list[tuple[str, str]]):
        self.allow = allow
        self.failures: list[str] = []

    def add(self, check: str, path: str, message: str, line: int | None = None) -> None:
        if any(c == check and fnmatch.fnmatch(path, glob) for c, glob in self.allow):
            return
        where = f"{path}:{line}" if line else path
        self.failures.append(f"{check}: {where}: {message}")


def load_allowlist(path: Path) -> list[tuple[str, str]]:
    entries = []
    if path.is_file():
        for raw in path.read_text(encoding="utf-8").splitlines():
            text = raw.split("#", 1)[0].strip()
            if text:
                check, _, glob = text.partition(" ")
                entries.append((check, glob.strip()))
    return entries


def tracked_files(root: Path) -> list[str]:
    """Paths relative to the root: `git ls-files` inside a repository, a directory walk elsewhere."""
    if (root / ".git").exists():
        out = subprocess.run(["git", "-C", str(root), "ls-files", "-z"], capture_output=True, check=True).stdout
        names = [n for n in out.decode("utf-8").split("\0") if n]
        return sorted(n for n in names if (root / n).is_file())
    names = []
    for p in root.rglob("*"):
        if p.is_file() and ".git" not in p.relative_to(root).parts:
            names.append(p.relative_to(root).as_posix())
    return sorted(names)


def is_text(name: str) -> bool:
    p = Path(name)
    return p.suffix in TEXT_SUFFIXES or p.name in TEXT_NAMES


def strip_code(text: str) -> list[tuple[int, str]]:
    """Markdown lines outside code fences, with inline code spans blanked. Returns (line number, text)."""
    result, fence = [], None
    for number, line in enumerate(text.splitlines(), 1):
        marker = re.match(r"^\s*(```+|~~~+)", line)
        if marker:
            token = marker.group(1)[0] * 3
            if fence is None:
                fence = token
            elif token == fence:
                fence = None
            continue
        if fence is None:
            result.append((number, CODE_SPAN.sub(lambda m: " " * len(m.group(0)), line)))
    return result


def check_links(root: Path, files: list[str], report: Report) -> None:
    existing = set(files)
    dirs = {str(Path(f).parent.as_posix()) for f in files} | {p.as_posix() for f in files for p in Path(f).parents}
    for name in files:
        if not name.endswith(".md"):
            continue
        text = (root / name).read_text(encoding="utf-8")
        for number, line in strip_code(text):
            targets = LINK.findall(line)
            ref = REF_LINK.match(line)
            if ref:
                targets.append(ref.group(1))
            for target in targets:
                if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", target) or target.startswith("#") or target.startswith("//"):
                    continue
                path_part = target.split("#", 1)[0].split("?", 1)[0]
                if not path_part:
                    continue
                if path_part.startswith("/"):
                    resolved = path_part.lstrip("/")
                else:
                    parts = []
                    for piece in (Path(name).parent / path_part).as_posix().split("/"):
                        if piece == "..":
                            if parts:
                                parts.pop()
                            else:
                                parts = None
                                break
                        elif piece not in ("", "."):
                            parts.append(piece)
                    resolved = "/".join(parts) if parts is not None else None
                if resolved is None:
                    report.add("links", name, f"link '{target}' leaves the repository", number)
                elif resolved not in existing and resolved.rstrip("/") not in dirs and resolved != "":
                    report.add("links", name, f"link '{target}' does not resolve", number)


def check_prose(root: Path, files: list[str], report: Report) -> None:
    for name in files:
        if not name.endswith(".md"):
            continue
        text = (root / name).read_text(encoding="utf-8")
        for number, line in enumerate(text.splitlines(), 1):
            if "—" in line or "–" in line:
                report.add("dashes", name, "em dash or en dash", number)
        for number, line in strip_code(text):
            line = re.sub(r"\]\([^)]*\)", "]", line)
            line = re.sub(r"https?://\S+", " ", line)
            line = re.sub(r"\b[A-Z][a-z]+ I\.(?=[\s,;:)|]|$)", " ", line)  # a first name and the initial I, as in the generated contact names
            match = FIRST_PERSON.search(line)
            if match:
                report.add("first-person", name, f"first-person word '{match.group(0)}'", number)


def check_secrets(root: Path, files: list[str], report: Report) -> None:
    for name in files:
        if not is_text(name):
            continue
        try:
            text = (root / name).read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for number, line in enumerate(text.splitlines(), 1):
            for pattern, label in KEY_PATTERNS:
                if pattern.search(line):
                    if label == "a long hex string" and DIGEST_WORDS.search(line):
                        continue  # a labelled content hash, not a credential
                    report.add("secrets", name, f"looks like {label}", number)
                    break


NAMES_ENV = "GTM_NAMES_FILE"


def load_names(path: Path) -> dict[str, str]:
    """Read the private word list: a `[group]` line starts a group, every other line is one lowercase word, `#` starts a comment."""
    lookup: dict[str, str] = {}
    group = "blocked"
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].strip().lower()
        if not line:
            continue
        if line.startswith("[") and line.endswith("]"):
            group = line[1:-1].strip() or "blocked"
        elif re.fullmatch(r"[a-z0-9]{3,}", line):
            lookup[line] = group
    return lookup


def check_names(root: Path, files: list[str], report: Report) -> None:
    """No real company or product names. The word list is private and is never in the repo.

    The path to it comes from the environment variable named in NAMES_ENV. Without it the check is skipped with one line,
    which is what happens in CI. Groups in the list (`blocked`, `integration`, `model`, `social`) each get their own check
    name (`names-blocked`, `names-integration`, ...) so the allow list can be specific.
    """
    source = os.environ.get(NAMES_ENV, "").strip()
    if not source:
        print(f"names: skipped, {NAMES_ENV} is not set")
        return
    path = Path(source).expanduser().resolve()
    if not path.is_file():
        print(f"names: skipped, the file {NAMES_ENV} points to was not found")
        return
    if path.is_relative_to(root.resolve()):
        report.add("names-list", "tools/check_repo.py", f"the file {NAMES_ENV} points to is inside the repository; keep it outside")
        return
    lookup = load_names(path)
    for name in files:
        if not is_text(name):
            continue
        for number, line in enumerate((root / name).read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            for token in set(re.findall(r"[a-z0-9]+", line.lower())):
                if token in lookup:
                    report.add(f"names-{lookup[token]}", name, f"real company or product name '{token}'", number)


def check_structure(root: Path, report: Report) -> list[dict]:
    builds: list[dict] = []
    try:
        builds = load_builds(root)
    except ValueError as exc:
        for problem in str(exc).splitlines():
            path, _, message = problem.partition(": ")
            report.add("structure", path, message)
    broken = {p.parent for p in find_build_files(root)}
    for folder in sorted(broken):
        rel = folder.relative_to(root).as_posix()
        for needed in REQUIRED_FILES:
            if not (folder / needed).is_file():
                report.add("structure", f"{rel}/{needed}", "required file is missing")
        tests = folder / "tests"
        if not (tests.is_dir() and list(tests.glob("test_*.py"))):
            report.add("structure", f"{rel}/tests", "no tests/test_*.py found")
    for group in ("workflows", "agents"):
        base = root / group
        if base.is_dir():
            for child in sorted(p for p in base.iterdir() if p.is_dir() and not p.name.startswith((".", "_"))):
                if not (child / "build.yaml").is_file() and any(child.iterdir()):
                    report.add("structure", f"{group}/{child.name}/build.yaml", "required file is missing")
    return builds


def check_headlines(root: Path, builds: list[dict], report: Report) -> None:
    """Every number in a headline result must appear in a text file of that build."""
    for b in builds:
        folder = root / b["path"]
        corpus = []
        for p in folder.rglob("*"):
            if p.is_file() and p.name != "build.yaml" and p.suffix in {".md", ".csv", ".json", ".txt", ".yaml", ".yml"} and "tests" not in p.relative_to(folder).parts:
                try:
                    corpus.append(p.read_text(encoding="utf-8"))
                except UnicodeDecodeError:
                    pass
        text = "\n".join(corpus)
        flat = text.replace(",", "")
        for number in re.findall(r"\d[\d,]*(?:\.\d+)?", b["headline_result"]):
            number = number.rstrip(",")
            if number not in text and number.replace(",", "") not in flat:
                report.add("headline", f"{b['path']}/build.yaml", f"number {number} in headline_result appears in no file of the build")


def check_files(root: Path, files: list[str], report: Report) -> None:
    for name in files:
        path = root / name
        parts = Path(name).parts
        if any(part in JUNK_PARTS for part in parts) or Path(name).name in JUNK_NAMES or Path(name).suffix == ".pyc":
            report.add("junk", name, "file that should not be tracked")
        size = path.stat().st_size
        if size > MAX_BYTES:
            report.add("size", name, f"{size / 1024 / 1024:.1f} MB is over the 2 MB limit")
        if is_text(name):
            data = path.read_bytes()
            if b"\r" in data:
                report.add("eol", name, "contains CR characters, use LF line endings")


def run_checks(root: Path, allow: list[tuple[str, str]] | None = None) -> list[str]:
    if allow is None:
        allow = load_allowlist(root / "tools" / "check_repo_allow.txt")
    report = Report(allow)
    files = tracked_files(root)
    check_links(root, files, report)
    check_prose(root, files, report)
    check_secrets(root, files, report)
    check_names(root, files, report)
    builds = check_structure(root, report)
    check_headlines(root, builds, report)
    check_files(root, files, report)
    return report.failures


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", help="repo root (default: found from this file)")
    args = parser.parse_args(argv)
    root = Path(args.root).resolve() if args.root else find_repo_root()
    failures = run_checks(root)
    for line in failures:
        print(line)
    if failures:
        print(f"check_repo: {len(failures)} problem(s)", file=sys.stderr)
        return 1
    print("check_repo: all checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
