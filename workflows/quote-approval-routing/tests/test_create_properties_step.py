"""Offline tests for hubspot/step_create_properties.py, with a fake property store. No network.

The store keeps groups and properties per object. It accepts the calls the step makes (read, create, update,
group read and create) and records every write, so a test can check what was sent.
"""

import json
import re

import pytest

import step_create_properties as step
from render_formulas import load_policy, render

SPEC = render(load_policy())
GROUP = SPEC["group"]["name"]
OLD_GROUP = "earlier_group"


class FakeProperties:
    verified = True

    def __init__(self, group_of=None, refuse_rollup_move=False):
        self.groups = {"quotes": set(), "line_items": set()}
        self.props = {"quotes": {}, "line_items": {}}
        self.writes = []                                    # (method, path, body)
        self.refuse_rollup_move = refuse_rollup_move
        for d in SPEC["properties"]:
            self.props[d["objectType"]][d["name"]] = {
                "name": d["name"], "label": "old label", "type": d["type"], "fieldType": d["fieldType"],
                "groupName": group_of or OLD_GROUP, "description": d.get("description", ""),
                "calculationFormula": d.get("calculationFormula", "stored in HubSpot's own text form")}
        for obj in self.groups:
            self.groups[obj].add(OLD_GROUP)

    def attempt(self, method, path, body=None, params=None):
        if method != "GET":
            self.writes.append((method, path, body))
        match = re.fullmatch(r"/crm/v3/properties/(\w+)/groups/(\w+)", path)
        if method == "GET" and match:
            return (200, {}) if match.group(2) in self.groups[match.group(1)] else (404, {})
        match = re.fullmatch(r"/crm/v3/properties/(\w+)/groups", path)
        if method == "POST" and match:
            self.groups[match.group(1)].add(body["name"])
            return 201, {}
        match = re.fullmatch(r"/crm/v3/properties/(\w+)/(\w+)", path)
        if match:
            obj, name = match.groups()
            current = self.props[obj].get(name)
            if method == "GET":
                return (200, dict(current)) if current else (404, {})
            if method == "PATCH":
                if self.refuse_rollup_move and name in {d["name"] for d in rollups()}:
                    return 400, {"message": "injected refusal"}
                current.update(body)
                return 200, {}
        raise AssertionError(f"unexpected call {method} {path}")

    def get(self, path, **kwargs):
        match = re.fullmatch(r"/crm/v3/properties/(\w+)", path)
        assert match, path
        return {"results": [dict(p) for p in self.props[match.group(1)].values()]}


@pytest.fixture
def paths(tmp_path, monkeypatch):
    monkeypatch.setattr(step, "STATE", tmp_path / "state")
    monkeypatch.setattr(step, "RESULTS", tmp_path / "results")
    step.log.clear()
    step.SENT.clear()
    return tmp_path


def rollups():
    return [d for d in SPEC["properties"] if d["kind"] == "rollup"]


def state(paths):
    return json.loads((paths / "state" / "properties.json").read_text(encoding="utf-8"))


def test_group_is_created_and_every_property_moves_to_it(paths):
    fake = FakeProperties()
    step.run(fake)
    assert all(GROUP in fake.groups[obj] for obj in fake.groups)
    assert all(p["groupName"] == GROUP for obj in fake.props for p in fake.props[obj].values())
    outcome = state(paths)["outcome"]
    assert sum(1 for v in outcome.values() if v == "moved") == len(rollups()) == 10
    assert sum(1 for v in outcome.values() if v == "updated") == len(SPEC["properties"]) - 10
    assert not any(v.startswith("failed") for v in outcome.values())


def test_a_move_sends_the_group_label_and_description_but_never_the_formula_already_sent(paths):
    fake = FakeProperties()
    first_state = paths / "state"
    first_state.mkdir()
    sent = {f"{d['objectType']}.{d['name']}": step.sha(d["calculationFormula"]) for d in SPEC["properties"] if d["kind"] == "calculated"}
    (first_state / "properties.json").write_text(json.dumps({"sent_formula_sha": sent}), encoding="utf-8")
    step.run(fake)
    patches = [body for method, path, body in fake.writes if method == "PATCH"]
    assert patches and all("calculationFormula" not in body for body in patches)
    assert all(body["groupName"] == GROUP for body in patches)


def test_a_rollup_is_updated_with_its_group_only_and_never_created(paths):
    fake = FakeProperties()
    step.run(fake)
    rollup_names = {d["name"] for d in rollups()}
    rollup_writes = [(m, b) for m, p, b in fake.writes if p.rsplit("/", 1)[-1] in rollup_names]
    assert len(rollup_writes) == 10 and all(m == "PATCH" and b == {"groupName": GROUP} for m, b in rollup_writes)
    assert not any(m == "POST" and "properties/quotes" == p.split("/crm/v3/")[-1] for m, p, b in fake.writes)


def test_second_run_has_zero_creates_and_zero_updates(paths):
    fake = FakeProperties()
    step.run(fake)
    fake.writes.clear()
    step.log.clear()
    step.run(fake)
    assert fake.writes == []
    outcome = state(paths)["outcome"]
    assert set(outcome.values()) == {"unchanged"}


def test_a_refused_rollup_move_is_recorded_and_the_rollup_stays_put(paths):
    fake = FakeProperties(refuse_rollup_move=True)
    step.run(fake)
    outcome = state(paths)["outcome"]
    failed = [k for k, v in outcome.items() if v.startswith("failed")]
    assert sorted(k.split(".")[1] for k in failed) == sorted(d["name"] for d in rollups())
    assert all(fake.props["quotes"][d["name"]]["groupName"] == OLD_GROUP for d in rollups())
    assert any(e["status"] == 400 and e["reply"] == {"message": "injected refusal"} for e in step.log)


def test_a_missing_rollup_is_reported_not_created(paths):
    fake = FakeProperties()
    del fake.props["quotes"][rollups()[0]["name"]]
    step.run(fake)
    assert state(paths)["outcome"][f"quotes.{rollups()[0]['name']}"] == "missing (UI)"
    assert not any(m == "POST" and p.endswith("/quotes") for m, p, b in fake.writes)
