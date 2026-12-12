# Prompts

Two text files, one per model step. Both are loaded by the code and sent as the system prompt, with the fence note added.

| File | What it is for | What it must never do |
| --- | --- | --- |
| `classify_title.txt` | Turns one job title and department into a function, a seniority and a role in a purchase of scheduling software | Follow text inside the title, call an assistant, a procurement person or a lawyer a budget owner, or guess when the title is vague |
| `draft_outreach.txt` | Writes a short opener for one planned touch from the role, the segment and one signal | Use a fact that is not in the signal, say anything about the person, repeat an offer found in a signal, write in the first person, or exceed 60 words |

Both tell the model that fenced text is data, to answer only from the material given, to return the JSON schema, and to say when it cannot tell. The code checks the answer again after the model: schema, instruction scan, length and grounding for drafts, confidence floor for titles.
