"""Frozen text for the R3 placeholders (identical across conditions unless noted). Deterministic, no LLM."""
NO_FUTURE_HEADER = """HARD RULE - NO FUTURE DATA. You may use only information that existed at the decision time given below. The repository you work in contains only the tested commit and its ancestors. Never look for, request, or rely on later commits, later file versions, fixes, reverts, CI results, or anything else from after the decision time, including things you may remember about this test or code from outside this session.

"""
VISIBLE_HISTORY_RULE = """Your working directory is a read-only git repository of Chromium that physically contains only the tested commit {sha} and its ancestors (history since late May 2024). HEAD and main point to the tested commit; no later commit exists in it. There is no checkout: read files at the tested commit with `git show {sha}:<path>`, history with `git log`, diffs with `git show <sha>`. The current build's blamelist is not available, so all ancestors of the tested commit are visible; nothing after the tested commit is permitted."""
TOOLS_AND_BUDGET = """Read-only commands only, run in the working directory: `git log`, `git show`, `git diff`, `git blame`, `git ls-tree`, `git grep` (only with a narrow pathspec such as `-- <dir>/`), `rg`, plus pipes into `head`, `tail`, `grep`, `wc`. Other commands are blocked. Do not use `git -C`, `cd`, shell variables, loops or `&&` chains; write full SHAs. `{filelist}` lists every file path at the tested commit (search it with `rg <pattern> {filelist}`). Source files are not on disk: `rg` and the Read tool work only on `{filelist}`; to search file contents use `git grep <pattern> <sha> -- <dir>/`. No internet access. Aim to finish within about 60 tool calls."""
FEATURE_DICTIONARY_FULL = [
 ('test_case_name', 'Identifier of the failing test (ninja target + test name; for blink_web_tests, the web test path).'),
 ('job_name', 'CI job (test suite on a builder/OS) in which the test failed.'),
 ('environment', 'Test environment / builder OS label of that job.'),
 ('candidate_test_files', 'Test source files located automatically at the tested commit (verified to mention the test class, or the web test file itself). May be empty or incomplete.'),
 ('features.had_immediate_reruns', 'true if this test was retried immediately inside the same job (before the decision time).'),
 ('features.job_passed', 'Number of tests in this job that passed.'),
 ('features.job_detected_flaky', 'Number of tests in this job that failed and then passed on an immediate rerun.'),
 ('features.job_reported_failure', 'Number of tests in this job reported as failed.'),
 ('features.failed_count', 'Reported failures of this test in the week before this execution.'),
 ('features.flaky_count', 'Detected flaky results (failed, then passed on rerun) of this test in the week before this execution.'),
 ('features.consecutive_failed_ancestors', 'Number of directly preceding executions of this test that failed, with no pass in between.'),
 ('features.consecutive_cross_branch_failures', 'Consecutive failures of this test across branches before this execution.'),
 ('features.distinct_failing_branches', 'Number of distinct branches on which this test failed in the previous week.'),
 ('features.branch_failed_count', 'Failures of this test on this branch in the previous week.'),
 ('features.num_pipelines_on_branch', 'Number of pipelines on this branch in the previous week.'),
 ('features.duration_last_te', 'Duration in seconds of this test execution.'),
 ('features.duration_zscore_vs_passes', 'z-score of this duration relative to earlier passing executions (null if unavailable).'),
 ('features.duration_zscore_vs_failures', 'z-score of this duration relative to earlier failing executions (null if unavailable).'),
 ('features.num_files_changed', "Number of files changed since this test's previous execution."),
 ('features.num_distinct_file_extensions', 'Number of distinct file extensions among those changed files.'),
 ('features.test_change_lexical_distance', 'Token distance between the test name and the closest changed path (small = possibly related).'),
]
HISTORY_FIELDS_REMOVED = ['failed_count', 'flaky_count', 'consecutive_failed_ancestors']   # frozen_config history_fields_removed
RERUN_CONTEXT_STATEMENT = 'The pipeline underwent immediate reruns before the decision time and remained recorded as failed afterward.'
AVAILABLE_EVIDENCE_AND_LIMITS_BASE = [
 RERUN_CONTEXT_STATEMENT,
 'No actual failure log is provided.',
 'No CI records other than the fields above are provided.',
 "The current build's blamelist is not available; the repository view covers the tested commit and all of its ancestors.",
 'The exact pipeline completion time is not available; the decision time given is the commit time of the tested commit.',
]
LABEL_BOUNDARY_RULE = """- A race condition or timing problem counts as flaky, even if a recent commit introduced or worsened it (for example, a new race introduced by new code). Classify as deterministic only if the tested code state makes the test fail consistently.
- A pipeline with several failing tests is deterministic if any failing test is deterministic; it is flaky only if all failing tests are flaky."""
TRUNCATE_AT = 25   # label-independent rule: keep the first 25 failing tests in source order
