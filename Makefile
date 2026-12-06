# One command per step. `make figures` works right after cloning; the other targets need the data described in docs/DATA.md.
PY ?= python3
RUNS ?= runs
LABELS ?= data/labels.csv
RF ?= data/rf_107.csv.gz
ROWS ?= data/failing_rows.parquet

.PHONY: install setup inputs smoke run status analysis figures web all
install:        ## Python packages for the analysis
	$(PY) -m pip install -r requirements.txt
setup:          ## one-time download of the Chromium study history (about 3 GB)
	$(PY) framework/flaky.py setup
inputs:         ## build the agent inputs from the feature-matrix rows (no labels are read)
	$(PY) framework/build_inputs.py --rows $(ROWS)
smoke:          ## 2 agent runs to check the installation
	$(PY) framework/flaky.py run --limit 2
run:            ## the full experiment: 963 agent runs, resumable
	$(PY) framework/flaky.py run
status:
	$(PY) framework/flaky.py status
analysis:       ## metrics, bootstrap confidence intervals, baseline comparison -> results/*.json
	$(PY) analysis/analyze.py --runs $(RUNS) --labels $(LABELS)
	$(PY) analysis/compare_rf.py --runs $(RUNS) --labels $(LABELS) --rf $(RF)
figures:        ## results/*.json -> results/figures/*.png
	$(PY) analysis/make_figures.py
web:            ## results browser on http://localhost:5173
	cd web && npm install && npm run dev
all: setup inputs run analysis figures   ## everything, from the raw history to the figures
