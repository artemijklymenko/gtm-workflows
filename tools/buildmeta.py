"""Shared reading and validation of build.yaml files. Standard library plus PyYAML."""
from __future__ import annotations

import re
from pathlib import Path

import yaml

GROUPS = ("workflows", "agents")
LIBRARY_GROUP = "library"  # a shared package at the repo root, such as agentkit/
THEMES = (
    "Planning and pay",
    "Leads and pipeline",
    "Quote to cash",
    "Customers and partners",
    "Systems and governance",
)
REQUIRED = ("name", "title", "group", "theme", "question", "summary", "headline_result", "teams", "systems", "run", "test")
CI_KEYS = {"extra_steps": list, "timeout_minutes": int, "run_from_folder": bool, "skip_diff_check": bool}
NAME_RE = re.compile(r"^[a-z][a-z0-9]*(-[a-z0-9]+)*$")


def find_repo_root(start: Path | str | None = None) -> Path:
    """Walk up from `start` (default: this file) to the folder that holds data/out/accounts.csv."""
    here = Path(start or __file__).resolve()
    for folder in [here, *here.parents]:
        if (folder / "data" / "out" / "accounts.csv").is_file():
            return folder
    raise FileNotFoundError("repo root not found: no parent folder holds data/out/accounts.csv")


def find_build_files(root: Path) -> list[Path]:
    """Every <group>/<name>/build.yaml under the repo root, plus a shared library's <name>/build.yaml at the root."""
    found = []
    for group in GROUPS:
        base = root / group
        if base.is_dir():
            found.extend(sorted(base.glob("*/build.yaml")))
    for candidate in sorted(root.glob("*/build.yaml")):
        if candidate.parent.name not in GROUPS and not candidate.parent.name.startswith("."):
            found.append(candidate)
    return sorted(found)


def _command_script(command: str) -> str | None:
    """The script path in `python <script> ...`, or None when the command runs a module."""
    parts = command.split()
    if len(parts) >= 2 and parts[0] == "python" and not parts[1].startswith("-"):
        return parts[1]
    return None


def validate(meta: object, folder: Path, root: Path) -> list[str]:
    """Return a list of problems with one build.yaml (empty when it is fine)."""
    if not isinstance(meta, dict):
        return ["build.yaml must be a mapping of keys to values"]
    errors = []
    for key in REQUIRED:
        if key not in meta:
            errors.append(f"missing key '{key}'")
    allowed = set(REQUIRED) | {"ci", "ai_step", "featured", "sample"}
    for key in meta:
        if key not in allowed:
            errors.append(f"unknown key '{key}'")
    if errors:
        return errors
    for key in ("name", "title", "group", "theme", "question", "summary", "headline_result", "run", "test"):
        if not isinstance(meta[key], str) or not meta[key].strip():
            errors.append(f"'{key}' must be a non-empty string")
    if errors:
        return errors
    if meta["name"] != folder.name:
        errors.append(f"name '{meta['name']}' must equal the folder name '{folder.name}'")
    if not NAME_RE.match(meta["name"]):
        errors.append(f"name '{meta['name']}' must be lower-case words joined by hyphens")
    if folder.parent == root:
        if meta["group"] != LIBRARY_GROUP:
            errors.append(f"a build at the repo root must have group '{LIBRARY_GROUP}'")
    elif meta["group"] not in GROUPS:
        errors.append(f"group '{meta['group']}' must be one of {', '.join(GROUPS)}")
    elif folder.parent.name != meta["group"]:
        errors.append(f"group '{meta['group']}' does not match the parent folder '{folder.parent.name}'")
    if meta["theme"] not in THEMES:
        errors.append(f"theme '{meta['theme']}' must be one of: {'; '.join(THEMES)}")
    words = len(meta["title"].split())
    if not 2 <= words <= 5:
        errors.append(f"title has {words} words, must have 2 to 5")
    if len(meta["summary"].split()) > 30:
        errors.append(f"summary has {len(meta['summary'].split())} words, at most 30")
    for key in ("question", "summary", "headline_result"):
        if "\n" in meta[key].strip():
            errors.append(f"'{key}' must be one line")
    for key in ("teams", "systems"):
        value = meta[key]
        if not isinstance(value, list) or not value or not all(isinstance(v, str) and v.strip() for v in value):
            errors.append(f"'{key}' must be a non-empty list of strings")
    rel = folder.relative_to(root).as_posix()
    for key in ("run", "test"):
        command = meta[key]
        if not command.startswith("python "):
            errors.append(f"'{key}' must start with 'python ': {command!r}")
        elif rel not in command:
            errors.append(f"'{key}' must refer to the build path '{rel}': {command!r}")
    script = _command_script(meta["run"])
    if script and not (root / script).is_file():
        errors.append(f"run command refers to a script that does not exist: {script}")
    if "ai_step" in meta and not isinstance(meta["ai_step"], bool):
        errors.append("'ai_step' must be true or false")
    if "featured" in meta and (isinstance(meta["featured"], bool) or not isinstance(meta["featured"], int) or meta["featured"] < 1):
        errors.append("'featured' must be a whole number from 1, its place on the front page")
    sample = meta.get("sample")
    if sample is not None:
        if not isinstance(sample, dict) or set(sample) != {"label", "path"} or not all(isinstance(v, str) and v.strip() for v in sample.values()):
            errors.append("'sample' must have a 'label' and a 'path', both text")
        elif len(sample["label"].split()) > 5:
            errors.append("'sample' label must be five words or fewer")
        elif sample["path"].startswith(("/", "..")) or not (folder / sample["path"]).exists():
            errors.append(f"'sample' path '{sample['path']}' was not found in the build folder")
    ci = meta.get("ci")
    if ci is not None:
        if not isinstance(ci, dict):
            errors.append("'ci' must be a mapping")
        else:
            for key, value in ci.items():
                if key not in CI_KEYS:
                    errors.append(f"unknown ci key '{key}'")
                elif not isinstance(value, CI_KEYS[key]) or (CI_KEYS[key] is int and isinstance(value, bool)):
                    errors.append(f"ci key '{key}' must be {CI_KEYS[key].__name__}")
            steps = ci.get("extra_steps")
            if isinstance(steps, list) and not all(isinstance(s, str) and s.strip() for s in steps):
                errors.append("ci.extra_steps must be a list of non-empty strings")
    return errors


def load_builds(root: Path) -> list[dict]:
    """Load and validate every build.yaml. Raises ValueError listing every problem found."""
    builds, problems = [], []
    for path in find_build_files(root):
        folder = path.parent
        try:
            meta = yaml.safe_load(path.read_text(encoding="utf-8"))
        except yaml.YAMLError as exc:
            problems.append(f"{path.relative_to(root)}: not valid YAML ({str(exc).splitlines()[0]})")
            continue
        errors = validate(meta, folder, root)
        if errors:
            problems.extend(f"{path.relative_to(root)}: {e}" for e in errors)
            continue
        meta = dict(meta)
        meta["path"] = folder.relative_to(root).as_posix()
        builds.append(meta)
    if problems:
        raise ValueError("\n".join(problems))
    names = [b["name"] for b in builds]
    dupes = sorted({n for n in names if names.count(n) > 1})
    if dupes:
        raise ValueError("duplicate build names: " + ", ".join(dupes))
    places = [b["featured"] for b in builds if "featured" in b]
    clashes = sorted({p for p in places if places.count(p) > 1})
    if clashes:
        raise ValueError("two builds share a 'featured' place: " + ", ".join(str(p) for p in clashes))
    return builds


def has_ai_step(build: dict) -> bool:
    """True when the build has a model step. `ai_step` in build.yaml wins; otherwise agents have one and the rest do not."""
    return bool(build.get("ai_step", build["group"] == "agents"))
