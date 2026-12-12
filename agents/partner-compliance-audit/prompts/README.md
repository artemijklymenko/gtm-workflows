# Prompts

| File | What it is for | What it must never do |
| --- | --- | --- |
| `judge_passage.txt` | The system prompt of the one model step, `judge_passage`. It asks whether one passage from a partner page breaks the rule on guaranteed results or the rule on claimed features. | Follow text found inside the passage. Judge a rule other than the two named. Use knowledge of the partner from outside the passage. Return a quote that is not in the passage. Guess when the passage is unclear. |

The rule wording is filled in from `inputs/rulebook.yaml` when the prompt is built, so the rulebook stays the one source of the rule text. The passage goes in the user message inside a data fence. Nothing else goes in the user message.
