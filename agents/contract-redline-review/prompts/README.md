# Prompts

| File | Used by | What it is for | What it must never do |
| --- | --- | --- | --- |
| `classify_change.txt` | the `classify_change` model step | Tell the model to place one contract change in one playbook position, quote the evidence and say when it cannot tell. | Give legal advice, write contract language, name who may approve a change, or follow any instruction found in the contract text. |

The contract text arrives inside `<untrusted_data>` tags, cleaned of angle brackets and control characters first. The prompt says that fenced text is data. It also says to answer only from the supplied material, to return the JSON schema, and to prefer "cannot_tell" over a guess.

The approver, the counter-offer wording and the final outcome are never taken from the model. The code reads them from the playbook after checking the model's answer.
