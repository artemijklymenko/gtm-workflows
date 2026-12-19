"""Step compare: read the seeded quotes back and compare HubSpot's calculated values with the engine and the simulator.

Written, NOT run. Read DESIGN.md section 8 (amendment "seed and compare") first. It reads only (GET). It writes
nothing to HubSpot. It writes results/COMPARE.md and exits with an error when the comparison failed.

Two modes, chosen by what exists in the account: FULL compares the 13 line calculations and five quote values;
LINE-ONLY (a quote value property is missing) compares the 13 line calculations only and says so in the first line.
A blank value is re-read a bounded number of times (READS, WAIT_SECONDS). One that stays blank is "not calculated",
never "mismatch".
"""

import json
import time
from decimal import Decimal, InvalidOperation
from pathlib import Path

from client import HubSpotError
from formula_eval import compute_properties, simulate_quote
from quote_mapping import typed_values
from render_formulas import LINE_INPUTS, QUOTE_INPUTS, load_policy, render
from seed_cases import build_cases, case_properties

from routing import route_quote

HERE = Path(__file__).resolve().parent
STATE = HERE / "state"
RESULTS = HERE / "results"
READS = 6                  # the first read plus up to five re-reads
WAIT_SECONDS = 15          # between reads: 75 seconds of waiting at most
QUOTE_VALUES = ["nb_required_approver", "nb_route_outcome", "nb_annual_list", "nb_annual_net", "nb_effective_discount_pct"]
EXACT_TEXT = {"nb_required_approver", "nb_route_outcome"}
WITHIN_HALF_STEP = {"nb_annual_list", "nb_annual_net", "nb_effective_discount_pct", "nb_line_annual_list", "nb_line_annual_net"}
SOURCES = ("engine", "simulator")


# --- The match rule ---------------------------------------------------------------------------------

def half_step(policy):
    """Half of the policy's rounding step: 0.005 for two decimals. A difference of a full step is a mismatch."""
    return Decimal(1).scaleb(-policy["rounding_decimals"]) / 2


def is_blank(value):
    return value is None or str(value).strip() == ""


def to_decimal(value):
    try:
        return Decimal(str(value).strip())
    except InvalidOperation:
        return None


def judge(name, actual, expected, tolerance):
    """Compare one HubSpot value (a string or None) with one expected value. Returns 'match', 'mismatch' or 'blank'."""
    if is_blank(actual):
        return "match" if expected is None else "blank"
    if expected is None:
        return "mismatch"
    if name in EXACT_TEXT:
        return "match" if str(actual) == str(expected) else "mismatch"
    got, want = to_decimal(actual), to_decimal(expected)
    if got is None or want is None:
        return "mismatch"
    allowed = tolerance if name in WITHIN_HALF_STEP else Decimal(0)
    difference = abs(got - want)
    return "match" if (difference < allowed if allowed else difference == 0) else "mismatch"


def judge_all(name, actual, expected_by_source, tolerance):
    """The value must agree with every expected value that exists. Blank beats mismatch only when nothing mismatched."""
    verdicts = [judge(name, actual, value, tolerance) for value in expected_by_source.values()]
    if "mismatch" in verdicts:
        return "mismatch"
    return "blank" if "blank" in verdicts else "match"


# --- What is expected ---------------------------------------------------------------------------------

def expected_values(case, definitions, policy, line_names):
    """(quote expectations, [line expectations]). Each maps a property to {source: value}."""
    quote_props, line_props = case_properties(case)
    line_typed = [typed_values(p) for p in line_props]
    simulated_lines = [compute_properties(definitions, "line_items", values) for values in line_typed]
    simulated = simulate_quote(definitions, typed_values(quote_props), line_typed)
    engine = route_quote(case["quote"], policy)
    quote = {name: {"simulator": simulated[name]} for name in QUOTE_VALUES}
    quote["nb_route_outcome"]["engine"] = engine["outcome"]
    quote["nb_required_approver"]["engine"] = engine["required_approver"] or engine["outcome"]
    if engine["numbers"]:
        quote["nb_annual_list"]["engine"] = Decimal(str(engine["numbers"]["annual_list"]))
        quote["nb_annual_net"]["engine"] = Decimal(str(engine["numbers"]["annual_net"]))
        quote["nb_effective_discount_pct"]["engine"] = Decimal(str(engine["numbers"]["effective_discount_pct"]))
    lines = []
    for values in simulated_lines:
        lines.append({name: {"simulator": values[name]} for name in line_names})
    return quote, lines, quote_props, line_props


# --- Reading ------------------------------------------------------------------------------------------------

def read_record(client, obj, record_id, names):
    reply = client.get(f"/crm/v3/objects/{obj}/{record_id}", params={"properties": ",".join(names)})
    return reply.get("properties", {})


def read_case(client, entry, quote_names, line_names):
    """Raw values of one seeded quote, its lines, and which line IDs are associated with it."""
    quote = read_record(client, "quotes", entry["quote_id"], quote_names)
    linked = {str(item["toObjectId"]) for item in
              client.get(f"/crm/v4/objects/quotes/{entry['quote_id']}/associations/line_items").get("results", [])}
    lines = [read_record(client, "line_items", line_id, line_names) for line_id in entry["lines"]]
    return {"quote": quote, "lines": lines, "linked": linked}


def input_drift(written, read):
    """Inputs that HubSpot returns different from what was written (numbers by value, text by lowercase)."""
    drift = []
    for name, value in written.items():
        if name in ("hs_title", "name", "hs_expiration_date"):
            continue
        back = read.get(name)
        a, b = to_decimal(value), to_decimal(back)
        same = (a == b) if a is not None and b is not None else str(value).lower() == str(back).lower()
        if not same:
            drift.append((name, value, back))
    return drift


# --- Judging one case -----------------------------------------------------------------------------------------

def judge_case(case, entry, data, expectation, quote_ok, line_names, tolerance):
    quote_exp, line_exp, quote_written, line_written = expectation
    result = {"id": case["id"], "category": case["category"], "mismatches": [], "blank": [], "failures": [],
              "checked": 0, "matched": 0, "actual": {}, "expected": {}}
    if set(entry["lines"]) != data["linked"]:
        result["failures"].append(f"lines not associated with the quote (state has {sorted(entry['lines'])}, "
                                  f"HubSpot has {sorted(data['linked'])})")
    for name, written, back in input_drift(quote_written, data["quote"]):
        result["failures"].append(f"quote input {name}: wrote {written!r}, HubSpot returns {back!r}")
    checks = []         # (object label, property, actual, expected by source)
    if quote_ok:
        for name in QUOTE_VALUES:
            checks.append(("quote", name, data["quote"].get(name), quote_exp[name]))
        result["actual"] = {name: data["quote"].get(name) for name in ("nb_route_outcome", "nb_required_approver")}
        if case["category"] == "rounding_probe":          # keep the raw text HubSpot returned, for the report
            result["probe_values"] = {name: data["quote"].get(name) for name in
                                      ("nb_annual_list", "nb_annual_net", "nb_effective_discount_pct")}
        result["expected"] = {name: quote_exp[name]["simulator"] for name in ("nb_route_outcome", "nb_required_approver")}
    for position, (raw, wanted, written) in enumerate(zip(data["lines"], line_exp, line_written), start=1):
        label = f"line {written['name'].split(' / ', 1)[-1]}"          # "line L1 Platform"
        for name, drift_written, back in input_drift(written, raw):
            result["failures"].append(f"{label} input {name}: wrote {drift_written!r}, HubSpot returns {back!r}")
        for name in line_names:
            checks.append((label, name, raw.get(name), wanted[name]))
    for label, name, actual, expected in checks:
        verdict = judge_all(name, actual, expected, tolerance)
        result["checked"] += 1
        if verdict == "match":
            result["matched"] += 1
        elif verdict == "blank":
            result["blank"].append({"object": label, "property": name, "expected": dict(expected)})
        else:
            result["mismatches"].append({"object": label, "property": name, "actual": actual, "expected": dict(expected)})
    result["status"] = ("failed" if result["failures"] else "mismatch" if result["mismatches"]
                        else "not_calculated" if result["blank"] else "match")
    return result


# --- The report ---------------------------------------------------------------------------------------------------

def shown(expected):
    return ", ".join(f"{source} {format(expected[source], 'f') if isinstance(expected[source], Decimal) else expected[source]}"
                     for source in SOURCES if source in expected)


def write_report(mode, mode_note, results, global_problems, rounds, tolerance, total_cases):
    counts = {s: sum(1 for r in results if r["status"] == s) for s in ("match", "mismatch", "not_calculated", "failed")}
    counts["not_read"] = total_cases - len(results)
    values = {"checked": sum(r["checked"] for r in results), "matched": sum(r["matched"] for r in results),
              "mismatched": sum(len(r["mismatches"]) for r in results), "not_calculated": sum(len(r["blank"]) for r in results)}
    passed = (counts["match"] == total_cases and not global_problems)
    lines = [f"Mode: {mode}{' ' + mode_note if mode_note else ''}",
             f"Result: {'PASS' if passed else 'FAIL'}" + (" (line values only; the quote calculations were not compared)" if mode == "LINE-ONLY" and passed else ""),
             "", "## Counts", "",
             f"- Quotes in the case list: {total_cases}",
             f"- Matched: {counts['match']}",
             f"- Mismatched: {counts['mismatch']}",
             f"- Not calculated (still blank at the last read): {counts['not_calculated']}",
             f"- Failed another check (association, input changed by HubSpot, unreadable): {counts['failed']}",
             f"- Not seeded or not read: {counts['not_read']}",
             f"- Values checked: {values['checked']}; matched {values['matched']}; mismatched {values['mismatched']}; "
             f"not calculated {values['not_calculated']}",
             f"- Reads used: {rounds} of at most {READS}, {WAIT_SECONDS} seconds apart",
             f"- Tolerance: a difference under {format(tolerance, 'f')} (half the rounding step) on annual list, annual net, "
             "effective discount and the two line annual values. Every other number is exact. Text is exact.",
             ""]
    if global_problems:
        lines += ["## Problems with the account or the state", ""] + [f"- {p}" for p in global_problems] + [""]
    lines += ["## Quotes", "", "| Case | Category | Expected outcome | Actual outcome | Expected approver | Actual approver | Values matched | Status |",
              "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for r in results:
        e, a = r["expected"], r["actual"]
        lines.append(f"| {r['id']} | {r['category']} | {e.get('nb_route_outcome', '-')} | {a.get('nb_route_outcome') or '-'} | "
                     f"{e.get('nb_required_approver', '-')} | {a.get('nb_required_approver') or '-'} | "
                     f"{r['matched']} of {r['checked']} | {r['status'].replace('_', ' ')} |")
    probes = [r for r in results if r.get("probe_values")]
    if probes:
        lines += ["", "## Rounding probe (what HubSpot returned, as text)", ""]
        for r in probes:
            lines.append(f"- {r['id']}: " + ", ".join(f"{k} {v}" for k, v in r["probe_values"].items()))
    lines += ["", "## Mismatches", ""]
    items = [(r["id"], m) for r in results for m in r["mismatches"]]
    lines += [f"- {case}, {m['object']}, {m['property']}: expected {shown(m['expected'])}; actual {m['actual']!r}" for case, m in items] or ["None."]
    lines += ["", "## Not calculated (still blank at the last read)", ""]
    blanks = [(r["id"], b) for r in results for b in r["blank"]]
    lines += [f"- {case}, {b['object']}, {b['property']}: expected {shown(b['expected'])}; actual blank" for case, b in blanks] or ["None."]
    lines += ["", "## Other failures", ""]
    others = [(r["id"], f) for r in results for f in r["failures"]]
    lines += [f"- {case}: {text}" for case, text in others] or ["None."]
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "COMPARE.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return passed, counts, values


# --- The step ----------------------------------------------------------------------------------------------------------

def run(client, sleep=time.sleep):
    policy = load_policy()
    definitions = render(policy)["properties"]
    line_names = [d["name"] for d in definitions if d["objectType"] == "line_items" and d["kind"] == "calculated"]
    tolerance = half_step(policy)
    have = {obj: {p["name"] for p in client.get(f"/crm/v3/properties/{obj}")["results"]} for obj in ("quotes", "line_items")}
    missing_quote = [n for n in QUOTE_VALUES if n not in have["quotes"]]
    missing_line = [n for n in line_names if n not in have["line_items"]]
    quote_ok = not missing_quote
    mode = "FULL" if quote_ok else "LINE-ONLY"
    mode_note = ("(13 line values and 5 quote values per quote)" if quote_ok
                 else f"(the quote calculations are missing: {', '.join(missing_quote)}; only the 13 line values are compared)")
    global_problems = [f"line item calculation {n} does not exist" for n in missing_line]
    read_line_names = [n for n in line_names if n in have["line_items"]]
    quote_names = ["hs_title", "hs_currency"] + [spec["name"] for spec in QUOTE_INPUTS.values() if spec["name"] != "hs_currency"] \
        + (QUOTE_VALUES if quote_ok else [])
    line_read_names = ["name"] + [spec["name"] for spec in LINE_INPUTS.values()] + read_line_names

    cases, _ = build_cases(policy)
    path = STATE / "seed.json"
    seeded = json.loads(path.read_text(encoding="utf-8"))["cases"] if path.exists() else {}
    expectations = {c["id"]: expected_values(c, definitions, policy, line_names) for c in cases if c["id"] in seeded}
    results, pending, rounds = {}, [c for c in cases if c["id"] in seeded], 0
    for _ in range(READS):
        rounds += 1
        still = []
        for case in pending:
            quote_exp, line_exp, quote_w, line_w = expectations[case["id"]]
            line_exp = [{n: e for n, e in line.items() if n in read_line_names} for line in line_exp]   # a missing property is reported once, above
            try:
                data = read_case(client, seeded[case["id"]], quote_names, line_read_names)
                results[case["id"]] = judge_case(case, seeded[case["id"]], data,
                                                 (quote_exp, line_exp, quote_w, line_w), quote_ok, read_line_names, tolerance)
            except HubSpotError as error:
                results[case["id"]] = {"id": case["id"], "category": case["category"], "mismatches": [], "blank": [],
                                       "checked": 0, "matched": 0, "actual": {}, "expected": {}, "status": "failed",
                                       "failures": [f"could not read: {str(error)[:200]}"]}
            if results[case["id"]]["status"] != "match":
                still.append(case)
        pending = still
        if not pending or rounds == READS:
            break
        sleep(WAIT_SECONDS)
    ordered = [results[c["id"]] for c in cases if c["id"] in results]
    for case in cases:
        if case["id"] not in seeded:
            global_problems.append(f"case {case['id']} is not in state/seed.json (not seeded)")
    passed, counts, values = write_report(mode, mode_note, ordered, global_problems, rounds, tolerance, len(cases))
    print(f"Mode: {mode}. Matched {counts['match']}, mismatched {counts['mismatch']}, not calculated {counts['not_calculated']}, "
          f"failed {counts['failed']}, not read {counts['not_read']} of {len(cases)} quotes. Wrote results/COMPARE.md")
    if not passed:
        raise HubSpotError("compare failed; see results/COMPARE.md")
