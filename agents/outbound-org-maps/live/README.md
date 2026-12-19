# Live run

Wired and not run. `run_request.yaml` says `run: false`. To score a model on the same 200 cases the baseline faced, set `run: true`, put a key in the environment and run `python -m agentkit.live agents/outbound-org-maps` from the repository root. The model id is in `live_config.yaml`. Results go to `live/results/` and `reports/EVALS.md` shows them next to the baseline once that folder exists.
