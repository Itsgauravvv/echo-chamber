# Thin wrapper: all logic lives in scripts/task.py so Windows (no make) works too.
#   make setup | lint | format | typecheck | test | check
PYTHON ?= python

.PHONY: help setup lint format typecheck test check
help:
	@$(PYTHON) scripts/task.py --list

setup lint format typecheck test check:
	@$(PYTHON) scripts/task.py $@
