"""Source scan of one agent folder: forbidden folder reads, fence use, requests built by joining strings.

Uses the syntax tree, so comments and docstrings never count and a step that is merely called "answer" is not
a folder read. Protects against: an agent whose run-time code reads its own answer key or eval cases.
Does not protect against: a path built from pieces at run time, or code outside the agent folder.
"""
import ast
import fnmatch
import re
from pathlib import Path

PATH_CALLS = {"Path", "PurePath", "join", "joinpath", "open", "read_text", "read_bytes", "glob", "rglob", "exists", "is_dir", "is_file", "iterdir"}


def _py_files(folder, skip_dirs):
    out = []
    for p in sorted(Path(folder).rglob("*.py")):
        rel = p.relative_to(folder).parts
        if any(part in skip_dirs for part in rel[:-1]):
            continue
        out.append(p)
    return out


def _exempt(path, patterns):
    return any(fnmatch.fnmatch(path.stem, pat) for pat in patterns)


def _docstring_nodes(tree):
    ids = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                ids.add(id(first.value))
    return ids


def _names_folder(value, folders):
    """True when a string is a path that starts at, or goes through, one of the folders."""
    v = value.strip().replace("\\", "/")
    for f in folders:
        if v == f or v.startswith(f + "/") or v.endswith("/" + f) or ("/" + f + "/") in v:
            return True
    return False


def _folder_reads(tree, folders):
    docs = _docstring_nodes(tree)
    hits = []
    for node in ast.walk(tree):
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
            for side in (node.left, node.right):
                if isinstance(side, ast.Constant) and isinstance(side.value, str) and _names_folder(side.value, folders):
                    hits.append((node.lineno, side.value))
        elif isinstance(node, ast.Call):
            fn = node.func
            name = fn.attr if isinstance(fn, ast.Attribute) else getattr(fn, "id", "")
            if name in PATH_CALLS:
                for arg in node.args:
                    if isinstance(arg, ast.Constant) and isinstance(arg.value, str) and _names_folder(arg.value, folders):
                        hits.append((node.lineno, arg.value))
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docs:
            if re.search(r"(?:^|/)(?:%s)/" % "|".join(re.escape(f) for f in folders), node.value):
                hits.append((node.lineno, node.value[:60]))
    return sorted(set(hits))


def _fence_names(tree, markers):
    docs = _docstring_nodes(tree)
    for node in ast.walk(tree):
        text = None
        if isinstance(node, ast.Name):
            text = node.id
        elif isinstance(node, ast.Attribute):
            text = node.attr
        elif isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            text = node.name
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docs:
            text = node.value
        if text and any(m.lower() in text.lower() for m in markers):
            return True
    return False


def _joined_requests(tree):
    hits = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "run":
            for kw in node.keywords:
                if kw.arg == "user":
                    v = kw.value
                    if isinstance(v, ast.JoinedStr) or (isinstance(v, ast.BinOp) and isinstance(v.op, (ast.Add, ast.Mod))):
                        hits.append(node.lineno)
    return hits


def _imports_shared(tree, library="agentkit"):
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module and node.module.split(".")[0] == library:
            return True
        if isinstance(node, ast.Import) and any(a.name.split(".")[0] == library for a in node.names):
            return True
    return False


def _imported_names(tree):
    """The last part of every module and every imported name, so 'from .validate import x' and 'from . import validate' both give 'validate'."""
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            if node.module:
                names.add(node.module.split(".")[-1])
            names |= {a.name.split(".")[-1] for a in node.names}
        elif isinstance(node, ast.Import):
            names |= {a.name.split(".")[-1] for a in node.names}
    return names


def _modules_to_scan(parsed, patterns):
    """The files whose reads count: every file not exempt by name, plus any exempt file that a file already in the set imports.

    run.py and the modules that generate, validate or report may read the answer folders, but a pipeline module that
    imports one of them pulls it into run time, so it is scanned too. This repeats until nothing new is pulled in.
    """
    chosen = {p for p in parsed if not _exempt(p, patterns)}
    while True:
        imported = set()
        for p in chosen:
            imported |= _imported_names(parsed[p])
        pulled = {p for p in parsed if p not in chosen and p.stem in imported}
        if not pulled:
            return chosen
        chosen |= pulled


def scan_agent(folder, policy, extra_folders=()):
    """Return a dict: forbidden_reads, unparseable, fence_used, joined_requests, shared_library, files_scanned."""
    folder = Path(folder)
    folders = sorted(set(policy["forbidden_folders"]) | {f.strip("/") for f in extra_folders if f.strip("/")})
    res = {"forbidden_reads": [], "unparseable": [], "fence_used": False, "joined_requests": [], "shared_library": False, "files_scanned": 0}
    parsed = {}
    for p in _py_files(folder, set(policy["skip_dirs"])):
        try:
            parsed[p] = ast.parse(p.read_text(encoding="utf-8"))
        except (SyntaxError, UnicodeDecodeError, ValueError) as e:
            res["unparseable"].append(f"{p.relative_to(folder).as_posix()}: {type(e).__name__}")
    scanned = _modules_to_scan(parsed, policy["key_reader_patterns"])
    for p, tree in parsed.items():
        rel = p.relative_to(folder).as_posix()
        res["files_scanned"] += 1
        if _imports_shared(tree):
            res["shared_library"] = True
        if _fence_names(tree, policy["fence_markers"]):
            res["fence_used"] = True
        for line in _joined_requests(tree):
            res["joined_requests"].append(f"{rel}:{line}")
        if p in scanned:
            for line, text in _folder_reads(tree, folders):
                res["forbidden_reads"].append(f"{rel}:{line}: {text}")
    return res
