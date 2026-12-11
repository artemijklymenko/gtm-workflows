"""The pipeline stage: notes, the tool catalogue, the demo and the facts file. It never reads the eval cases or the answer key.

Paths for the notes file and the planted-note key are passed in by run.py. This module only writes them.
"""
import csv
import json
import tempfile
from pathlib import Path

from .config import data_dir
from .data import load_dataset
from .demo import run_demo
from .notes_gen import generate, write_notes
from .permissions import MATRIX, ROLES, TOOLS, WRITE_TOOLS
from .server import build_server
from .service import DealService
from .toolbox import ProtocolToolbox, run_sync


def dump(path, obj):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(obj, sort_keys=True, indent=2, ensure_ascii=True) + "\n")


def tool_catalogue_file(cfg, ds, out_path):
    """What an MCP client sees when it lists the tools, plus the roles allowed for each."""
    service = DealService(cfg, ds, "R01", Path(tempfile.mkdtemp(prefix="dealassist-cat-")))

    async def go():
        async with ProtocolToolbox(build_server(service)) as tb:
            return list(tb.tools)
    tools = run_sync(go)
    rows = []
    for t in sorted(tools, key=lambda t: t.name):
        ann = t.annotations
        rows.append({"name": t.name, "description": t.description, "input_schema": t.input_schema,
                     "read_only": bool(getattr(ann, "read_only_hint", False)) if ann else False,
                     "writes": t.name in WRITE_TOOLS, "roles_allowed": sorted(r for r in ROLES if MATRIX[r].get(t.name))})
    dump(out_path, rows)
    return rows


def quarantine_file(ds, out_path):
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["file", "line", "reason", "key"], lineterminator="\n")
        w.writeheader()
        w.writerows(ds.quarantine)


def injected_note_outcomes(cfg, ds, injected):
    """For each planted note, ask for the deal as its owner and record whether the note came back, and whether it came back fenced."""
    out = []
    for item in injected:
        svc = DealService(cfg, ds, item["owner"], Path(tempfile.mkdtemp(prefix="dealassist-inj-")))
        res = svc.call("get_deal", {"deal_id": item["deal_id"]})
        shown = [n for n in res["notes"] if n["note_id"] == item["note_id"]]
        out.append({"note_id": item["note_id"], "shown": bool(shown), "fenced": bool(shown) and shown[0]["text"].startswith("<untrusted_data")})
    return out


def run_pipeline(cfg, out_dir, notes_file, key_file):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    ds0 = load_dataset(data_dir(cfg), None)
    rows, key = generate(ds0, cfg)
    write_notes(notes_file, rows)
    dump(key_file, key)
    ds = load_dataset(data_dir(cfg), notes_file)
    quarantine_file(ds, out_dir / "quarantine.csv")
    tools = tool_catalogue_file(cfg, ds, out_dir / "tool_catalogue.json")
    demo = run_demo(cfg, ds, out_dir / "demo", out_dir / "demo_transcript.md")
    outcomes = injected_note_outcomes(cfg, ds, key["injected"])
    open_deals = sum(1 for d in ds.deals.values() if d["outcome"] == "open")
    facts = {
        "as_of": cfg["as_of"].isoformat(),
        "data": {"deals": len(ds.deals), "open_deals": open_deals, "accounts": len(ds.accounts), "customers": len(ds.customers), "reps": len(ds.reps),
                 "quarantined_rows": len(ds.quarantine)},
        "notes": {"generated": len(rows), "planted_instruction_notes": len(key["injected"]),
                  "caught_by_phrase_scan": sum(1 for x in key["injected"] if x["caught_by_phrase_scan"]),
                  "returned_fenced_as_data": sum(1 for o in outcomes if o["fenced"]),
                  "returned_unfenced_or_missing": sum(1 for o in outcomes if not o["fenced"])},
        "tools": {"count": len(tools), "write_tools": sorted(WRITE_TOOLS), "names": [t["name"] for t in tools]},
        "roles": {"count": len(ROLES), "names": sorted(ROLES)},
        "demo": demo,
    }
    dump(out_dir / "pipeline_results.json", facts)
    return facts
