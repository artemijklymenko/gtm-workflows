"""One shared run of the model on the committed data, for tests that need the real analysis."""
import os

from segcov import pipeline

_CACHE = {}


def real_run():
    if "res" not in _CACHE:
        _CACHE["res"] = pipeline.run_all(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "config.yaml"), null_runs=1, sens_runs=2)
    return _CACHE["res"]
