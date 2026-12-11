import shutil
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent.parent
ROOT = HERE.parent.parent


def fresh_build(tmp_path):
    """A temporary build folder with the real playbook and config, and generated inputs."""
    from redline import gen_contracts
    b = Path(tmp_path)
    for n in ("playbook.yaml", "config.yaml"):
        shutil.copy(HERE / n, b / n)
    cfg = yaml.safe_load((b / "config.yaml").read_text())
    gen_contracts.generate_inputs(b, ROOT, cfg)
    return b, cfg
