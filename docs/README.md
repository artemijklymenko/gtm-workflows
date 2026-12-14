# Docs

| Page | What it is |
| --- | --- |
| [RUNNING.md](RUNNING.md) | A five-minute start, the `make` targets, the one rule for running and testing every build, the builds that differ, how the AI agents run, and what the repo does not show. |
| [ARCHITECTURE.md](ARCHITECTURE.md) | How the repo fits together: the invented company and shared data, the three kinds of folder, how a build reads and writes, how CI finds builds, how the agent builds share one set of controls, and how the registry sits on top. |
| [MAP.md](MAP.md) | Where every build sits in the life of a customer, from the plan to the renewal. One diagram. |
| [CATALOGUE.md](CATALOGUE.md) | Every build by theme, with its question and headline result. Generated. |
| [catalogue.json](catalogue.json) | The same list as data, including each build's run and test commands. Generated. |
| [GLOSSARY.md](GLOSSARY.md) | Terms used in the builds, in plain words, in alphabetical order. Revenue operations terms and the terms used for the AI agents. |

Other places to start:

- [../README.md](../README.md) is the front page, with five builds to open first and a link to every build.
- [../CONTRIBUTING.md](../CONTRIBUTING.md) describes how a build is made: the method, the README standard, the answer-key rule, what an agent build adds and the checks a change must pass.
- [../SECURITY.md](../SECURITY.md) covers data, secrets, real names, the workflows that can reach outside services, and what the agent controls do and do not protect against.
- [../CHANGELOG.md](../CHANGELOG.md) lists changes to the repo as a whole.
- [../agentkit/README.md](../agentkit/README.md) describes the controls every AI agent shares.
- [../company/README.md](../company/README.md) describes the invented company, and [../data/README.md](../data/README.md) describes its data.
