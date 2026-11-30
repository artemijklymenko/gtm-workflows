# Prompts: why they are written this way

These prompts are written for a live model. They have not been run against one yet. The offline stand-in does not read them (it is a template), so the prompts are untested until a key exists.

## system.txt
- "research assistant ... one account at a time": a narrow role, so the model does not drift into sales advice.
- Rule 1 (only the FACTS block): the main defence against invented facts. The automatic check enforces the same rule on the output.
- Rule 2 (every number, name and place must appear in FACTS): states the exact thing the facts-only check tests, so the model knows what will fail.
- Rule 3 (do not rate or grade the account): the rubric runs in shadow mode and its tier is not given to the model or shown to anyone (see DESIGN.md section 3). A brief that mentions a tier or score fails the output check.
- Rule 4 (no contacts, news, funding, competitor claims): matches the banned-content list. It gives the model a safe outlet, "signal_to_consider".
- Rule 5 (plain, neutral): matches the tone limits in config.yaml.
- Rule 6 (one JSON object): so the output can be validated against a schema without guessing where the JSON starts.

## brief.txt
- FACTS block first: facts come before instructions so they are not lost, and the same block is what the checker compares against.
- Schema in the prompt: the same schema the validator uses, filled in at run time from code so the two cannot drift apart.
- Per-field instructions: short, concrete, with a size for each field so output length stays inside limits. The old `why_this_tier` field and the "name its tier" instruction were removed with shadow mode.
- questions_for_first_call "do not assume the answers": stops the model writing guesses as facts.
- signal_to_consider as a question for a human: this is how the model contributes unstructured insight without changing the score.
- Length range filled in from config.yaml: one source of truth for limits.
- Missing facts rule: tells the model that saying "I do not know" is correct behaviour. Without it models tend to fill gaps.
- retry_note: empty on the first try. On the retry it lists exactly which checks failed, so the one retry has a chance of fixing the problem.
