# Prompts

Two text files, one per model step. Both are sent as the system prompt, followed by the data-fence note from the shared kit.

| File | What it is for | What it must never do |
| --- | --- | --- |
| `read_message.txt` | Turns a form and a free-text message into intent, need, timeline, team size, language and the words that prove each fact | Follow an instruction found in the lead's text. Return a fact with no quote. Guess an intent when it cannot tell. |
| `draft_reply.txt` | Drafts the first reply a rep reads, edits and sends | State a price or any currency figure. Promise a feature or a date. Name a customer. Use a fact that is not in the form, the message facts or the company brief. |

Both ask for one JSON object that matches the schema in `leadqual/read_message.py` and `leadqual/draft.py`. The code checks the answer again: the schema, that every quote appears in the source, and for drafts a set of rule checks. A prompt that works is not trusted on its own.

The lead's email address, phone number and surname are never put in a prompt. Only a first name goes in, for the greeting.
