# Report and label helpers. Run from the repo root. Override PY to skip uv:
#   make report-check PY=python
PY ?= uv run python
REPORT_DIR := docs/report
REPORT_PDF := $(REPORT_DIR)/report.pdf

.PHONY: report check-report check-draft report-sources labels-check labels-export

## Build docs/report/report.pdf with pandoc (needs pandoc and a LaTeX install).
report:
	cd $(REPORT_DIR) && pandoc -d defaults.yaml
	@echo "built $(REPORT_PDF)" >&2

## Final format check: fails on any leftover [TO WRITE], [[slot]] or [TO APPROVE].
check-report: report
	$(PY) scripts/check_report.py $(REPORT_PDF)

## Draft format check: placeholders only warn.
check-draft: report
	$(PY) scripts/check_report.py $(REPORT_PDF) --allow-placeholders

## Collect every Report: docstring section into docs/report/sources.md.
report-sources:
	$(PY) scripts/report_sources.py

## Validate labels/*.csv and print their status.
labels-check:
	$(PY) -m ilqs.labels

## Validate and write results/labels_summary.json.
labels-export:
	$(PY) -m ilqs.labels --export
