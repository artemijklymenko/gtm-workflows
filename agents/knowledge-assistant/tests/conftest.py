import re

"""Puts the build folder and the repository root on sys.path so `knowassist` and `agentkit` import however pytest starts."""
import sys
from pathlib import Path

BUILD = Path(__file__).resolve().parents[1]
ROOT = BUILD.parents[1]
for p in (str(ROOT), str(BUILD)):
    if p not in sys.path:
        sys.path.insert(0, p)


import pytest  # noqa: E402
from knowassist.config import load_config  # noqa: E402
from knowassist.corpus import load_corpus  # noqa: E402
from knowassist.index import Index  # noqa: E402


@pytest.fixture(scope="session")
def cfg():
    return load_config()


@pytest.fixture(scope="session")
def corpus():
    docs, bad = load_corpus(BUILD / "inputs" / "docs")
    assert not bad
    return docs


@pytest.fixture(scope="session")
def index(corpus, cfg):
    return Index(corpus, cfg)


@pytest.fixture(scope="session")
def pipeline_run(cfg, tmp_path_factory):
    """One full pipeline run into a temporary folder, shared by every test that needs the outputs."""
    from knowassist.pipeline import run_pipeline
    out = tmp_path_factory.mktemp("out")
    summary = run_pipeline(cfg, BUILD, out, say=lambda *a: None)
    return out, summary


# Written back to front so that this file itself contains none of the words it scans for.
FIRST_PERSON = re.compile(r"\b(" + "|".join([chr(73)] + [w[::-1] for w in ("ym", "ew", "ruo", "su", "em")]) + r")\b", re.I)
