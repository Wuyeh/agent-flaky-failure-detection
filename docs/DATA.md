# Data: what is in this repository and what is not

## In the repository

| File | Content |
|---|---|
| `results/summary.json` | All aggregated metrics of the 963 runs with bootstrap intervals (written by `analysis/analyze.py`) |
| `results/rf_baseline.json` | Agent and random-forest baseline on the same 107 pipelines (written by `analysis/compare_rf.py`) |
| `results/manual_review.json` | Aggregated result of the blind manual review of the 321 base-condition runs |
| `results/agent_runs.csv` | One row per run: pipeline id, tested commit, condition, repeat, verdict, confidence, named culprit commit, number of tool calls, duration. No label and no correctness |
| `results/figures/` | The figures of the README (written by `analysis/make_figures.py`) |

## Not in the repository

The study builds on data of other authors. These files are not redistributed here; they are read from a local,
git-ignored `data/` folder.

| Local file | What it is | Where it comes from |
|---|---|---|
| `data/failing_rows.parquet` | Feature-matrix rows (one per failing test execution) of the 107 investigated pipelines, with the tested commit | Chromium feature matrix in the replication package of *Cost-Aware Active Learning for Flaky Test Failure Detection from Readily Available CI and VCS Data* (Leinen et al.), together with the tested commit of each pipeline from the underlying CI dataset |
| `data/labels.csv` | `pipeline_id, assigned_label` (1 = deterministic, 0 = flaky) for the 107 pipelines | Manual labels of the same replication package |
| `data/rf_107.csv.gz` | Published random-forest predictions for the 107 pipelines, one row per pipeline and seed (`pipeline_id, seed, pred_system_status`) | Experiment outputs of the same replication package |
| `runs/` | Raw run records and full agent traces written by the runner | Produced by `make run` |

Also not included: the blind review sheet with the per-run ratings, and the free-text reasoning of the agent.

## How labels are kept away from the agent

- `framework/build_inputs.py` copies only an allow-list of feature columns into an input and fails if a label,
  rater or rerun-outcome column name appears in any input file.
- `framework/flaky.py` never reads a label. Labels are merged only in `analysis/load.py`, after all runs are finished.
- The agent can read nothing but its own per-pipeline repository (see "No look into the future" in the README).
