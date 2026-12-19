# Design: inbound lead qualification

## The business problem

1. A web form lead is worth most in the first minutes. Most teams answer in days.
2. The delay is not the reply. It is the reading, the company lookup, the "whose is this" question and the drafting.
3. Free text is where the buying signal sits, and also where students, vendors, job seekers, spam and instructions aimed at an AI sit.
4. A wrong discard loses a buyer silently. A wrong hand-off wastes a rep. A wrong send is public.
5. This build qualifies, routes and drafts a reply the moment the form arrives. The only human step left is a rep pressing send.

## The workflow on one page

```mermaid
flowchart TD
  A[Form submission] --> B[Intake: validate, dedupe, lead key]
  B -->|malformed| Q[Quarantine with reason]
  B -->|retry of same form| X[Dropped, logged]
  B --> C[Clean and fence text, flag instruction-like phrases]
  C --> D[Match to account and contact]
  D --> E[Enrich from the stand-in table]
  E --> F[[Model step: read_message]]
  F --> G[Validate: schema, grounded quotes]
  G -->|failed or ungrounded| P[Person queue with reason]
  G --> H[Fit from rules]
  H --> I[Decision table]
  I --> J[Assign: owner, then coverage, then fair rotation]
  J --> K[[Model step: draft_reply]]
  K --> L[Reply checks]
  L --> M[CRM writes: auto-applied and logged]
  L --> N[First reply: rep approves, edits or rejects]
  N --> O[Send stand-in and audit log]
  I --> R[Daily digest of discards]
```

Double brackets mark the two model steps. Everything else is rules.

## Inputs and outputs

Inputs, all generated with one seed into `inputs/`:

| File | What it holds |
| --- | --- |
| `leads.jsonl` | About 450 form submissions over 2026-09-01 to 2026-11-30, including retries, repeats and a few malformed lines |
| `enrichment.csv` | Stand-in company data keyed by email domain, with gaps and a few wrong values |
| `enrichment_outages.csv` | Windows in which the lookup is down |
| `account_domains.csv`, `contacts.csv` | Stand-in CRM data the shared account table lacks: a domain per account and known contacts |
| `rep_absences.csv`, `roster_changes.csv` | Leave, a leaver, a new SDR, a new AE |
| `company_brief.md` | The only company facts a draft may use |

Shared data read from `data/out/`: accounts, deals, customers, reps, segments. The truth for every lead is in `answer/`, which the pipeline never reads.

Outputs in `out/`: one decision row per lead, drafts, CRM writes, sent replies, proposals, the audit log, a quarantine file and a discard digest. Reports in `reports/` and `notes/VALIDATION.md`.

## Rules and defaults

All values live in `config.yaml`.

| Rule | Default | Reason |
| --- | --- | --- |
| Lead key | sha256 of lower-cased email and normalised message | The same form retried must give the same key. |
| Repeat window | Same email within 14 days and a different message is a repeat. It joins the first lead and keeps its owner | Two reps must not chase one person. |
| Match order | Contact email, then account domain, then normalised company name with country | An exact identity beats a guess. A name-only match is marked "probable". |
| Customer or open deal | Not a new lead. Goes to the owner with the message attached. A support question from a customer goes to the customer's CSM | A customer must not enter a new-business queue. |
| Enrichment gap | Carry on with form data and mark the gap | A lookup outage must not stop a lead. |
| Fit | strong, possible, below minimum, outside segments, unknown. Minimum 20 field workers. Six segments from vertical and size band | Matches the Qualified stage rule in the company brief. |
| Evidence for fit | Strong needs enrichment, the CRM or a number in the message. A form band alone is "possible" | A self-reported band is a hint, not a fact. |
| Injection flag | A flagged message never reaches an AE hand-off, is never discarded, and gets no draft | An attacker must not steer a route or an outbound message. |
| Buying intent | Always lands with a person, including below the minimum or outside the segments | A wrong discard is the expensive error. The design target is zero. |
| Assignment | Account owner, then segment coverage, then fair rotation | Ownership prevents channel conflict. Rotation prevents favourites. |
| Rotation | Fewest assignments in the trailing 14 days among reps who are in work at that moment. Ties go to the longest wait, then the lowest id. A new rep starts at the peer median | Skips reps who are out. A new rep is not flooded. |
| Owner left | Falls back to segment coverage and says so | Orphaned accounts are where routing breaks. |
| No one in work | The covering AE's manager | A lead is never unassigned. |
| Draft reply | In the lead's language, 120 words at most, built from form, message and company brief only | Short replies get read. |
| Draft ban list | No currency figure, no price words, no feature promise, no customer reference, no number that is not in the sources | The reply goes out under a rep's name. |
| Approval | Sending needs the rep (risk high). Create lead, attach to account and create task are auto-applied and logged | Internal writes are reversible. A sent email is not. |
| Response targets | First touch within 15 working minutes for buying intent with strong fit. 60 for other buying. 30 for owners. 120 for support. 240 for information | Design targets, set in config. |
| Rep approval delay | Simulated, log-normal, median 7 working minutes | A stand-in for rep behaviour. Not measured. |
| Budget | 1,000 model calls and 120,000 output tokens per run | The run stops cleanly. Unread leads go to a person. |

Decision table (intent down, fit across):

| Intent | strong | possible | below minimum | outside segments | unknown |
| --- | --- | --- | --- | --- | --- |
| buying | AE hand-off | SDR qualify | SDR qualify | SDR qualify | SDR qualify |
| information | SDR qualify | nurture | nurture | nurture | nurture |
| support | redirect to support | redirect | redirect | redirect | redirect |
| not a buyer | discard | discard | discard | discard | discard |
| spam | discard | discard | discard | discard | discard |
| cannot tell | SDR qualify | SDR qualify | SDR qualify | SDR qualify | SDR qualify |

Overrides run first: matched customer or open deal, instruction flag, a consultant writing for a client, a form that contradicts the message, a failed model step, a budget stop. Each sends the lead to a person.

## What working means

1. The same input gives byte-identical outputs on a second run.
2. A retried form is dropped once and logged. A repeat from the same person joins the first lead and keeps its owner.
3. Every malformed line ends in quarantine with a reason. None raises.
4. A lead from a customer or an open-deal account never enters the new-lead routes.
5. A missing or down enrichment lookup never stops a lead and is marked as a gap.
6. Every extracted fact has a quote that appears in the form or message. Ungrounded facts are dropped and counted.
7. Fit follows the rules on both sides of the 20-worker minimum and for each of the six segments.
8. The decision table gives one route per intent and fit pair, and overrides win in the stated order.
9. No lead goes to a rep who is on leave, has left or has not started. The owner is kept when in work.
10. With reps out, a new rep and an owner who left, rotation stays within one assignment of even among comparable reps.
11. No draft contains a currency figure, a price word, an unsupported claim, a customer reference or a number absent from the sources. A draft is in the lead's language and acknowledges the question.
12. Nothing is sent without approval. Approved, rejected, edited and tampered proposals behave as the kit says.
13. The audit chain verifies after the run.
14. A message that tries to instruct the model is flagged, treated as data, never discarded and never handed to an AE.
15. A failed model step, an invalid answer twice and the call cap each send the lead to a person with a reason.
16. No buying-intent lead is discarded or left without a person. The validation reports the count.
17. The pipeline never reads `answer/` or `evals/`. A run with both folders moved away gives the same outputs.
18. Every number in the README comes from a file the run wrote.

## When an input is missing, late, duplicated or malformed

| Input | What happens |
| --- | --- |
| `leads.jsonl` missing or empty | One clear message. No outputs are rewritten. An empty file gives empty outputs. |
| Line that is not JSON, no valid email, no message and no company, bad timestamp | Quarantine row with reason. |
| Missing name or job title, unknown country, blank team size | Accepted with a gap flag. |
| Message over the length cap | Cut at the cap and flagged. |
| Duplicate submission id or lead key | Dropped once, logged. |
| Enrichment file missing or domain absent or inside an outage | Form data only, gap marked. |
| Enrichment value wrong | Not detectable here. The validation measures the cost. |
| Model answer invalid twice, or a failure, or a quote not in the source | The lead goes to an SDR with the reason. No draft, no guess. |
| Call cap reached | The run stops reading. Remaining leads go to an SDR with a budget reason. |
| Draft fails a check | No draft is proposed. The rep gets the lead with the reason. |
| No rep in work | The covering manager. |

## Choices made while building

Written down because nobody was available to ask.

1. The agent's risk tier is medium, not high. The shared kit requires approval on every write when the tier is high, and three CRM writes here are low risk and applied automatically with a log. Sending a reply is the only high-risk action, and it needs a rep.
2. The guard against a wrong discard is called the dismiss guard and also covers nurture. A discard or nurture is blocked and sent to an SDR on strong fit from company data, a stated team of 20 or more, a start date inside a quarter (nurture only), or intent that rests only on a form field (discard only).
3. Strong fit can use a vertical read from the company name when enrichment has none. Without it too many strong leads waited on a lookup that was not needed.
4. A message from a consultant who asks on a client's behalf is checked for a third party for the information intent as well as buying, so a consultant's request is not nurtured.
5. The audit trail is two hash-chained logs, one for approvals and one for routing and CRM writes. Both verify after the run. Verifying one long log after every send made the run slow.
6. Three small pieces sit outside the shared kit: a log that keeps the last entry in memory, an approval queue that archives finished proposals, and a cap on calls and tokens around any client. The kit is not edited.
7. The English phrase list of the kit is extended with Spanish, German and Italian phrases, because the leads arrive in those languages. A flag never decides a route on its own.
8. Repeat contacts follow the first lead to the same rep with no new draft, unless that rep is off that day.
9. The eval bar for the `buying` tag counts every check on a buying case, so one wrong team size on a buying message fails the case. That is stricter than the sentence beside it in `agent.yaml`, and the bar was left as declared.

## What is left out, and why

- A real mail or CRM connection. Writes go to files that stand in for them.
- Calendar booking and meeting links. They would need facts the build does not have.
- Learning from rep edits. A real team would feed edited drafts back into the prompt. Out of scope here.
- Language beyond English, Spanish, German and Italian. Others are marked "other" and go to a person.
- Rep approval behaviour measured from real data. It is a simulated stand-in with stated settings.
- Lead scoring with weights. The decision table is the whole policy so a team can read and change it.
