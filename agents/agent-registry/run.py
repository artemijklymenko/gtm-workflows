"""One command: python agents/agent-registry/run.py

Reads every agents/*/agent.yaml and the evidence beside it, then rewrites the registry, the reports and the charts."""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent.parent))

from agentreg.build import main  # noqa: E402

if __name__ == "__main__":
    main()
