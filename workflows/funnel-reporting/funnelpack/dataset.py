"""Load every input, check freshness, and build the Context."""
import datetime as dt
from pathlib import Path

from . import freshness, load
from . import spend as spend_mod
from .config import pack_date
from .context import Context


class Dataset:
    pass


def build(root, build_dir, cfg, spend_path=None):
    """Read the shared files and the spend file. Raises InputError or StaleData with a plain message."""
    data = Path(root) / "data" / "out"
    segments = load.load_segments(data / "segments.csv")
    accounts = load.load_accounts(data / "accounts.csv")
    reps = load.load_reps(data / "reps.csv")
    deals, bad = load.load_deals(data / "deals.csv", segments, accounts, as_of=cfg["as_of"],
                                  max_amount=cfg["population"]["max_amount_eur"])
    deals, bad_h = load.attach_history(deals, data / "deal_stage_history.csv")
    snaps = load.snapshot_dates(data / "deal_snapshots_weekly.csv")
    latest_change = max((m.at.date() for d in deals for m in d.history), default=None)
    pdate = pack_date(cfg)
    fresh = freshness.require_fresh(snaps, latest_change, pdate, cfg)

    spend_table, spend_note = None, None
    sp = Path(spend_path) if spend_path else Path(build_dir) / "inputs" / "channel_spend_monthly.csv"
    try:
        spend_table = spend_mod.load_spend(sp, cfg)
    except load.InputError as e:
        spend_note = str(e)

    # coverage as it stood one period ago: the snapshot on the Monday that many days before the pack date
    ds = Dataset()
    ds.cfg = cfg
    ds.segments = segments
    ds.reps = reps
    ds.pack_date = pdate
    ds.fresh = fresh
    ds.quarantined = bad + bad_h + (spend_table.quarantined if spend_table else [])
    ds.anomalies = load.history_anomalies(deals)
    ds.spend_note = spend_note
    ctx = Context(cfg, deals, reps, spend=spend_table)
    ctx.pack_date = pdate
    ds.ctx = ctx
    prior_snap_date = pdate - dt.timedelta(days=7 * 13)
    ds.prior_snapshot_date = prior_snap_date
    ds.prior_snapshot = load.load_snapshot(data / "deal_snapshots_weekly.csv", prior_snap_date) if prior_snap_date in snaps else None
    return ds
