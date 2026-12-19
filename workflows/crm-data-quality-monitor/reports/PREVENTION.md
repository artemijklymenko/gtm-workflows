# Prevention: stop the five most frequent findings at the point of entry

Frequency is the number of distinct findings opened over the 45 days in the full-monitor world. The two duplicate tiers count as one problem. The settings are written in CRM-neutral words. Synthetic data, invented company.

## 1. ACC-OWNER-INACTIVE (111 findings)

- What arrives: Account owner is deactivated or not a known user.
- Setting that would stop it: A rule on the user-deactivation screen: the save is refused until every owned account and open deal has a new owner.
- What still gets through: People who leave through a route that skips that screen, such as a bulk import.
- What it breaks: buying-signal-routing (signals route to a person who no longer reads them); segment-coverage (coverage counts an owner who is gone)

## 2. ACC-DUP-LIKELY (79 findings (likely and possible tiers together))

- What arrives: Two accounts score at or above the likely threshold on name, domain, city, country and phone.
- Setting that would stop it: Search by name and web domain before an account is created, show matches, and make domain required.
- What still gets through: Duplicates with different names and domains.
- What it breaks: forecast-and-pipeline (one customer is counted as two in pipeline coverage); ai-account-scoring (history is split, so both scores are weak); buying-signal-routing (two owners chase one buyer)

## 3. CON-EMAIL-FORMAT (66 findings)

- What arrives: Email has capital letters or stray spaces.
- Setting that would stop it: Trim and lower-case email in the save step.
- What still gets through: Addresses entered by a route that skips the save step.
- What it breaks: this build (the same person appears twice when emails differ only by case)

## 4. DEAL-OWNER-INACTIVE (45 findings)

- What arrives: Open deal owner is deactivated or not a known user.
- Setting that would stop it: The same rule on deactivation, covering open deals.
- What still gets through: Deals reassigned to another inactive user.
- What it breaks: forecast-and-pipeline (nobody updates the deal, and quota attribution is wrong); buying-signal-routing (signals reach a person who is gone)

## 5. ACC-COUNTRY-VARIANT (43 findings)

- What arrives: Country is spelled differently from the standard list (case, local name, code, stray spaces).
- Setting that would stop it: Replace the free-text country field with a pick list.
- What still gets through: Imports that bypass the field settings.
- What it breaks: segment-coverage (territory and segment counts split one country into several)

The monitor stays useful after these are in place. Entry rules do not cover imports, integrations and records that were already wrong.
