# Can a coding agent tell flaky from deterministic CI failures?

**When a CI pipeline fails and a rerun fails again, someone has to find out whether the failure is flaky or a real defect; this project measures how well a coding agent can make that call by investigating the repository, and how far its reasoning can be trusted.**

**[Browse the results](https://wuyeh.github.io/agent-flaky-failure-detection/)** · 963 agent runs on 107 Chromium pipeline failures

[![Results browser: headline numbers and the comparison of the three conditions with the baseline](docs/results-browser.png)](https://wuyeh.github.io/agent-flaky-failure-detection/)

## Three findings

1. **Better than the baseline, but most real defects are missed.** The agent reaches an MCC of 0.38 (95% interval 0.16 to 0.60), against 0.14 for the random-forest system it is compared with. Its accuracy of 0.84 is no higher than always answering "flaky" (0.83), and it recognises only 41% of the deterministic failures.
2. **A correct verdict is rarely backed by valid evidence** (preliminary). In a blind manual review of 321 runs, only 16% of the correct verdicts (43 of 270; 95% interval 11% to 22%) rest on evidence that fully holds up. Of the 86 pipelines the agent got right in all three runs, 60 never had a fully valid run.
3. **Changing the input does not change the result.** Removing the test-history features or prescribing a step-by-step investigation procedure makes no significant difference (accuracy changes of −0.01, intervals include 0). In the manual review, reasoning problems are about as common in correct runs as in wrong ones (preliminary).

The numbers from the manual review are preliminary: the review is being re-checked and is not final. The numbers from the 963 runs are final.

![Three conditions and the baseline](results/figures/fig1_conditions.png)

![Reasoning problems in correct and wrong runs](results/figures/fig2_error_causes.png)

![Evidence validity](results/figures/fig3_evidence_validity.png)

## What was done

- **Task.** For a failed pipeline, the agent receives the failing tests with the CI features of the baseline paper and a read-only copy of the Chromium repository as it was at the tested commit. It answers `flaky`, `deterministic` or `unsure`, with a confidence, the evidence it relied on and, if it sees one, the commit that caused the failure.
- **Data.** 107 Chromium pipeline failures from July and August 2024 that also failed their validation rerun, with manual labels: 89 flaky, 18 deterministic. This is not a random sample of failures; it is the set that a rerun cannot resolve.
- **Agent.** Claude Sonnet 5.5 in Claude Code (print mode, effort high), restricted to read-only git commands and text search.
- **Design.** 3 conditions × 3 repeats × 107 pipelines = 963 runs, in a fixed shuffled order.

  | Condition | What the agent gets |
  |---|---|
  | Base | Failing tests, CI features and the 7-day test history |
  | No test history | Base without the three test-history features |
  | Structured | Base input, plus a fixed investigation procedure appended to the prompt |

- **Baseline.** The cost-aware random-forest system of Leinen et al. (*Cost-Aware Active Learning for Flaky Test Failure Detection from Readily Available CI and VCS Data*), using its published predictions for the same 107 pipelines over 1,000 seeds. Its final outcome includes the reruns it requests, which do not help on failures that fail again.
- **Scoring.** An `unsure` verdict counts as wrong. Intervals are 95% bootstrap intervals: 10,000 repetitions, resampling pipelines within each class and then runs within each pipeline.
- **Manual review.** All 321 base-condition runs were reviewed blind: the reviewer checked each cited commit, file and number against the repository without seeing the label or whether the verdict was correct, rated the evidence as valid, partly valid or invalid, and coded the reasoning problems.

### No look into the future

A failure has to be judged with what was known when it happened. The runner enforces this instead of asking the agent to behave:

- Every pipeline gets its own git repository that physically contains only the tested commit and its ancestors. File contents come from a local store without any commits, and no remote is configured, so later commits cannot be fetched.
- The repository is audited before and after every run, and every tool call is checked for paths outside the repository and for network git commands.
- Labels are never in a folder the agent can read. They are merged only in the analysis, after all runs are finished.

Result: 0 isolation violations in 963 runs.

## Repository layout

| Folder | Content |
|---|---|
| [`framework/`](framework) | `flaky.py`: the runner (setup, isolation, scheduling, agent call, output parsing, checks). `build_inputs.py`: builds the agent inputs for the three conditions |
| [`configs/`](configs) | `frozen_config.yaml`: every setting of the experiment. `prompts/`: the frozen prompt template, the structured appendix, the evidence standard and the feature dictionary |
| [`results/`](results) | Aggregated metrics (`summary.json`, `rf_baseline.json`, `manual_review.json`), the structured output of every run (`agent_runs.csv`) and the figures |
| [`analysis/`](analysis) | `analyze.py` (metrics and bootstrap), `compare_rf.py` (baseline comparison), `make_figures.py` |
| [`web/`](web) | The results browser (React and TypeScript, built with Vite, published to GitHub Pages by a GitHub Action) |
| [`docs/DATA.md`](docs/DATA.md) | Which data is included, which is not, and where it comes from |

## Run it

Redraw the figures from the published results. This works right after cloning:

```bash
pip install -r requirements.txt && make figures
```

Run the whole experiment, from the Chromium history to the figures:

```bash
make all
```

`make all` needs `git`, Python 3.10 or newer, a logged-in [Claude Code](https://claude.com/claude-code) CLI, about 12 GB of disk space and the three input files described in [`docs/DATA.md`](docs/DATA.md), which belong to the replication package of the baseline paper and are not redistributed here. The steps can also be run one at a time:

| Command | What it does |
|---|---|
| `make setup` | One-time download of the Chromium history of the study period (about 3 GB) and build of the local stores |
| `make inputs` | Builds the 321 input files (107 pipelines × 3 conditions). No label is read |
| `make smoke` | 2 agent runs to check the installation |
| `make run` | All 963 runs. Resumable: finished runs are skipped, and the runner waits and continues by itself at a usage limit |
| `make analysis` | Metrics, intervals and baseline comparison into `results/` (about 15 minutes) |
| `make figures` | Figures into `results/figures/` |
| `make web` | Results browser on `http://localhost:5173` |

## Limits

- 107 failures from one project, 18 of them deterministic: the intervals are wide, and the results say nothing about other projects.
- The agent had no failure logs and no blamelist, because the dataset does not contain them. The decision time is the commit time of the tested commit.
- One model and one agent product. The manual review was done by one reviewer and covers the base condition.
- The sample contains only failures that also failed on rerun, so the comparison with the baseline holds for this kind of failure, not for CI failures in general.

## References

- Leinen et al. *Cost-Aware Active Learning for Flaky Test Failure Detection from Readily Available CI and VCS Data.* 2026. Baseline, features and manual labels.
- Leinen, Gruber, Erdogan, Stahlbauer, Pretschner. *An Empirical Study of Detected and Undetected Flaky Test Failures in Real-World CI Pipelines.* IEEE Transactions on Software Engineering, 2026. Source dataset.
- Leinen, Elsner, Pretschner, Stahlbauer, Sailer, Jürgens. *Cost of Flaky Tests in Continuous Integration: An Industrial Case Study.* ICST 2024.
- Luo, Hariri, Eloussi, Marinov. *An Empirical Analysis of Flaky Tests.* FSE 2014.
