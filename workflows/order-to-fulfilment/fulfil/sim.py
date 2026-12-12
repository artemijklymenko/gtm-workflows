"""The simulated clock loop. Delivers shop events as they arrive, ticks the pipeline, runs reconciliation and the monitor."""
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

from . import monitor, recon
from .config import FMT, dt
from .inputs import InputError, load, read_lines
from .pipeline import Pipeline
from .store import Store
from .vendor import Vendor


def end_time(cfg):
    d = datetime.strptime(cfg["as_of"], "%Y-%m-%d")
    return d + timedelta(hours=23, minutes=45)


def build(cfg, inputs_dir, out_dir, work_dir, vendor_mode=None, crash_hook=None, plan_override=None, store_name="state.db", vendor_name="vendor.db", blind_lookup=False):
    inp = load(cfg, inputs_dir)
    work = Path(work_dir)
    work.mkdir(parents=True, exist_ok=True)
    plan = plan_override if plan_override is not None else inp["vendor_plan"]
    vendor = Vendor(work / vendor_name, plan, cfg, vendor_mode, cfg["seed"])
    if blind_lookup:
        # negative control only: the vendor answers every "do you have this key" question with no
        vendor.lookup = lambda keys, now: {}
    store = Store(work / store_name)
    pipe = Pipeline(cfg, store, vendor, inp, out_dir, crash_hook)
    return pipe, store, vendor


def run(cfg, inputs_dir, out_dir, work_dir=None, vendor_mode=None, until=None, events=None, pipe=None, start=None, plan_override=None, observe=True, blind_lookup=False):
    """Runs the whole window. Returns (pipeline, store, vendor, info). `events` can replace the event file (a list of raw lines)."""
    raw = events if events is not None else read_lines(Path(inputs_dir) / "order_events.jsonl")
    raw = [l for l in raw if l.strip()]
    tmp = None
    if pipe is None:
        if work_dir is None:
            tmp = tempfile.TemporaryDirectory()
            work_dir = tmp.name
        pipe, store, vendor = build(cfg, inputs_dir, out_dir, work_dir, vendor_mode, plan_override=plan_override, blind_lookup=blind_lookup)
    else:
        store, vendor = pipe.s, pipe.vendor
    # arrival order: by received_at where it parses, otherwise at the start so that bad lines are seen
    def when(line):
        try:
            import json
            return json.loads(line)["received_at"]
        except Exception:
            return "0000"
    order = sorted(range(len(raw)), key=lambda i: (when(raw[i]), i))
    pending = [raw[i] for i in order]
    ptr = 0
    now = start or dt(cfg["sim"]["start"])
    end = until or end_time(cfg)
    step = timedelta(minutes=cfg["sim"]["tick_minutes"])
    rh, rm = cfg["sim"]["recon_time"].split(":")
    ev_ptr = {"i": 0}
    info = {"ticks": 0}
    skip = 0
    while now <= end:
        while ptr < len(pending) and when(pending[ptr]) <= now.strftime(FMT):
            pipe.ingest(pending[ptr], now)
            ptr += 1
        pipe.tick(now)
        if observe and now.hour == int(rh) and now.minute == int(rm):
            recon.run(cfg, store, vendor, now)
        if observe and (now.minute == 0 and now.hour % max(1, cfg["monitor"]["eval_minutes"] // 60) == 0 or cfg["monitor"]["eval_minutes"] < 60):
            monitor.evaluate(cfg, store, now)
        now += step
        info["ticks"] += 1
    info["end"] = now
    info["undelivered"] = len(pending) - ptr
    info["tmp"] = tmp
    return pipe, store, vendor, info
