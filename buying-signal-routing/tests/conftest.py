import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pytest  # noqa: E402

from routing.config import load_config  # noqa: E402
from routing.generate import generate  # noqa: E402


@pytest.fixture(scope="session")
def cfg():
    return load_config()


@pytest.fixture(scope="session")
def generated(tmp_path_factory):
    """One full generation into a temporary folder, so tests do not depend on the committed files."""
    base = tmp_path_factory.mktemp("gen")
    inputs, answer = base / "inputs", base / "answer"
    rows, truth = generate(out_inputs=inputs, out_answer=answer)
    return {"inputs": inputs, "answer": answer, "rows": rows, "truth": truth}


@pytest.fixture(scope="session")
def full_run(cfg, generated):
    from routing.context import load_context, read_signal_rows
    from routing.pipeline import run_pipeline
    ctx = load_context(cfg, inputs_dir=generated["inputs"])
    raw = read_signal_rows(cfg, inputs_dir=generated["inputs"])
    return {"ctx": ctx, "raw": raw, "result": run_pipeline(ctx, raw, cfg), "truth": generated["truth"]}
