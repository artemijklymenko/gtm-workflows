"""Start the server over stdio. Usage: DEALASSIST_CALLER=R04 python agents/deal-assistant-mcp/serve.py"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
for p in (str(HERE), str(HERE.parents[1])):
    if p not in sys.path:
        sys.path.insert(0, p)

from dealassist.server import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
