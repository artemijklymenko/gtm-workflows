import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent.parent
ROOT = HERE.parent.parent
for p in (str(ROOT), str(HERE), str(Path(__file__).resolve().parent)):
    if p not in sys.path:
        sys.path.insert(0, p)


@pytest.fixture(scope="session")
def built(tmp_path_factory):
    """Generated inputs and one baseline pipeline run in a temporary folder."""
    import yaml
    from helpers import fresh_build
    from redline import approvals, pipeline
    from redline.context import load_deal_table
    b, cfg = fresh_build(tmp_path_factory.mktemp("build"))
    result = pipeline.run_pipeline(b, ROOT, cfg=cfg)
    demo = approvals.run_approvals(result["out_dir"], result["reviews"], result["playbook"], load_deal_table(ROOT), cfg, result["template"])
    return {"build": b, "cfg": cfg, "result": result, "demo": demo}


@pytest.fixture(scope="session")
def cases():
    import yaml
    return yaml.safe_load((HERE / "evals" / "cases.yaml").read_text())
