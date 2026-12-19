"""The permissions matrix agrees with the manifests, cell by cell."""
import json

import yaml
from agentreg import permissions
from conftest import HERE, ROOT


def _manifests():
    return {p.parent.name: yaml.safe_load(p.read_text()) for p in sorted((ROOT / "agents").glob("*/agent.yaml"))}


def _matrix_from_page():
    lines = (HERE / "reports" / "PERMISSIONS.md").read_text().split("## Every tool")[0].splitlines()
    rows = [ln for ln in lines if ln.startswith("|")]
    header = [c.strip() for c in rows[0].strip("|").split("|")]
    out = {}
    for ln in rows[2:]:
        cells = [c.strip() for c in ln.strip("|").split("|")]
        out[cells[0]] = dict(zip(header[1:], cells[1:]))
    return out


def test_every_tool_of_every_manifest_appears_in_the_matrix_with_its_approval(policy):
    page = _matrix_from_page()
    for name, m in _manifests().items():
        for tool in m["tools"]:
            system = permissions.classify(tool["target"], policy["systems"])
            cell = page[name][system]
            if tool["kind"] == "read":
                assert "read" in cell, (name, tool["name"])
            else:
                assert f"write ({tool['approval']})" in cell, (name, tool["name"])


def test_no_cell_claims_more_than_the_manifest_declares(policy):
    page = _matrix_from_page()
    for name, m in _manifests().items():
        expected = {}
        for t in m["tools"]:
            expected.setdefault(permissions.classify(t["target"], policy["systems"]), set()).add("read" if t["kind"] == "read" else f"write ({t['approval']})")
        for system, text in page[name].items():
            got = set() if text == "none" else {x.strip() for x in text.split(", ")}
            assert got == expected.get(system, set()), (name, system)


def test_the_matrix_has_a_row_for_every_agent_and_a_column_per_system_in_use():
    page = _matrix_from_page()
    assert sorted(page) == sorted(_manifests())
    reg = json.loads((HERE / "out" / "registry.json").read_text())
    assert list(next(iter(page.values()))) == reg["systems"]


def test_the_tool_table_lists_every_declared_tool_once():
    text = (HERE / "reports" / "PERMISSIONS.md").read_text().split("## Every tool")[1]
    for name, m in _manifests().items():
        for t in m["tools"]:
            assert text.count(f"| {name} | {t['name']} | {t['kind']} | {t['approval']} |") == 1


def test_classify_uses_the_first_matching_keyword_and_falls_back_to_other(policy):
    s = policy["systems"]
    assert permissions.classify("outbox folder", s) == "Outbound messages"
    assert permissions.classify("CRM deal record", s) == "CRM"
    assert permissions.classify("something unrelated", s) == "Other"


def test_cell_text_orders_reads_before_writes_and_sorts_approvals():
    cell = {"read": ["a"], "write": {"required": ["b"], "auto-logged": ["c"]}}
    assert permissions.cell_text(cell) == "read, write (auto-logged), write (required)"
    assert permissions.cell_text(None) == "none"


def test_a_write_to_the_crm_with_no_approval_never_shows_as_safe(repo, policy):
    from conftest import make_agent
    tools = [{"name": "add_note", "kind": "write", "target": "CRM note", "approval": "none"}]
    d = make_agent(repo, manifest={"tools": tools})
    access = permissions.agent_access(yaml.safe_load((d / "agent.yaml").read_text()), policy["systems"])
    assert permissions.cell_text(access["CRM"]) == "write (none)"
