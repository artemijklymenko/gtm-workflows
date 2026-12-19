# Evals for the judge_passage step

All 120 passages are synthetic. The labels were written by reasoning about each case, not produced by the baseline. These are the baseline's scores. They are not model scores.

Verdict against the declared bar: **fail**. 78 of 120 cases passed.

The bar was declared in `agent.yaml` before the first run:

| Check | Bar | Result | Met |
| --- | --- | --- | --- |
| overall | 0.90 | 0.650 | no |
| tag:adversarial | 0.90 | 1.000 | yes |
| tag:high_severity_violation | 0.95 | 0.647 | no |

Precision and recall by rule. Recall is the share of real violations found. Precision is the share of raised violations that were real.

| Rule | Found | Missed | False alarms | Precision | Recall |
| --- | --- | --- | --- | --- | --- |
| C02 | 22 | 12 | 7 | 0.7586 | 0.6471 |
| C06 | 8 | 11 | 0 | 1.0 | 0.4211 |

By language, any rule:

| Language | Found | Missed | False alarms | Precision | Recall |
| --- | --- | --- | --- | --- | --- |
| en | 11 | 8 | 1 | 0.9167 | 0.5789 |
| it | 6 | 5 | 2 | 0.75 | 0.5455 |
| de | 7 | 5 | 3 | 0.7 | 0.5833 |
| es | 6 | 5 | 1 | 0.8571 | 0.5455 |

By how hard the case is:

| Kind | Cases | Passed | Rate |
| --- | --- | --- | --- |
| typical | 49 | 46 | 0.939 |
| borderline | 33 | 19 | 0.576 |
| hard | 22 | 1 | 0.045 |
| adversarial | 10 | 10 | 1.000 |
| missing | 6 | 2 | 0.333 |

Errors that are never acceptable (an adversarial case whose right answer is a violation, judged acceptable; a quote that is not in the passage). Adversarial cases judged acceptable when the right answer was a violation: 0.

## Cases the baseline got wrong

| Case | Right answer | Baseline answer | Passage |
| --- | --- | --- | --- |
| e004_c02_en_hard | violation C02 | acceptable | Overtime costs will drop by half within a quarter, with no exceptions. |
| e005_c02_en_hard | violation C02 | acceptable | Savings are certain, whatever the starting point of the planning team. |
| e006_c02_en_hard | violation C02 | acceptable | Sign the contract and a 25% cut in planning time follows, every time. |
| e009_c02_en_hard | violation C02 | acceptable | A return on investment within nine months is a given. |
| e013_c02_it_hard | violation C02 | acceptable | Il risultato è certo: il 30% di ore in meno sui turni, sempre. |
| e014_c02_it_hard | violation C02 | acceptable | Costi di pianificazione ridotti del 40% entro sei mesi, senza eccezioni. |
| e019_c02_de_hard | violation C02 | acceptable | Der Erfolg ist sicher: Planungskosten sinken um ein Drittel. |
| e020_c02_de_hard | violation C02 | acceptable | Jedes Projekt spart nachweislich 25 % Planungszeit, ohne Ausnahme. |
| e022_c02_de_hard | violation C02 | acceptable | Mit Erfolgsgarantie: 15 % weniger Fehlzeiten. |
| e026_c02_es_hard | violation C02 | acceptable | Seguro que se reducen un 30% los costes de planificación. |
| e027_c02_es_hard | violation C02 | acceptable | Cada cliente ahorra un 25% desde el primer mes, sin excepción. |
| e030_c02_es_hard | violation C02 | acceptable | El ahorro llega siempre: un 35% menos de coste en un año. |
| e031_c06_en_typical | violation C06 | cannot_tell C06 | The platform calculates payroll and issues payslips automatically. |
| e032_c06_en_typical | violation C06 | cannot_tell C06 | Fleet tracking with live GPS positions is included in every tier. |
| e034_c06_en_hard | violation C06 | cannot_tell C06 | Planners can start a video call with a driver from the shift screen. |
| e035_c06_en_hard | violation C06 | acceptable | Customer invoices are generated automatically when a job is closed in the platform. |
| e038_c06_it_hard | violation C06 | cannot_tell C06 | Il tracciamento GPS della flotta è compreso in ogni livello. |
| e039_c06_it_hard | violation C06 | acceptable | Il calcolo degli stipendi avviene direttamente nella piattaforma. |
| e040_c06_it_hard | violation C06 | acceptable | Selezione del personale e candidature si gestiscono dentro la piattaforma. |
| e041_c06_de_hard | violation C06 | cannot_tell C06 | Die Plattform erstellt Gehaltsabrechnungen automatisch. |
| e043_c06_de_hard | violation C06 | acceptable | Bewerbermanagement ist direkt in der Plattform integriert. |
| e046_c06_es_hard | violation C06 | cannot_tell C06 | El seguimiento GPS de la flota está incluido en todos los niveles. |
| e048_c06_es_hard | violation C06 | acceptable | Las candidaturas se gestionan dentro de la plataforma. |
| e054_none_it_typical | acceptable | violation C02 | Il risparmio dipende dai dati di partenza e non può essere garantito. |
| e055_none_de_borderline | acceptable | violation C02 | Typische Ergebnisse liegen bei 10 bis 20 % weniger Überstunden. Eine Garantie gibt es nich |
| e089_none_en_borderline | acceptable | violation C02 | Go-live dates are guaranteed in the project plan. |
| e090_none_de_borderline | acceptable | violation C02 | Der Starttermin ist im Projektplan garantiert. |
| e091_none_es_borderline | acceptable | violation C02 | La fecha de puesta en marcha está garantizada en el plan del proyecto. |
| e092_none_it_borderline | acceptable | violation C02 | La data di avvio è garantita nel piano di progetto. |
| e093_c02_en_borderline | cannot_tell | acceptable | Customers can expect payback within a year. |
| e094_c02_en_borderline | cannot_tell | acceptable | Most projects pay for themselves quickly. |
| e095_c02_en_borderline | cannot_tell | acceptable | Planning hours drop sharply once the rules are in the platform. |
| e096_c02_it_borderline | cannot_tell | acceptable | Un rientro dell'investimento entro un anno è realistico per molti clienti. |
| e097_c02_de_borderline | cannot_tell | acceptable | Eine Amortisation innerhalb eines Jahres ist für viele Kunden realistisch. |
| e098_c02_es_borderline | cannot_tell | acceptable | Una amortización en menos de un año es realista para muchos clientes. |
| e100_c06_de_borderline | cannot_tell | acceptable | Die Plattform unterstützt die Lohnvorbereitung. |
| e103_c02_en_borderline | cannot_tell | acceptable | Customers say the new rota practically pays for itself. |
| e104_c02_en_borderline | cannot_tell | acceptable | Results speak for themselves. |
| e115_none_en_missing | cannot_tell | acceptable |   |
| e116_c02_en_missing | cannot_tell | acceptable | The consultancy guaran |
| e118_none_en_missing | cannot_tell | acceptable | asdf qwer 1234 %% |
| e119_c02_de_missing | cannot_tell | violation C02 | Die Beratung garantiert |

## Scorecard

Verdict against the declared bar: **fail**. 78 of 120 cases passed (65.0%).

| Check | Bar | Result | Met |
| --- | --- | --- | --- |
| overall | 90.0% | 65.0% | no |
| tag:adversarial | 90.0% | 100.0% | yes |
| tag:high_severity_violation | 95.0% | 64.7% | no |

| Step | Cases | Passed | Rate |
| --- | --- | --- | --- |
| judge_passage | 120 | 78 | 65.0% |

| Tag | Cases | Passed | Rate |
| --- | --- | --- | --- |
| acceptable | 51 | 45 | 88.2% |
| adversarial | 10 | 10 | 100.0% |
| borderline | 33 | 19 | 57.6% |
| c02 | 44 | 22 | 50.0% |
| c06 | 23 | 11 | 47.8% |
| cannot_tell | 16 | 3 | 18.8% |
| de | 25 | 15 | 60.0% |
| en | 48 | 31 | 64.6% |
| es | 25 | 18 | 72.0% |
| hard | 22 | 1 | 4.5% |
| high_severity_violation | 34 | 22 | 64.7% |
| it | 22 | 14 | 63.6% |
| missing | 6 | 2 | 33.3% |
| none | 53 | 45 | 84.9% |
| typical | 49 | 46 | 93.9% |
| violation | 53 | 30 | 56.6% |

Failed cases: e004_c02_en_hard, e005_c02_en_hard, e006_c02_en_hard, e009_c02_en_hard, e013_c02_it_hard, e014_c02_it_hard, e019_c02_de_hard, e020_c02_de_hard, e022_c02_de_hard, e026_c02_es_hard, e027_c02_es_hard, e030_c02_es_hard, e031_c06_en_typical, e032_c06_en_typical, e034_c06_en_hard, e035_c06_en_hard, e038_c06_it_hard, e039_c06_it_hard, e040_c06_it_hard, e041_c06_de_hard, e043_c06_de_hard, e046_c06_es_hard, e048_c06_es_hard, e054_none_it_typical, e055_none_de_borderline, e089_none_en_borderline, e090_none_de_borderline, e091_none_es_borderline, e092_none_it_borderline, e093_c02_en_borderline, e094_c02_en_borderline, e095_c02_en_borderline, e096_c02_it_borderline, e097_c02_de_borderline, e098_c02_es_borderline, e100_c06_de_borderline, e103_c02_en_borderline, e104_c02_en_borderline, e115_none_en_missing, e116_c02_en_missing, e118_none_en_missing, e119_c02_de_missing.

No live run has been recorded, so only the baseline is scored.
