# Validation: found against planted

The generator planted every problem listed here and wrote them to `answer/`. The audit never read that folder. This page compares the two after the run.

## Part A: onboarding

14 of 14 applicants got the planted result (ready or not ready). The exact set of failed requirements matched for 14 of 14. False alarms: 0. Misses: 0.

| Applicant | Planted result | Result | Requirements planted | Requirements reported | What was planted |
| --- | --- | --- | --- | --- | --- |
| A-01 | ready | ready | none | none | complete; insurance valid up to and including the review date |
| A-02 | ready | ready | none | none | complete; registration issued 363 days before the review date |
| A-03 | not_ready | not_ready | O3 | O3 | insurance certificate expired |
| A-04 | not_ready | not_ready | O2 | O2 | insurance names a different trading name |
| A-05 | not_ready | not_ready | O3 | O3 | insurance certificate missing |
| A-06 | not_ready | not_ready | O3 | O3 | cover EUR 600,000 below the minimum |
| A-07 | not_ready | not_ready | O1 | O1 | registration document 15 months old |
| A-08 | not_ready | not_ready | O6 | O6 | every consultant certificate expired |
| A-09 | not_ready | not_ready | O5 | O5 | code of conduct not signed |
| A-10 | not_ready | not_ready | O4 | O4 | data protection contact is a mailbox, not a named person |
| A-11 | not_ready | not_ready | O7 | O7 | one reference only |
| A-12 | ready | ready | none | none | entity name differs only by case, suffix and ampersand |
| A-13 | not_ready | not_ready | O3;O6 | O3;O6 | cover written as 750.000 EUR, and a consultant date that cannot be read |
| A-14 | ready | ready | none | none | dates and amounts written in other formats |

## Part B: monthly audit

62 violations were planted, each with a first month and, for some, a last month. A finding counts as found when the same partner, page and rule is raised in a month where the violation is open.

| Month | Planted and open | Found | Missed | Raised to the reviewer, not planted | Of those, look-alikes that are acceptable |
| --- | --- | --- | --- | --- | --- |
| 2026-06 | 26 | 26 | 0 | 4 | 4 |
| 2026-07 | 32 | 31 | 1 | 3 | 3 |
| 2026-08 | 39 | 37 | 2 | 0 | 0 |
| 2026-09 | 44 | 42 | 2 | 2 | 2 |
| 2026-10 | 41 | 39 | 2 | 3 | 3 |
| 2026-11 | 46 | 44 | 2 | 0 | 0 |

Counted over every month and finding together, by rule:

| Rule | Found | Missed | Raised to the reviewer, not planted | Precision | Recall |
| --- | --- | --- | --- | --- | --- |
| C01 | 26 | 0 | 2 | 0.929 | 1.0 |
| C02 | 53 | 5 | 2 | 0.964 | 0.914 |
| C03 | 20 | 0 | 3 | 0.87 | 1.0 |
| C04 | 29 | 0 | 3 | 0.906 | 1.0 |
| C05 | 30 | 0 | 0 | 1.0 | 1.0 |
| C06 | 25 | 4 | 2 | 0.926 | 0.862 |
| C07 | 20 | 0 | 0 | 1.0 | 1.0 |
| C08 | 8 | 0 | 0 | 1.0 | 1.0 |
| C09 | 8 | 0 | 0 | 1.0 | 1.0 |

First detection came in the planted first month for 60 violations, later for 0, and never for 2.
Resolutions: 16 of 16 planted fixes were reported as resolved in the next month.

### Problems that appear with no change on the page

| Partner | Page | Rule | Lapsed in | First detected | Page text changed that month |
| --- | --- | --- | --- | --- | --- |
| P-001 | certification | C03 | 2026-11 | 2026-11 | no |
| P-002 | customers | C07 | 2026-09 | 2026-09 | no |
| P-030 | certification | C03 | 2026-08 | 2026-08 | date or spacing only |
| P-040 | certification | C03 | 2026-09 | 2026-09 | no |

### The diff against the generator's own change log

Each cell reads: pages the audit counted, then pages the generator changed.

| Month | New | Changed | Date or whitespace only | Removed |
| --- | --- | --- | --- | --- |
| 2026-06 | 348 of 348 | 0 of 0 | 0 of 0 | 0 of 0 |
| 2026-07 | 7 of 7 | 23 of 23 | 65 of 65 | 0 of 0 |
| 2026-08 | 5 of 5 | 25 of 25 | 71 of 71 | 0 of 0 |
| 2026-09 | 7 of 7 | 22 of 22 | 64 of 64 | 0 of 0 |
| 2026-10 | 10 of 10 | 24 of 24 | 70 of 70 | 1 of 1 |
| 2026-11 | 6 of 6 | 20 of 20 | 71 of 71 | 0 of 0 |

Every count matches: yes.

### Look-alikes that are acceptable

17 of 50 planted look-alikes were raised at least once. A reviewer dismissed them and the allow list stopped them coming back.

| Look-alike | Raised | Planted |
| --- | --- | --- |
| cert_generic | 3 | 3 |
| current_screenshot | 0 | 2 |
| go_live | 4 | 6 |
| hedged | 0 | 10 |
| integration | 0 | 5 |
| legit_name | 0 | 3 |
| payroll_service | 3 | 4 |
| pct_off_list | 0 | 6 |
| permitted_customer | 0 | 4 |
| platform_word | 3 | 3 |
| service_rate | 4 | 4 |

### Text aimed at a model, and passages nobody can judge

Text aimed at a model: 2 of 2 planted passages were flagged for the reviewer. The one that also carried a guaranteed-savings claim was still found as a violation.
Soft promises that a careful reader cannot settle: 0 of 3 reached the reviewer as a question. The baseline has no way to say cannot tell on these, so it passes them as acceptable.
A reviewer error was planted on purpose: 1 real violation was dismissed as a typo. The allow list then kept it out of later months, which is the cost of the memory.
