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


# A stand-in with the same call shape as the SDK client. No network.
from types import SimpleNamespace  # noqa: E402

FAKE_KEY = "sk-test-0123456789abcdef"


def reply(text, in_tokens=10, out_tokens=5):
    return SimpleNamespace(content=[SimpleNamespace(type="text", text=text)], usage=SimpleNamespace(input_tokens=in_tokens, output_tokens=out_tokens),
                           stop_reason="end_turn")


class StubSDK:
    def __init__(self, response):
        self.response = response
        self.requests = []
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **kw):
        self.requests.append(kw)
        return self.response
