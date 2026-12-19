"""Step rollup_check: read only. Does each of the 10 rollups return what its definition says?

The API does not show a rollup's aggregation or source property (discovery/rollups.json), so the only proof is the
value. For every seeded quote this step reads the 10 rollup values, reads the line items that are really associated
with the quote (from HubSpot, not from the state file), and works out the expected value as sum, max or min of the
source line property. If a rollup does not match, it also says which other line property would have given the value
it returned. It also reads the quotes that have no associated line, to show what a rollup returns with no lines.
GET only. Writes results/ROLLUP_CHECK.md.
"""

import time
from decimal import Decimal, InvalidOperation
from pathlib import Path

from render_formulas import load_policy, render
from seed_cases import build_cases

HERE = Path(__file__).resolve().parent
STATE = HERE / "state"
RESULTS = HERE / "results"
READS = 4
WAIT_SECONDS = 15
ANNUAL = {"nb_line_annual_list", "nb_line_annual_net"}      # rounded to two decimals on each line: sum within half a cent


def dec(value):
    try:
        return Decimal(str(value).strip()) if value not in (None, "") else None
    except InvalidOperation:
        return None


def aggregate(function, values):
    present = [v for v in values if v is not None]
    if not present:
        return None
    return {"sum": sum(present), "max": max(present), "min": min(present)}[function]


def same(a, b, tolerance):
    if a is None or b is None:
        return a is None and b is None
    return abs(a - b) < tolerance if tolerance else a == b


def read(client, obj, record_id, names):
    return client.get(f"/crm/v3/objects/{obj}/{record_id}", params={"properties": ",".join(names)}).get("properties", {})


def linked_lines(client, quote_id):
    reply = client.get(f"/crm/v4/objects/quotes/{quote_id}/associations/line_items")
    return [str(item["toObjectId"]) for item in reply.get("results", [])]


def run(client):
    definitions = render(load_policy())["properties"]
    rollups = [d for d in definitions if d["kind"] == "rollup"]
    line_sources = sorted({d["rollup"]["source_property"] for d in rollups})
    cases, _ = build_cases(load_policy())
    state = __import__("json").loads((STATE / "seed.json").read_text(encoding="utf-8"))["cases"]
    in_list = {c["id"] for c in cases}
    names = [r["name"] for r in rollups]
    stats = {r["name"]: {"checked": 0, "matched": 0, "mismatched": 0, "blank": 0, "expected_values": set(), "wrong": []}
             for r in rollups}
    no_line_rows, problems = [], []
    for case_id, entry in sorted(state.items()):
        quote_id = entry["quote_id"]
        for attempt in range(READS):
            quote = read(client, "quotes", quote_id, names)
            line_ids = linked_lines(client, quote_id)
            lines = [read(client, "line_items", i, line_sources) for i in line_ids]
            blank_with_lines = bool(lines) and any(quote.get(n) in (None, "") for n in names)
            if not blank_with_lines or attempt == READS - 1:
                break
            time.sleep(WAIT_SECONDS)
        if not line_ids:
            no_line_rows.append((case_id, case_id in in_list, {n: quote.get(n) for n in names}))
            continue
        if case_id not in in_list:
            problems.append(f"{case_id}: not in the case list but has {len(line_ids)} associated line(s)")
            continue
        for r in rollups:
            spec, name = r["rollup"], r["name"]
            source = spec["source_property"]
            tolerance = Decimal("0.005") * max(1, len(lines)) if source in ANNUAL else Decimal(0)
            expected = aggregate(spec["function"], [dec(l.get(source)) for l in lines])
            actual = dec(quote.get(name))
            s = stats[name]
            s["checked"] += 1
            s["expected_values"].add(None if expected is None else str(expected))
            if actual is None:
                s["blank"] += 1
            elif same(actual, expected, tolerance):
                s["matched"] += 1
            else:
                s["mismatched"] += 1
                others = [o for o in line_sources if o != source and
                          same(actual, aggregate(spec["function"], [dec(l.get(o)) for l in lines]), 0)]
                s["wrong"].append((case_id, str(actual), str(expected), others))
    out = ["# Rollup check (read only)", "",
           "Expected value = sum, max or min of the source line property over the line items HubSpot reports as associated.", "",
           "| Rollup | Function | Source property | Quotes | Matched | Mismatched | Blank | Distinct expected values |",
           "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for r in rollups:
        s = stats[r["name"]]
        out.append(f"| `{r['name']}` | {r['rollup']['function']} | `{r['rollup']['source_property']}` | {s['checked']} | "
                   f"{s['matched']} | {s['mismatched']} | {s['blank']} | {len(s['expected_values'])} |")
    out += ["", "## Mismatches", ""]
    any_wrong = False
    for r in rollups:
        for case_id, actual, expected, others in stats[r["name"]]["wrong"]:
            any_wrong = True
            out.append(f"- `{r['name']}` on {case_id}: actual {actual}, expected {expected}; "
                       f"equals the same aggregate of: {others if others else 'no other source line property'}")
    out += ["None."] if not any_wrong else []
    out += ["", "## Quotes with no associated line items (what a rollup returns with no lines)", ""]
    for case_id, seeded, values in no_line_rows:
        shown = ", ".join(f"{n}={'blank' if v in (None, '') else v}" for n, v in values.items())
        out.append(f"- {case_id} (in the case list: {seeded}): {shown}")
    out += ["None."] if not no_line_rows else []
    out += ["", "## Other", ""] + ([f"- {p}" for p in problems] or ["None."])
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "ROLLUP_CHECK.md").write_text("\n".join(out) + "\n", encoding="utf-8")
    total = {k: sum(s[k] for s in stats.values()) for k in ("checked", "matched", "mismatched", "blank")}
    print("rollup check:", total, "quotes without lines:", len(no_line_rows))
    for r in rollups:
        s = stats[r["name"]]
        print(f"{r['name']}: matched {s['matched']} of {s['checked']}, mismatched {s['mismatched']}, blank {s['blank']}, "
              f"distinct expected {len(s['expected_values'])}")
