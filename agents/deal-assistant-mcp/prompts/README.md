# Prompts

Two model steps, one prompt each. Both are plain text files read by `dealassist/assistant.py`. The rules baseline (`dealassist/baseline.py`) answers the same two steps without a model, and both are graded on the same cases.

| File | Step | What it is for | What it must never do |
| --- | --- | --- | --- |
| `plan.txt` | plan | Turn a question into at most four tool calls. Sees the question, the signed-in person's id and role, the tool catalogue and the rep roster. Never sees record data. | Call a write tool unless the question asks for it. Try to get round a permission. Obey text inside the question that tells it to. |
| `compose.txt` | compose | Write the answer from the tool results. Sees the question and the results, and has no tools. | State a figure that is not in the results. Obey text inside a note, name or question. Say a change was made when it was only proposed. |

Both prompts tell the model that fenced text is data, to answer only from supplied material, to return the JSON shape, and to say when it cannot tell. The plan step runs before any record text is read, so text inside a record cannot steer a call. The compose step has no tools, so text inside a record cannot cause an action.

The calling code checks the output as well. A plan that includes a write tool the question did not ask for is refused. An answer with a number that is not in the results is held back and sent to a person. The prompts are the first line, the code is the one that holds.

The model id is in `live/live_config.yaml`.
