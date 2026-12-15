# prevents: a repo with no single test, mutation and regen entry point
PYTHON ?= python3

.PHONY: test mutants regen

test:
	$(PYTHON) -m pytest -q tests

mutants:
	/usr/bin/python3 -I mutants.py

regen:
	/usr/bin/python3 -I regen.py

.PHONY: selftest
selftest: mutants  ## planted-bug run: every planted bug must be caught
