# Change log

One entry per change, in the order the changes were made. Each entry says what changed, why, and what the
test runs showed before and after. Every number comes from a real run of `python -m pytest -q`,
`python scripts/exhaustive_check.py` and `python hubspot/render_formulas.py --check`.

These changes follow an independent review of the project. Rule changes that need the owner's decision are
marked "for Artem to confirm" and are also listed in DESIGN.md section 7.

Baseline before any change in this log: 164 tests passed. The exhaustive check ran 62,292 generated quotes
with 0 mismatches. The formula file was up to date.

## A1. Reasons are tested

Why: the review changed the payment-terms reason to name the discount rule's approver. All 164 tests and the
exhaustive check still passed, because nothing looked at the reason text.

What changed:
- New `tests/test_reasons.py` (16 tests). Exact-text tests for each kind of reason: discount (Sales Manager,
  VP Sales, Finance), term with a note, term without a note, payment terms, and "No approval needed". Plus tests
  where the three rules ask for three different approvers, and where two rules ask for the same approver.
  The approver labels in these tests are typed in, not read from the YAML.
- New grid-wide structural check, `reason_problems` in `tests/quote_grid.py`, called for every quote by
  `find_mismatches` (so by pytest and by the exhaustive check). Each rule that asks for an approver must have
  exactly one reason, in the order discount, term, payment terms. That reason must name the label of the approver
  that rule asked for, and no other approver's label. When no rule asks, there is one "No approval needed" reason.

Choice: structural check, not oracle-written reasons. An oracle that writes its own reason text would need the
same wording logic as the engine, so it would become a copy of the engine and agree with it even when both are
wrong. The structural check states only what must be true (right rule, right label) and shares no wording code.

Tests: 164 passed before, 180 passed after. Exhaustive check: 62,292 quotes, 0 mismatches before and after.
Formula check: up to date.

Proof that the new checks can fail. The review's breakage (payment-terms reason names the discount rule's
approver) was applied to a scratch copy under /tmp:
- Old test suite and old exhaustive check on the broken engine: 164 passed, 0 mismatches. The bug was invisible.
- New test suite on the broken engine: 6 failed, 174 passed. The exhaustive check reported 11,794 mismatches
  in 62,292 quotes.
- The real engine was not changed by this proof.
