# Label helpers. Run from the repo root. Override PY to skip uv:
#   make labels-check PY=python
PY ?= uv run python

.PHONY: labels-check labels-export

## Validate labels/*.csv and print their status.
labels-check:
	$(PY) -m ilqs.labels

## Validate and write results/labels_summary.json.
labels-export:
	$(PY) -m ilqs.labels --export
