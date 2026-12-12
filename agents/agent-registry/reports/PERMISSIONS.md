# Permissions matrix

Agents against the systems their tools touch, from each manifest. The system of a tool comes from keywords in its declared target, listed in `policy.yaml`. In brackets is the approval type of each write: `required` means a person approves it, `auto-logged` means it is applied and written to the audit log.

| Agent | Outbound messages | Chat reply | Approval queue | Findings register | Shared data files | CRM | Documents and notes |
| --- | --- | --- | --- | --- | --- | --- | --- |
| ai-account-scoring | none | none | none | none | read | write (required) | read |
| contract-redline-review | write (required) | none | none | none | read | write (required) | read |
| deal-assistant-mcp | none | none | read, write (required) | none | none | read | none |
| inbound-lead-qualification | write (required) | none | none | none | read | write (auto-logged) | read |
| knowledge-assistant | write (required) | read | none | none | read | none | read |
| meeting-to-crm | none | none | none | none | none | read, write (auto-logged), write (required) | read |
| outbound-org-maps | write (required) | none | none | none | read | write (auto-logged) | none |
| partner-compliance-audit | write (required) | none | none | read, write (required) | none | none | read |

## Every tool

| Agent | Tool | Kind | Approval | System | Declared target |
| --- | --- | --- | --- | --- | --- |
| ai-account-scoring | read_account_facts | read | none | Shared data files | shared account, segment and deal data (data/out CSV files) |
| ai-account-scoring | read_rubric | read | none | Documents and notes | rubric file that scores fit in shadow mode (rubric/rubric.yaml) |
| ai-account-scoring | write_brief_to_crm | write | required | CRM | CRM stand-in: brief fields of an approved proposal, written to a local JSON file |
| contract-redline-review | read_contract | read | none | Documents and notes | returned contract files (synthetic) |
| contract-redline-review | read_playbook | read | none | Documents and notes | playbook.yaml |
| contract-redline-review | read_deal_context | read | none | Shared data files | deals, accounts and reps from the shared data |
| contract-redline-review | post_review_note | write | required | CRM | review note on the CRM deal, approved by the deal owner |
| contract-redline-review | send_customer_response | write | required | Outbound messages | reply to the customer, approved by the approver the playbook names for the outcome |
| deal-assistant-mcp | find_deals | read | none | CRM | deals the caller may see |
| deal-assistant-mcp | get_deal | read | none | CRM | one visible deal with history, pushes and notes |
| deal-assistant-mcp | get_account | read | none | CRM | one visible account and its visible open deals |
| deal-assistant-mcp | pipeline_summary | read | none | CRM | quarter pipeline against quota for visible owners |
| deal-assistant-mcp | deals_needing_attention | read | none | CRM | visible open deals that break an attention rule |
| deal-assistant-mcp | renewals_due | read | none | CRM | visible customers with a renewal date in a range |
| deal-assistant-mcp | pipeline_changes | read | none | CRM | visible deals that changed since a weekly snapshot |
| deal-assistant-mcp | list_my_pending_approvals | read | none | Approval queue | proposals waiting for the caller, and the caller's own |
| deal-assistant-mcp | propose_deal_update | write | required | Approval queue | a pending proposal for a deal's next step, close date, amount or stage |
| deal-assistant-mcp | approve | write | required | Approval queue | overlay file entry for an approved proposal |
| deal-assistant-mcp | reject | write | required | Approval queue | marks a proposal rejected, changes no deal |
| inbound-lead-qualification | read_form_leads | read | none | Documents and notes | form submissions (synthetic) |
| inbound-lead-qualification | read_crm_accounts | read | none | Shared data files | accounts, deals, customers, reps (shared synthetic data) |
| inbound-lead-qualification | read_enrichment | read | none | Shared data files | enrichment stand-in table |
| inbound-lead-qualification | create_lead | write | auto-logged | CRM | CRM lead record (file stand-in) |
| inbound-lead-qualification | attach_to_account | write | auto-logged | CRM | link of the lead and message to an account (file stand-in) |
| inbound-lead-qualification | create_task | write | auto-logged | CRM | task for the assigned rep (file stand-in) |
| inbound-lead-qualification | send_first_reply | write | required | Outbound messages | outbound email to the lead (file stand-in) |
| knowledge-assistant | search_documents | read | none | Documents and notes | document library (generated markdown files) |
| knowledge-assistant | read_shared_data | read | none | Shared data files | accounts, deals, customers and solution requests (shared CSV files) |
| knowledge-assistant | answer_in_chat | read | none | Chat reply | reply shown to the person who asked, read only |
| knowledge-assistant | send_weekly_note | write | required | Outbound messages | internal send to the sales team (outbox folder) |
| knowledge-assistant | send_gap_digest | write | required | Outbound messages | internal send to the docs owner (outbox folder) |
| meeting-to-crm | read_note | read | none | Documents and notes | meeting note files |
| meeting-to-crm | read_deal_record | read | none | CRM | CRM stand-in, deal record |
| meeting-to-crm | log_meeting | write | auto-logged | CRM | CRM meeting log and two-sentence summary |
| meeting-to-crm | set_next_step | write | auto-logged | CRM | CRM next step and its date |
| meeting-to-crm | add_stakeholder | write | auto-logged | CRM | CRM stakeholder list |
| meeting-to-crm | add_risk | write | auto-logged | CRM | CRM risk flags |
| meeting-to-crm | set_competitor | write | auto-logged | CRM | CRM competitor label |
| meeting-to-crm | update_close_date | write | required | CRM | CRM close date |
| meeting-to-crm | update_amount | write | required | CRM | CRM annual amount |
| meeting-to-crm | update_seats | write | required | CRM | CRM seat count |
| outbound-org-maps | read_contact_directory | read | none | Shared data files | stand-in contact directory (inputs/contacts.csv) |
| outbound-org-maps | read_target_list_and_signals | read | none | Shared data files | target list, suppression list and signal feed (inputs/) |
| outbound-org-maps | write_account_note | write | auto-logged | CRM | CRM stand-in: one note per account with the map and coverage gaps (out/crm/notes.jsonl) |
| outbound-org-maps | create_plan_task | write | auto-logged | CRM | CRM stand-in: one task per account with the touch plan (out/crm/tasks.jsonl) |
| outbound-org-maps | release_outreach_draft | write | required | Outbound messages | outbox stand-in: an approved draft ready for a rep to send (out/crm/outbox.jsonl) |
| partner-compliance-audit | read_application_documents | read | none | Documents and notes | applicant text documents (synthetic) |
| partner-compliance-audit | read_page_snapshots | read | none | Documents and notes | monthly page snapshots, one JSON Lines file per month (synthetic) |
| partner-compliance-audit | read_certification_register | read | none | Findings register | certification register and customer permission list |
| partner-compliance-audit | confirm_finding | write | required | Findings register | findings register: a reviewer confirms or dismisses a finding |
| partner-compliance-audit | send_onboarding_result | write | required | Outbound messages | outbox: result sent to an applicant |
| partner-compliance-audit | send_partner_notice | write | required | Outbound messages | outbox: content notice sent to a partner |
