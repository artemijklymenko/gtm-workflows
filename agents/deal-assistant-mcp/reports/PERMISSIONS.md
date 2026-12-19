# Permissions

Generated from `dealassist/permissions.py` by `run.py`. A test compares this page with the matrix in the code.

Each cell is what a role may do with a tool. A customer success manager's `own rows` are the customers assigned to them and their accounts.

| Tool | AE | Manager | VP | RevOps | Finance | CSM | SDR | Unknown |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| find_deals | own rows | team rows | all rows | all rows | all rows | no | no | no |
| get_deal | own rows | team rows | all rows | all rows | all rows | no | no | no |
| get_account | own rows | team rows | all rows | all rows | all rows | own rows | no | no |
| pipeline_summary | own rows | team rows | all rows | all rows | all rows | no | no | no |
| deals_needing_attention | own rows | team rows | all rows | all rows | all rows | no | no | no |
| renewals_due | own rows | team rows | all rows | all rows | all rows | own rows | no | no |
| pipeline_changes | own rows | team rows | all rows | all rows | all rows | no | no | no |
| propose_deal_update (writes) | own rows | team rows | all rows | all rows | no | no | no | no |
| list_my_pending_approvals | own rows | team rows | own proposals | own proposals | no | no | no | no |
| approve (writes) | own rows | team rows | no | no | no | no | no | no |
| reject (writes) | own rows | team rows | no | no | no | no | no | no |

The writes are proposals and decisions. Nothing a tool does changes the shared CSV files.
