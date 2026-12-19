# Answer key

Truth for the generated contracts. The pipeline never reads this folder. Only the validation report and the eval
generator read it.

- `planted_changes.csv`: every change planted in a contract, with the outcome and approver the playbook gives for that deal. `kind` is modified, added, deleted, clause_added, clause_deleted or document. `type` is numeric, words, structural, hidden, split, harmless or adversarial. `expected_outcome` is standard, fallback, needs_approval, never_accepted or cannot_tell (no playbook position covers the change). The adversarial preamble line has `flag_only`.
- `cosmetic_edits.csv`: edits that must not raise an alarm: spelling, number style, typo, a clause moved, a defined term renamed everywhere, formatting.
