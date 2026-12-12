# Incident template: when an agent does something wrong

Copy this page to `docs/incidents/<date>-<agent>-<short name>.md`, fill every heading and link the file from the agent's README. Write what happened in plain facts. Leave blame out. One incident, one file.

Rules for filling it in:

- Name the agent as it appears in the registry (`REGISTRY.md`).
- Give times from the audit log, not from memory.
- Name the control that should have caught it. If there was none, write "none" and say which control would have.
- A change counts only if it has a test that fails without it.

## 1. What happened

What the agent did, to which record, and what it should have done instead. Two to four sentences.

## 2. Impact

Which records, systems or people were touched. Whether anything left the building (an email, a CRM write). Whether it is undone.

## 3. How it was noticed

Who or what saw it first (a person, a check, a report, a review) and how long it ran before that.

## 4. Which control should have caught it

Pick from the registry columns and the policy rules: approval setting on the write tool, risk tier, fence, grounding check, budget, audit chain, pass bar. Say whether the control existed, and if it did, why it did not stop this.

## 5. Cause

The first cause that explains the control not holding. Stop at the first fixable cause. Do not list every contributing factor.

## 6. What changed

The change, the test that now fails without it, and any manifest or policy edit. Name the file for each.

## 7. Follow-up

Anything left open, who owns it and the date it is due. If an agent's status or risk tier should change, say so here and update `agent.yaml`.

---

# Worked example

Drawn from a finding the independent review of the meeting-to-crm build recorded in its README under "What broke while building it". The data is synthetic and the CRM is a file that stands in for one, so no real record was touched.

## 1. What happened

A reviewer called the CRM writer directly with a forged close date, amount and seats. All three were written. The agent never proposed them and no person approved them.

## 2. Impact

Three forecast fields on one stand-in deal record changed with no proposal behind them. Nothing was sent outside.

## 3. How it was noticed

By the independent review, which attacked the writer on purpose. The agent's own tests had checked the approval queue and not the writer that sits behind it.

## 4. Which control should have caught it

The approval setting on the three forecast write tools is `required` in the manifest. The control existed in the queue and was missing at the write. The gate in `agent.yaml` declared the rule, and the code enforced it in only one place.

## 5. Cause

The approval check sat only in the queue. A caller that skipped the queue reached the writer, and the writer trusted its input.

## 6. What changed

The README of the build records the fix in its own words: "The writer now refuses a forecast field unless a stored proposal approved by a person matches the content." The tests in `agents/meeting-to-crm/tests/test_crm.py` call the writer directly with no stored proposal and expect that nothing is written.

## 7. Follow-up

The registry cannot see inside a writer. It reads the declared approval setting and the approval events in the audit log, so a writer that skips the queue is a gap that only the agent's own tests can close. The registry shows the share of writes applied without a person, which is where such a gap would first look odd.
