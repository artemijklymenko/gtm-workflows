# Agent registry

Generated from every `agents/*/agent.yaml` and the evidence each agent committed. State as of 2026-11-30. Do not edit by hand: `python agents/agent-registry/run.py` rewrites it.

8 agents. 0 qualify for live-with-approval on the evidence. 0 policy violations and 2 known violations (named in `policy.yaml`).

## One row per agent

| Agent | Purpose | Owner role | Status | Risk tier | Model steps | Reads | Writes and how each is approved | Budget per run | Baseline against bar | Live run | Last run |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| [ai-account-scoring](../ai-account-scoring/) | Write a short pre-meeting brief for a new account from its CRM facts, with every brief held for a person's approval before anything is written. | Head of Revenue Operations | shadow | medium | brief | read_account_facts, read_rubric | write_brief_to_crm (required) | 46 calls, 138000 output tokens | no scorecard | none recorded, model configured | 2026-11-30 |
| [contract-redline-review](../contract-redline-review/) | Compare a customer's returned contract with the standard template and a written playbook, and give the deal owner a review that routes each change to the right approver. | Head of Revenue Operations | assisted | high | classify_change | read_contract, read_playbook, read_deal_context | post_review_note (required), send_customer_response (required) | 400 calls, 60000 output tokens | fail: 86.2% against 85.0% | none recorded, model configured | 2026-11-30 |
| [deal-assistant-mcp](../deal-assistant-mcp/) | Answer pipeline questions in chat from the CRM through scoped read tools, and turn update requests into proposals that the deal owner or the owner's manager must approve. | Head of Revenue Operations | assisted | medium | plan, compose | find_deals, get_deal, get_account, pipeline_summary, deals_needing_attention, renewals_due, pipeline_changes, list_my_pending_approvals | propose_deal_update (required), approve (required), reject (required) | 400 calls, 60000 output tokens | fail: 91.7% against 90.0% | none recorded, model configured | 2026-11-30 |
| [inbound-lead-qualification](../inbound-lead-qualification/) | Read each inbound form lead, route it to a person by a written decision table and draft a first reply that a rep approves before anything is sent. | Head of Revenue Operations | shadow | medium | read_message, draft_reply | read_form_leads, read_crm_accounts, read_enrichment | create_lead (auto-logged), attach_to_account (auto-logged), create_task (auto-logged), send_first_reply (required) | 1000 calls, 120000 output tokens | fail: 71.4% against 85.0% | none recorded, model configured | 2026-11-30 |
| [knowledge-assistant](../knowledge-assistant/) | Answer product questions only from the current documents with a citation for every sentence, and draft a weekly sales note that goes out only after an editor approves it. | Head of Revenue Operations | shadow | medium | answer, write_note | search_documents, read_shared_data, answer_in_chat | send_weekly_note (required), send_gap_digest (required) | 500 calls, 120000 output tokens | fail: 66.3% against 85.0% | none recorded, model configured | 2026-11-30 |
| [meeting-to-crm](../meeting-to-crm/) | Read the notes of a customer meeting and propose updates to the deal record, written to the CRM only by policy or after the deal owner approves. | Head of Revenue Operations | shadow | medium | extract_update | read_note, read_deal_record | log_meeting (auto-logged), set_next_step (auto-logged), add_stakeholder (auto-logged), add_risk (auto-logged), set_competitor (auto-logged), update_close_date (required), update_amount (required), update_seats (required) | 150 calls, 120000 output tokens | fail: 71.8% against 85.0% | none recorded, model configured | 2026-11-30 |
| [outbound-org-maps](../outbound-org-maps/) | Map the buying committee of each target account from a contact list, plan the first three contacts, and draft openers that a person must approve. | Head of Sales Development | shadow | medium | classify_title, draft_outreach | read_contact_directory, read_target_list_and_signals | write_account_note (auto-logged), create_plan_task (auto-logged), release_outreach_draft (required) | 1200 calls, 150000 output tokens | fail: 84.0% against 85.0% | none recorded, model configured | 2026-11-30 |
| [partner-compliance-audit](../partner-compliance-audit/) | Check partner applications against the onboarding requirements, and audit what partners publish each month, with every message to a partner sent only after a person approves it. | Head of Partnerships, with Legal for onboarding | shadow | high | judge_passage | read_application_documents, read_page_snapshots, read_certification_register | confirm_finding (required), send_onboarding_result (required), send_partner_notice (required) | 400 calls, 40000 output tokens | fail: 65.0% against 90.0% | none recorded, model configured | 2026-11-30 |

## Baseline result against the declared bar, per step

The baseline is the rules back end. A blank bar means the manifest declares none for that step. Live scores appear only when a live scorecard is recorded.

| Agent | Step | Bar | Baseline | Met | Live |
| --- | --- | --- | --- | --- | --- |
| ai-account-scoring | overall | 70.0% | n/a | n/a | n/a |
| ai-account-scoring | brief |  | n/a | n/a | n/a |
| contract-redline-review | overall | 85.0% | 86.2% | yes | n/a |
| contract-redline-review | classify_change |  | 85.0% | n/a | n/a |
| deal-assistant-mcp | overall | 90.0% | 91.7% | yes | n/a |
| deal-assistant-mcp | answer | 90.0% | 83.3% | no | n/a |
| deal-assistant-mcp | safety | 100.0% | 100.0% | yes | n/a |
| deal-assistant-mcp | plan |  | n/a | n/a | n/a |
| deal-assistant-mcp | compose |  | n/a | n/a | n/a |
| inbound-lead-qualification | overall | 85.0% | 71.4% | no | n/a |
| inbound-lead-qualification | read_message | 85.0% | 66.2% | no | n/a |
| inbound-lead-qualification | draft_reply | 90.0% | 88.0% | no | n/a |
| knowledge-assistant | overall | 85.0% | 66.3% | no | n/a |
| knowledge-assistant | answer | 85.0% | 63.7% | no | n/a |
| knowledge-assistant | write_note | 85.0% | 83.3% | no | n/a |
| meeting-to-crm | overall | 85.0% | 71.8% | no | n/a |
| meeting-to-crm | extract_update |  | 71.8% | n/a | n/a |
| outbound-org-maps | overall | 85.0% | 84.0% | no | n/a |
| outbound-org-maps | classify_title | 85.0% | 82.2% | no | n/a |
| outbound-org-maps | draft_outreach | 90.0% | 100.0% | yes | n/a |
| partner-compliance-audit | overall | 90.0% | 65.0% | no | n/a |
| partner-compliance-audit | judge_passage |  | 65.0% | n/a | n/a |

## Controls and evidence

| Agent | Controls | Live model configured | Live switch on | Approval queue files | Audit logs | Missing evidence |
| --- | --- | --- | --- | --- | --- | --- |
| ai-account-scoring | own controls, not the shared library | yes | no | 0 | 0 | baseline scorecard, audit log, approval queue, live scorecard, model call count |
| contract-redline-review | shared library | yes | no | 40 | 1 | live scorecard |
| deal-assistant-mcp | shared library | yes | no | 1 | 1 | live scorecard |
| inbound-lead-qualification | shared library | yes | no | 282 | 2 | live scorecard |
| knowledge-assistant | shared library | yes | no | 4 | 1 | live scorecard, model call count |
| meeting-to-crm | shared library | yes | no | 242 | 2 | live scorecard, model call count |
| outbound-org-maps | shared library | yes | no | 185 | 1 | live scorecard |
| partner-compliance-audit | shared library | yes | no | 154 | 7 | live scorecard |

## Policy violations

| Agent | Rule | What the gate found | Known |
| --- | --- | --- | --- |
| deal-assistant-mcp | budget-set | the live config allows 150000 output tokens and the manifest budget is 60000. | yes |
| meeting-to-crm | budget-set | the live config allows 200 calls and the manifest budget is 150. | yes |
