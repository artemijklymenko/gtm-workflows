"""The CI gate. python agents/agent-registry/check.py [--root PATH]

Exit 0 when every agent meets the policy or the violation is named in known_violations. Exit 1 otherwise."""
import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent.parent))

from agentreg import gate  # noqa: E402

from agentkit.paths import repo_root  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=None, help="repository root (default: found from this file)")
    args = ap.parse_args(argv)
    root = Path(args.root) if args.root else repo_root(HERE)
    policy = gate.load_policy()
    evs, violations = gate.check_all(root, policy)
    if not evs:
        print(f"no agent found under {root / 'agents'}: wrong root?")
        return 2
    new, known, stale = gate.split_known(violations, policy)
    for x in known:
        print(f"known: {x.line()}")
    for k in stale:
        print(f"note: known violation {k[0]} / {k[1]} no longer occurs and can be removed from policy.yaml")
    for x in new:
        print(f"VIOLATION: {x.line()}")
    print(f"{len(evs)} agents checked, {len(new)} violations, {len(known)} known.")
    return 1 if new else 0


if __name__ == "__main__":
    raise SystemExit(main())
