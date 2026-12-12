"""Offline test for hubspot/step_rollup_check.py with a stub client. No network."""

import json

import step_rollup_check
from render_formulas import load_policy, render


class Stub:
    """Two quotes: one with two lines (rollups right except one wrong on purpose), one with no lines."""

    def __init__(self, wrong_name):
        self.rollups = [d for d in render(load_policy())["properties"] if d["kind"] == "rollup"]
        self.lines = {"11": {"nb_line_annual_list": "100.00", "nb_line_term_hi": "12", "nb_line_term_lo": "12", "nb_line_bad": "0"},
                      "12": {"nb_line_annual_list": "50.50", "nb_line_term_hi": "24", "nb_line_term_lo": "24", "nb_line_bad": "1"}}
        for line in self.lines.values():             # every source property exists on a line; 0 unless set above
            for r in self.rollups:
                line.setdefault(r["rollup"]["source_property"], "0")
        self.wrong_name = wrong_name
        self.calls = []

    def get(self, path, params=None):
        self.calls.append(path)
        if path.startswith("/crm/v4/objects/quotes/1/"):
            return {"results": [{"toObjectId": 11}, {"toObjectId": 12}]}
        if path.startswith("/crm/v4/objects/quotes/2/"):
            return {"results": []}
        if path == "/crm/v3/objects/line_items/11" or path == "/crm/v3/objects/line_items/12":
            return {"properties": {k: v for k, v in self.lines[path[-2:]].items() if k in params["properties"].split(",")}}
        if path == "/crm/v3/objects/quotes/1":
            values = {}
            for r in self.rollups:
                spec = r["rollup"]
                nums = [float(l[spec["source_property"]]) for l in self.lines.values() if spec["source_property"] in l]
                values[r["name"]] = str({"sum": sum, "max": max, "min": min}[spec["function"]](nums)) if nums else "0"
            if self.wrong_name:
                values[self.wrong_name] = "999"
            return {"properties": values}
        if path == "/crm/v3/objects/quotes/2":
            return {"properties": {}}
        raise AssertionError(path)


def run(tmp_path, monkeypatch, wrong_name):
    monkeypatch.setattr(step_rollup_check, "RESULTS", tmp_path)
    monkeypatch.setattr(step_rollup_check, "STATE", tmp_path)
    monkeypatch.setattr(step_rollup_check, "WAIT_SECONDS", 0)
    monkeypatch.setattr(step_rollup_check, "build_cases", lambda policy: ([{"id": "a"}], []))
    (tmp_path / "seed.json").write_text(json.dumps({"cases": {"a": {"quote_id": "1", "lines": ["11", "12"]},
                                                              "b": {"quote_id": "2", "lines": [None]}}}))
    stub = Stub(wrong_name)
    step_rollup_check.run(stub)
    return stub, (tmp_path / "ROLLUP_CHECK.md").read_text()


def test_a_right_rollup_matches_and_a_wrong_one_is_reported(tmp_path, monkeypatch):
    stub, text = run(tmp_path, monkeypatch, "nb_ru_bad_lines")
    assert "`nb_ru_bad_lines` on a: actual 999" in text
    assert "`nb_ru_term_max` | max | `nb_line_term_hi` | 1 | 1 | 0 | 0" in text
    assert "b (in the case list: False)" in text and "blank" in text
    assert all(call.startswith("/crm/v3/objects") or call.startswith("/crm/v4/objects") for call in stub.calls)   # reads only


def test_no_wrong_value_gives_none(tmp_path, monkeypatch):
    _, text = run(tmp_path, monkeypatch, None)
    assert "## Mismatches\n\nNone." in text
