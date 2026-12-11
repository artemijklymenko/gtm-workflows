"""One command rebuilds the inputs, the pack and the reports: python workflows/funnel-reporting/run.py"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from funnelpack import config, dataset, freshness, gen_spend, load, validation, writer  # noqa: E402
from funnelpack.facts import ConsistencyError  # noqa: E402


def main(build_dir=None, quiet=False, root=None):
    """Run everything. Returns the summary figures. Raises nothing the person cannot read: see the except branch in __main__."""
    build_dir = Path(build_dir) if build_dir else HERE
    cfg = config.load_config(HERE / "config.yaml")
    root = Path(root) if root else config.find_root(HERE)
    gen_spend.generate(root, build_dir, cfg)
    ds = dataset.build(root, build_dir, cfg, spend_path=build_dir / "inputs" / "channel_spend_monthly.csv")
    pack = writer.write_all(ds, build_dir)
    validation.write(ds, pack, root, build_dir)
    summary = pack.summary()
    if not quiet:
        for k, v in summary.items():
            print("%s: %s" % (k, v))
    return summary


def cli(build_dir=None, root=None):
    """Run and turn the expected failures into one plain line and exit code 2."""
    try:
        main(build_dir=build_dir, root=root)
    except (load.InputError, freshness.StaleData, ConsistencyError) as e:
        print("STOPPED: %s" % e)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(cli())
