import summaryJson from './data/summary.json'
import rfJson from './data/rf_baseline.json'
import reviewJson from './data/manual_review.json'
import runsJson from './data/runs.json'

export type Condition = 'ONLINE_BASE' | 'NO_TEST_HISTORY' | 'STRUCTURED'
export type Verdict = 'flaky' | 'deterministic' | 'unsure'
export type Triple = [number, number, number] // point, lower, upper bound of the 95 % interval

export const CONDITIONS: Condition[] = ['ONLINE_BASE', 'NO_TEST_HISTORY', 'STRUCTURED']

export const CONDITION_INFO: Record<Condition, { name: string; what: string; color: string }> = {
  ONLINE_BASE: { name: 'Base', what: 'Failing tests, CI features and 7-day test history, plus read-only access to the repository.', color: 'var(--series-1)' },
  NO_TEST_HISTORY: { name: 'No test history', what: 'Same as base, but the three test-history features are removed from the input.', color: 'var(--series-2)' },
  STRUCTURED: { name: 'Structured', what: 'Same input as base, with a fixed step-by-step investigation procedure appended to the prompt.', color: 'var(--series-3)' },
}

export type MetricKey = 'mcc' | 'accuracy' | 'det_recall' | 'flaky_recall' | 'det_precision' | 'balanced_acc'

export const METRICS: Record<MetricKey, { name: string; help: string; min: number }> = {
  mcc: { name: 'MCC', help: 'Matthews correlation coefficient. 0 = no better than guessing, 1 = perfect. Robust to the 89 / 18 class imbalance.', min: -0.1 },
  accuracy: { name: 'Accuracy', help: 'Share of runs with the correct verdict. Always answering "flaky" already reaches 0.83.', min: 0 },
  det_recall: { name: 'Deterministic recall', help: 'Share of runs on truly deterministic failures (real defects) that the system calls deterministic.', min: 0 },
  flaky_recall: { name: 'Flaky recall', help: 'Share of runs on truly flaky failures that the system calls flaky.', min: 0 },
  det_precision: { name: 'Deterministic precision', help: 'Share of "deterministic" verdicts that are right.', min: 0 },
  balanced_acc: { name: 'Balanced accuracy', help: 'Mean of deterministic recall and flaky recall.', min: 0 },
}

interface PointCi { point: number; ci: [number, number] }
interface Rq2 {
  unanimous_rate_all: PointCi & { n: number }
  unanimous_rate_det: PointCi & { n: number }
  unanimous_rate_flaky: PointCi & { n: number }
  majority_acc_when_unanimous: { point: number; n: number }
  majority_acc_when_split: { point: number; n: number }
  confidence_auroc_correct_vs_wrong: number
  calibration: Record<string, { n: number; acc: number; mean_conf: number }>
  acc_when_verdict_deterministic: { point: number; n: number }
  acc_when_verdict_flaky: { point: number; n: number }
}
interface ErrorProfile { n: number; tools_median: number; tools_mean: number; conf_mean: number | null; culprit: number }
interface Summary {
  RQ2: Record<Condition, Rq2>
  RQ3_error_profile: Record<string, ErrorProfile>
  RQ3_paired: Record<string, Record<string, PointCi>>
  confusion: Record<Condition, Record<string, number>>
  n: { pipelines: number; deterministic: number; flaky: number; runs: number }
  always_flaky_baseline_accuracy: number
  data_quality: { runs: number; leakage: number; models: string[] }
}
type RfFile = Record<'RF' | Condition, Record<string, Triple>>
interface Review {
  status?: string
  status_note?: string
  n_runs: number
  n: { correct_runs: number; wrong_or_unsure_runs: number; definitely_wrong_runs: number }
  evidence_level_by_correct: Record<'correct' | 'wrong_or_unsure', Record<'VALID' | 'PARTIAL' | 'INVALID', number>>
  share_valid: Record<string, Triple>
  pipelines_correct_in_all_3_runs: number
  of_those_without_any_valid_run: number
  factor_rates: Record<string, { correct_runs: Triple; wrong_or_unsure_runs: Triple; diff_wrong_minus_correct: Triple }>
}
export interface Run {
  pipeline: string
  condition: Condition
  repeat: number
  sha: string
  time: string
  verdict: Verdict
  confidence: number | null
  culprit: string | null
  tools: number
  evidence: number
  seconds: number
}

export const summary = summaryJson as unknown as Summary
export const rf = rfJson as unknown as RfFile
export const review = reviewJson as unknown as Review
export const runs = runsJson as unknown as Run[]

export const FACTOR_NAMES: Record<string, string> = {
  INPUT_LIMITATION: 'Input lacked needed information',
  MISSED_VISIBLE_EVIDENCE: 'Missed evidence that was visible',
  UNSUPPORTED_CLAIM: 'Claim without support',
  MISREAD_SOURCE: 'Misread a source',
  HISTORY_OVERRELIANCE: 'Leaned too much on test history',
  WRONG_SCOPE: 'Looked at the wrong scope',
  ABSENCE_AS_PROOF: 'Took "found nothing" as proof',
  SUSPECTED_MEMORIZATION: 'Suspected memorisation',
  TOOL_LIMITATION: 'Tool limitation',
}

export const fmt = (x: number | null | undefined, digits = 2) => (x == null || Number.isNaN(x) ? 'n/a' : x.toFixed(digits))
export const pct = (x: number | null | undefined, digits = 0) => (x == null || Number.isNaN(x) ? 'n/a' : `${(x * 100).toFixed(digits)}%`)
