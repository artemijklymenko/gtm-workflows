"""Generate every file of the registry: REGISTRY.md, out/registry.json, the three reports and the charts."""
import json
from pathlib import Path

from agentkit.paths import repo_root
from agentreg import charts, gate, registry, reports

HERE = Path(__file__).resolve().parent.parent


def render(root, policy=None):
    """{relative path: text} for every text file, plus the registry dict. Nothing is written."""
    policy = policy or gate.load_policy()
    reg, _, _ = registry.build(root, policy)
    files = {
        "REGISTRY.md": reports.registry_md(reg),
        "out/registry.json": json.dumps(reg, indent=2, sort_keys=True) + "\n",
        "reports/PROMOTION.md": reports.promotion_md(reg, policy),
        "reports/PERMISSIONS.md": reports.permissions_md(reg),
        "reports/RUN_STATS.md": reports.run_stats_md(reg),
    }
    return files, reg


def main(root=None, out_dir=None, quiet=False):
    root = Path(root) if root else repo_root(HERE)
    out_dir = Path(out_dir) if out_dir else HERE
    files, reg = render(root)
    for rel, text in files.items():
        p = out_dir / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    charts.draw_all(reg, out_dir / "reports" / "charts")
    if not quiet:
        s = reg["summary"]
        print(f"registry: {s['agents']} agents, {s['violations']} violations, {s['known_violations']} known, {s['qualify_for_live']} qualify for live")
    return reg
