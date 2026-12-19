# Run `make help` for the list. Every command runs from the repo root.
PYTHON ?= python
BUILDS := $(shell $(PYTHON) tools/ci_matrix.py --names)

.PHONY: help install test run check catalogue lint $(addprefix test-,$(BUILDS)) $(addprefix run-,$(BUILDS))

help:  ## List the targets
	@grep -E '^[a-zA-Z_-]+:.*## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*## "} {printf "  %-14s %s\n", $$1, $$2}'
	@echo "  test-<name>    Test one build, for example: make test-deal-to-invoice"
	@echo "  run-<name>     Run one build, for example: make run-deal-to-invoice"
	@echo "Builds: $(BUILDS)"

install:  ## Install everything needed to run every build offline
	$(PYTHON) -m pip install -r requirements.txt

test:  ## Test the shared data, the tools and every build (a few minutes)
	$(PYTHON) -m pytest data/tests -q
	$(PYTHON) -m pytest tools -q
	$(PYTHON) tools/ci_matrix.py --commands test | sh -e

run:  ## Rebuild every build's reports with its run command (a few minutes)
	$(PYTHON) tools/ci_matrix.py --commands run | sh -e

check: lint  ## Repo checks, catalogue check and lint. The names check runs only when GTM_NAMES_FILE is set
	$(PYTHON) tools/check_repo.py
	$(PYTHON) tools/catalogue.py --check

lint:  ## Lint with ruff
	ruff check .

catalogue:  ## Rewrite docs/CATALOGUE.md, docs/catalogue.json and the front page table
	$(PYTHON) tools/catalogue.py

$(addprefix test-,$(BUILDS)): test-%:
	$(PYTHON) tools/ci_matrix.py --commands test --only $* | sh -e

$(addprefix run-,$(BUILDS)): run-%:
	$(PYTHON) tools/ci_matrix.py --commands run --only $* | sh -e
