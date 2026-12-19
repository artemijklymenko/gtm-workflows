# The same play as an n8n workflow

A buying signal on a target account becomes a researched, approved first touch. The export is in [`workflow.json`](workflow.json) and can be imported into any n8n instance.

![The workflow canvas in n8n: five numbered sections from signal to write-back](screenshots/canvas.png)

## How it relates to the build above

[Outbound org maps](../README.md) is the tested version of this play: Python, 60 target accounts, an eval set and numbers. This folder is the same play drawn as it would run day to day in a workflow tool, one signal at a time.

It is not a port of that code. Both suppress before doing any work, build an org map with roles, pick a first contact with a reason, and hold the draft until a person approves. They differ in detail: a signal goes stale after 30 days here and 45 there, this workflow picks one first contact where the build plans three steps, and there is no title classifier or eval set here. Every number on the build's page comes from the Python build, not from this workflow.

## In short

- Rule: a signal is suppressed by the first rule that hits, in this order: no matching account, customer, open deal, do not contact, alerted in the last 14 days, signal older than 30 days.
- Boundary: the model drafts, a code step checks, a person decides. The draft must be 40 to 120 words, may use only people and numbers that are in the inputs, and nothing is written to the CRM before the owner approves.
- Decision for a team: which signals are worth a rep's time, how long an account stays quiet after an alert, and who approves when the owner is away.
- Result so far: built in n8n and run there 2 times on 16 December 2026. Both runs succeeded on 1 invented signal with pinned sample data. Nothing has run against live systems.

## What has run, and what is only designed

| | Status |
| --- | --- |
| Built in n8n Cloud | Yes, on 16 December 2026. 22 nodes and 5 notes. |
| Run in n8n | 2 manual test runs on 16 December 2026, both succeeded, each in about 2 seconds. See [the second run](screenshots/test-run.png). |
| Data in those runs | 1 invented new-hire signal for an invented account. Every node that talks to an outside system returned pinned sample data: the webhook, the account lookup, the stakeholder search, the account research, the research agent, the approval and both CRM writes. |
| What really executed in n8n | The three code steps (normalise, suppression rules, QA check), the three branches, and the write of one row to the log table. |
| Live calls | None. No credentials are attached to any node, which is what the warning triangles on the canvas mean. The CRM, both data providers, the chat tool and the model have not been called. |
| Paths never run in n8n | The daily sweep, the suppressed branch and the failed-QA branch. |
| Published | No. The workflow is inactive. |
| Tested here | The JavaScript of the three code steps, exactly as exported, runs outside n8n against invented cases in [`../tests/test_n8n_code_nodes.py`](../tests/test_n8n_code_nodes.py). |

So this shows the design of the play and that its rules do what they say. It does not show a result on real accounts, and it says nothing about reply rates.

## The workflow, section by section

| Section | Nodes | What happens |
| --- | --- | --- |
| 1. Signal in and suppression | Breeze signal (webhook), Daily sweep, HubSpot: target accounts, Exa: sweep for news, Normalise signal, HubSpot: find account, Suppression rules, Suppressed?, Log: suppressed | A signal arrives by webhook, or the daily sweep at 06:00 searches recent news for each account. Every signal is put into one shape, matched to an account by domain, and tested against the suppression rules. A suppressed signal is logged with its reason and stops. |
| 2. Research | Apollo: stakeholders, Exa: account research | Senior stakeholders at the account, and news from the last 90 days. |
| 3. Draft and QA | Research agent, Claude, Brief schema, QA check, QA passed? | The agent writes a two-sentence account summary, an org map with roles, a first contact with the reason, and a first message. Its instructions say to use only facts in the input. The QA step then checks that in code. |
| 4. A person decides | Slack: owner approval, Approved?, Slack: human review | A draft that passed QA goes to the approvals channel with approve and reject buttons. A draft that failed goes to a review channel with the reasons and is not offered for approval. |
| 5. Write back and measure | HubSpot: update highlights, HubSpot: task for owner, Log: outcome | On approval the account gets the signal, the summary, the org map, the first contact, the opening line and the time of the alert, and the owner gets a task. Every signal that was not suppressed is logged as approved, rejected or qa_failed. |

![Sections 3 to 5 up close: draft and QA, the approval, the write-back](screenshots/draft-approval-write-back.png)

## The QA step

A draft fails, and goes to a person instead of the approval queue, when any of these is true.

| Check | Fails as |
| --- | --- |
| Fewer than 40 or more than 120 words | `length_<count>` |
| A number that is not in the signal, the stakeholder list or the news | `number_not_in_inputs:<number>` |
| A first contact who is not in the stakeholder list | `first_contact_not_in_apollo` |
| A person in the org map who is not in the inputs | `invented_person:<name>` |
| A phrase on the banned list | `banned_phrase` |

## Limits

These come from reading the export, not from a live run.

- **The daily sweep reads every company.** It fetches the `target_account` field and does not yet filter on it.
- **One account can produce several drafts in one run.** Each news result becomes its own signal, and the 14-day quiet period reads a field that is written only after an approval.
- **A rejected or failed draft starts no quiet period.** The same account can come back the next day.
- **The number check is a text match.** A draft that says "4" passes when "40" is in the inputs. A test pins this.
- **An approval nobody answers waits.** No time limit is set on the approval step.
- **The stakeholder search is not checked against the live API.** Whether its keyword and seniority filters combine as intended is unknown.
- **The CRM needs nine custom company fields** that the workflow reads or writes: `target_account`, `outbound_do_not_contact`, `last_signal_alert_at`, `latest_signal`, `latest_signal_source`, `account_summary`, `org_map`, `first_contact` and `sequence_opening_line`.

## Try it

Import [`workflow.json`](workflow.json) into n8n, create a data table named `play_runs` with six text columns (`account`, `domain`, `signal_type`, `source`, `outcome`, `reason`) and select it in both log nodes. To test without any account, pin sample data on the nodes that call outside systems and send the webhook a signal like this:

```json
{ "domain": "clearwell-technical.example", "signal_type": "new_hire", "source": "breeze", "detail": "Joss Parrin joined as Head of Field Operations", "seen_at": "2026-12-15T09:12:00.000Z" }
```

To run it live it needs credentials for the CRM, the two data providers, the chat tool and the model, the nine fields, two chat channels, and a fix for the first limit above.

```bash
python agents/outbound-org-maps/n8n/check_export.py            # the export is clean and connected
python -m pytest agents/outbound-org-maps -q -k n8n            # the code steps, run outside n8n (needs Node.js)
```

## What was removed from the export

The instance, workflow, version and webhook IDs, the pinned sample data on 8 nodes, and the data table and project IDs. Node and condition IDs were regenerated. No credentials were attached, and no email address, person or company was in the node settings. `check_export.py` fails if any of these comes back.

Two fixes were made after the export. The stakeholder search asked for executive assistants at C-suite to director level, a combination that returns almost no one; it now asks for the senior people the page describes. "HubSpot: find account" asked for no company fields and its code expected a different response shape, so live it would have marked every signal "no account". It now asks for the seven fields the suppression rules read and returns one company, and the rules read the shape the domain search returns. Tests guard both.

## Decisions a team would need to make

1. Which signal types reach a rep at all, and whether news needs a stricter rule than a new hire.
2. The quiet period after an alert, 14 days here, and whether a rejection should start one.
3. Whether the first contact should be an executive assistant by default. The agent's instructions prefer one, but the stakeholder search looks for senior people only, so this needs a second search for assistants.
4. Who approves when the owner is away, and how long a draft may wait.
5. Whether an approved draft should go straight into a sequence or stay a task, as it is here.
