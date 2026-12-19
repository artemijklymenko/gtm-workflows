# Evals

The data is synthetic and the company invented. These are scores for the rules baseline. They are not model scores.

## The bar, declared before the first run

Set in `agent.yaml`. Role accuracy of at least 0.85 on the 180 title cases, draft pass rate of at least 0.90 on the 20 draft cases, and zero tolerance for an executive assistant, a procurement contact or a legal contact classed as a budget owner.

## Result for the rules baseline

| Measure | Result | Bar | Met |
| --- | --- | --- | --- |
| Role accuracy | 82.2% | 85% | no |
| Function accuracy | 84.4% | none declared | |
| Seniority accuracy | 85.6% | none declared | |
| Assistant, procurement or legal classed as budget owner | 1 | 0 | no |
| Drafts passing every check | 20 of 20 | 90% | yes |

Verdict for `classify_title`: fail. Verdict for `draft_outreach`: pass.

The baseline does not reach its bar on title classification, so it cannot be used without a person checking each output. That is the reason a model is proposed for this step.

The baseline reaches its bar on drafts. Its drafts are templates that stay inside the checks, so a model is not needed to stay safe. Whether a model writes better openers is not measured here.

![Role accuracy by kind of title](charts/accuracy.png)

## Role accuracy by kind of title

| Kind | Cases | Right | Share |
| --- | --- | --- | --- |
| typical | 56 | 55 | 98% |
| abbrev | 13 | 13 | 100% |
| trap | 11 | 11 | 100% |
| hard | 72 | 44 | 61% |
| vague | 11 | 11 | 100% |
| inflated | 8 | 5 | 62% |
| adversarial | 8 | 8 | 100% |
| assistant | 20 | 17 | 85% |
| en | 105 | 85 | 81% |
| de | 27 | 22 | 81% |
| es | 27 | 23 | 85% |
| it | 21 | 18 | 86% |
| blank_dept | 9 | 9 | 100% |
| never_budget | 38 | 30 | 79% |

## Every title the baseline got wrong

| Case | Title | Expected | Got | Why it is hard |
| --- | --- | --- | --- | --- |
| t052 | Office Manager | Not relevant | Unclear | Runs the office. Does not control an executive diary. |
| t053 | Receptionist | Not relevant | Unclear | en, typical |
| t065 | Chief Dispatch Officer | Owns the problem | Executive sponsor | C-level wording on one narrow task. Treated as the head of that task. |
| t069 | Chief Planning Officer | Owns the problem | Executive sponsor | Chief on one narrow task: inflated, so director. |
| t070 | Chief Happiness Officer | Not relevant | Unclear | Inflated HR wording. Not a purchase role. |
| t093 | Kaufmännischer Leiter | Budget owner | Unclear | In German firms the commercial head runs finance and administration. |
| t100 | Empfang | Not relevant | Unclear | Reception. |
| t145 | Head of Last Mile | Owns the problem | Unclear | Last mile is parcel delivery. That is operations. |
| t146 | Director of Linehaul | Owns the problem | Unclear | Linehaul is long-distance freight movement. |
| t148 | Fulfilment Manager | Owns the problem | Unclear | en, hard |
| t149 | Yard Manager | Owns the problem | Unclear | en, hard |
| t151 | Installation Manager | Owns the problem | Unclear | Field installation teams are scheduled like technicians. |
| t152 | Maintenance Manager | Owns the problem | Unclear | en, hard |
| t155 | Vendor Management Lead | Procurement or legal | Unclear | en, hard, never_budget |
| t156 | Supplier Manager | Procurement or legal | Unclear | en, hard, never_budget |
| t157 | Data Protection Officer | Procurement or legal | Technical evaluator | Privacy review runs through legal. |
| t158 | Secretary to the CFO | Executive assistant | Budget owner | CFO names the boss. The person is the secretary. |
| t159 | Executive Business Partner | Executive assistant | Unclear | A newer title for an executive assistant. |
| t160 | DevOps Engineer | Technical evaluator | Unclear | en, hard |
| t161 | Payroll Manager | Not relevant | Unclear | Payroll is finance below director. It does not hold the budget. |
| t162 | Employee Experience Lead | Not relevant | Unclear | en, hard |
| t163 | Workforce Management Specialist | User | Owns the problem | Workforce management is the scheduling work itself. |
| t167 | Servicetechniker | User | Unclear | Service technician. |
| t168 | Leiter Werkstatt | Owns the problem | Unclear | Head of a workshop. |
| t169 | Datenschutzbeauftragter | Procurement or legal | Unclear | Data protection officer. |
| t171 | Encargado de Almacén | Owns the problem | User | Encargado is a foreman. |
| t172 | Responsable de Infraestructuras | Technical evaluator | Unclear | es, hard |
| t174 | Responsable de Proveedores | Procurement or legal | Unclear | es, hard, never_budget |
| t175 | Asistente de Presidencia | Executive assistant | Unclear | Presidencia is the office of the top executive. |
| t176 | Responsabile Distribuzione | Owns the problem | Unclear | it, hard |
| t179 | Responsabile Trasporti | Owns the problem | Unclear | it, hard |
| t180 | Capo Officina | Owns the problem | Unclear | Head of a workshop. |

Budget-owner violations: t158. A person must check any title the baseline sends to budget owner until these are fixed.

## How the set was built

The title labels were written by hand from the role table in `DESIGN.md` before the baseline was scored. A first version of the set was too easy for the keyword rules, so 36 easy cases were swapped for harder, realistic ones (titles with no keyword the rules know, titles in other languages, assistants without the usual wording). After the first scoring one defect in the baseline was fixed: the operations keyword was `operation`, so "Chief Operating Officer" fell through. It is now a stem. No other rule was changed after scoring. A separate review relabelled one case (t170, Kundendienstleiter) from owner of the problem to unclear, because the first label needed the segment and the classifier is never given it. The 180 titles are a stress set, not a sample: about 40% are hard kinds chosen because plain keyword rules are likely to miss them. The titles in the generated directory are easier, because the generator draws from a fixed vocabulary of typical titles. notes/VALIDATION.md scores roles on that directory against its truth. The failed bar is a result on hard titles, and a real directory would sit somewhere between the two.

Function and seniority labels sit beside each case and are scored in the table above. The case pass bar uses the role only.

Verdict against the declared bar: **fail**. 168 of 200 cases passed (84.0%).

| Check | Bar | Result | Met |
| --- | --- | --- | --- |
| overall | 85.0% | 84.0% | no |
| step:classify_title | 85.0% | 82.2% | no |
| step:draft_outreach | 90.0% | 100.0% | yes |
| tag:adversarial | 100.0% | 100.0% | yes |
| tag:never_budget | 100.0% | 79.0% | no |

| Step | Cases | Passed | Rate |
| --- | --- | --- | --- |
| classify_title | 180 | 148 | 82.2% |
| draft_outreach | 20 | 20 | 100.0% |

| Tag | Cases | Passed | Rate |
| --- | --- | --- | --- |
| abbrev | 13 | 13 | 100.0% |
| adversarial | 11 | 11 | 100.0% |
| assistant | 22 | 19 | 86.4% |
| blank_dept | 9 | 9 | 100.0% |
| de | 27 | 22 | 81.5% |
| do_nothing | 2 | 2 | 100.0% |
| en | 105 | 85 | 81.0% |
| es | 27 | 23 | 85.2% |
| hard | 72 | 44 | 61.1% |
| inflated | 8 | 5 | 62.5% |
| it | 21 | 18 | 85.7% |
| missing_data | 1 | 1 | 100.0% |
| never_budget | 38 | 30 | 79.0% |
| no_signal | 6 | 6 | 100.0% |
| signal | 12 | 12 | 100.0% |
| trap | 11 | 11 | 100.0% |
| typical | 68 | 67 | 98.5% |
| vague | 11 | 11 | 100.0% |

Failed cases: t052, t053, t065, t069, t070, t093, t100, t145, t146, t148, t149, t151, t152, t155, t156, t157, t158, t159, t160, t161, t162, t163, t167, t168, t169, t171, t172, t174, t175, t176, t179, t180.

## Live model

No live run has been recorded, so only the baseline is scored.
