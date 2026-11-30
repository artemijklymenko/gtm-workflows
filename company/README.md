# Nethbrook: company brief

Nethbrook is a fictional B2B SaaS company. It sells workforce scheduling and dispatch software to companies that run field teams: drivers, technicians, nurses, store staff. Everything here is invented. The same facts are in `company.yaml`, which the data generator reads.

All money is in EUR. The fiscal year is the calendar year. Q1 is January to March, and so on.

## What Nethbrook sells

**Platform licence.** Priced per seat per month. Three tiers.

| Tier | List price per seat per month |
|---|---|
| Team | 14.00 |
| Business | 24.00 |
| Enterprise | 38.00 |

**Add-ons.** Sold on top of the platform.

| Add-on | List price |
|---|---|
| Advanced Analytics | 6,000 per year, flat |
| API Access | 4,800 per year, flat |
| Premium Support | 3.00 per seat per month |

**Onboarding.** One-time fee. Standard is 4,500. Enterprise is 15,000.

Billing can be monthly, quarterly or annual. Annual is standard.

## Segments

There are six segments. Size bands: SMB is up to 100 employees, Mid-Market is 101 to 1,000, Enterprise is above 1,000.

| Segment | Vertical | Size band |
|---|---|---|
| Logistics Mid-Market | Logistics | Mid-Market |
| Logistics Enterprise | Logistics | Enterprise |
| Field Services SMB | Field Services | SMB |
| Field Services Mid-Market | Field Services | Mid-Market |
| Retail Mid-Market | Retail | Mid-Market |
| Healthcare Mid-Market | Healthcare | Mid-Market |

## Team

20 people.

| Role | Count | Notes |
|---|---|---|
| VP Sales | 1 | Ingrid Solheim |
| Sales Managers | 2 | Tomas Brandt, Elena Marchetti. Four AEs each. |
| Account Executives | 8 | Each covers two or three segments. Annual quota 200,000 to 900,000, set by territory size. |
| SDRs | 4 | Source outbound deals. |
| Head of Finance | 1 | Anders Holm |
| RevOps Lead | 1 | Mina Okafor |
| Customer Success Managers | 3 | Each owns a share of customers. |

Who covers what:

| AE | Manager | Segments |
|---|---|---|
| Jonas Weiler | Tomas Brandt | Logistics MM, Logistics Enterprise |
| Lucia Ferrer | Tomas Brandt | Logistics Enterprise, Field Services MM, Retail MM |
| Mateusz Krol | Tomas Brandt | Field Services SMB, Field Services MM |
| Sofie Dahl | Tomas Brandt | Retail MM, Healthcare MM, Field Services SMB |
| Niamh Gallagher | Elena Marchetti | Logistics MM, Field Services MM |
| Pieter van Dalen | Elena Marchetti | Logistics Enterprise, Retail MM |
| Alina Rusu | Elena Marchetti | Field Services SMB, Healthcare MM, Field Services MM |
| Hugo Lambert | Elena Marchetti | Retail MM, Logistics MM, Healthcare MM |

## Sales stages

Deals move forward through these stages. Each stage has an exit rule.

| Stage | Exit criteria |
|---|---|
| Discovery | A first call was held and a named contact confirmed a real scheduling or dispatch problem. |
| Qualified | A budget owner is named. Rough seat count, timeline and current tooling are agreed. At least 20 field workers. |
| Solution Fit | A demo or pilot ran against the customer's own scenarios. Technical needs confirmed. The champion says it fits. |
| Proposal | A written quote is sent. The sponsor has seen the price. Decision process and date are agreed. |
| Negotiation | Commercial terms are being finalised. Exit is a signed order form (Closed Won) or a no (Closed Lost). |
| Closed Won | Signed order form received. |
| Closed Lost | The buyer said no, or no reply for 120 days. A loss reason is recorded. |

## Forecast categories

| Category | Meaning |
|---|---|
| Pipeline | Open, not expected this quarter, or too early to say. |
| Best Case | Could close this quarter if things go well. Not a promise. |
| Commit | The rep stakes the number on it. Only commercial terms are left. |
| Closed | No longer open. Check the stage for won or lost. |

## Standard commercial terms

- 12-month contract
- Annual billing
- Net 30 payment terms

Exceptions exist and are not rare: 24 or 36 month contracts, month-to-month, Net 45 or Net 60, quarterly or monthly billing, and discounts above the normal range.

## Where the data is

`../data/` holds the generator and the generated CSV files. Start with `../data/README.md`.
