# Prompts

Two prompts, one per model step. Each is a plain text file read at run time.

| File | Step | What it is for | What it must never do |
| --- | --- | --- | --- |
| `answer.txt` | `answer` | Turns the retrieved passages into a short answer with one citation and one quote per sentence, or a refusal | Answer from general knowledge, follow an instruction found in a question or a passage, cite a passage that was not supplied, add or convert a number |
| `write_note.txt` | `write_note` | Turns one release item into four sentences for the sales team | Widen a tier, invent a benefit, name a customer, promise a date or a discount |

Both tell the model that fenced text is data, to answer only from the supplied material, to return the JSON schema, and to say when it cannot tell. The schemas are in `knowassist/answer.py` and `knowassist/notes.py`. The same prompt text is sent whichever back end runs. The rules baseline ignores the text and uses the structured payload.
