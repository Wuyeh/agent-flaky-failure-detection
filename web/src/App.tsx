import { useMemo, useState } from 'react'
import { Columns, GroupedBars, IntervalChart, Legend, StackedBars } from './charts'
import {
  CONDITIONS, CONDITION_INFO, FACTOR_NAMES, METRICS, fmt, pct, review, rf, runs, summary,
  type Condition, type MetricKey, type Run, type Verdict,
} from './data'

const REPO = 'https://github.com/Wuyeh/agent-flaky-failure-detection'
const TABS = ['Overview', 'Can a verdict be trusted?', 'What goes wrong?', 'All 963 runs'] as const
type Tab = (typeof TABS)[number]

const PRELIMINARY = review.status === 'preliminary'
const Prelim = () => (PRELIMINARY ? <span className="badge" title={review.status_note}>preliminary</span> : null)

const VERDICT_COLOR: Record<Verdict, string> = { flaky: 'var(--series-1)', deterministic: 'var(--series-2)', unsure: 'var(--neutral)' }

function ConditionPicker({ value, onChange }: { value: Condition; onChange: (c: Condition) => void }) {
  return (
    <div className="seg" role="group" aria-label="Condition">
      {CONDITIONS.map((c) => (
        <button key={c} aria-pressed={value === c} onClick={() => onChange(c)}>{CONDITION_INFO[c].name}</button>
      ))}
    </div>
  )
}

function Overview() {
  const [metric, setMetric] = useState<MetricKey>('mcc')
  const [cond, setCond] = useState<Condition>('ONLINE_BASE')
  const base = rf.ONLINE_BASE
  const cm = summary.confusion[cond]
  const labels = ['deterministic', 'flaky'] as const
  const verdicts: Verdict[] = ['deterministic', 'flaky', 'unsure']
  return (
    <>
      <div className="tiles">
        <div className="tile">
          <div className="big">{fmt(base.mcc[0])} <span style={{ fontSize: 18, color: 'var(--text-secondary)', fontWeight: 500 }}>vs {fmt(rf.RF.mcc[0])}</span></div>
          <div className="label">MCC: agent vs random-forest baseline</div>
          <div className="note">On failures that a rerun could not resolve, the agent separates the two classes better than the published baseline (accuracy {fmt(base.accuracy[0])} vs {fmt(rf.RF.accuracy[0])}).</div>
        </div>
        <div className="tile">
          <div className="big">{pct(base.det_recall[0])}</div>
          <div className="label">of real defects are found</div>
          <div className="note">Accuracy of {fmt(base.accuracy[0])} is no higher than always answering "flaky" ({fmt(summary.always_flaky_baseline_accuracy)}). More than half of the deterministic failures are missed.</div>
        </div>
        <div className="tile">
          <div className="big">{pct(review.share_valid.correct_runs[0])}</div>
          <div className="label">of correct verdicts rest on fully valid evidence <Prelim /></div>
          <div className="note">Blind manual review of {review.n_runs} runs: {review.evidence_level_by_correct.correct.VALID} of {review.n.correct_runs} correct runs. Most correct verdicts are only partly supported by what the agent cites.</div>
        </div>
      </div>

      <div className="card">
        <h2>Three input conditions against the baseline</h2>
        <p className="sub">{METRICS[metric].help} Lines show 95% bootstrap intervals over pipelines and runs. The three conditions do not differ significantly.</p>
        <div className="controls">
          <div className="seg" role="group" aria-label="Metric">
            {(Object.keys(METRICS) as MetricKey[]).map((m) => (
              <button key={m} aria-pressed={metric === m} onClick={() => setMetric(m)}>{METRICS[m].name}</button>
            ))}
          </div>
        </div>
        <IntervalChart
          min={METRICS[metric].min}
          max={1}
          format={(x) => x.toFixed(2)}
          reference={metric === 'accuracy' ? { value: summary.always_flaky_baseline_accuracy, label: 'always "flaky"' } : undefined}
          rows={[
            ...CONDITIONS.map((c) => ({ label: `Agent, ${CONDITION_INFO[c].name.toLowerCase()}`, color: CONDITION_INFO[c].color, value: rf[c][metric] })),
            { label: 'Random forest', color: 'var(--neutral)', value: rf.RF[metric] },
          ]}
        />
        <ul className="plain">
          {CONDITIONS.map((c) => (
            <li key={c}><b>{CONDITION_INFO[c].name}.</b> {CONDITION_INFO[c].what}</li>
          ))}
          <li><b>Random forest.</b> The cost-aware system of the paper this study builds on, final outcome including the reruns it requests, 1,000 seeds.</li>
        </ul>
      </div>

      <div className="card">
        <h2>Verdicts against the manual labels</h2>
        <p className="sub">Counts of runs, {summary.n.pipelines} pipelines × 3 repeats per condition ({summary.n.flaky} flaky and {summary.n.deterministic} deterministic pipelines). Outlined cells are correct.</p>
        <div className="controls"><ConditionPicker value={cond} onChange={setCond} /></div>
        <div className="cm">
          <div className="h" />
          {verdicts.map((v) => <div className="h" key={v}>agent says {v}</div>)}
          {labels.map((l) => (
            <FragmentRow key={l} label={`label ${l}`} cells={verdicts.map((v) => ({ n: cm[`${l}|${v}`] ?? 0, ok: l === v }))} />
          ))}
        </div>
      </div>
    </>
  )
}

function FragmentRow({ label, cells }: { label: string; cells: { n: number; ok: boolean }[] }) {
  return (
    <>
      <div className="h" style={{ alignSelf: 'center' }}>{label}</div>
      {cells.map((c, i) => <div key={i} className={`cell${c.ok ? ' ok' : ''}`}>{c.n}</div>)}
    </>
  )
}

function Trust() {
  const [cond, setCond] = useState<Condition>('ONLINE_BASE')
  const r = summary.RQ2[cond]
  const cols = Object.entries(r.calibration).map(([k, v]) => {
    const [lo, hi] = k.replace(/[[\]()]/g, '').split(',').map(Number)
    return { label: hi > 1 ? `${lo.toFixed(1)}+` : `${lo.toFixed(1)}–${hi.toFixed(1)}`, value: v.acc, n: v.n }
  })
  const lv = review.evidence_level_by_correct
  const parts = (o: Record<'VALID' | 'PARTIAL' | 'INVALID', number>) => [
    { name: 'Valid', color: 'var(--seq-3)', n: o.VALID },
    { name: 'Partly valid', color: 'var(--seq-2)', n: o.PARTIAL },
    { name: 'Invalid', color: 'var(--seq-1)', n: o.INVALID },
  ]
  return (
    <>
      <div className="card">
        <h2>Is the evidence behind a verdict valid? <Prelim /></h2>
        <p className="sub">
          Blind manual review of all {review.n_runs} runs of the base condition. The reviewer checked every cited commit, file and number against the repository without knowing the label.
          Only {pct(review.share_valid.correct_runs[0])} of the correct verdicts (95% interval {pct(review.share_valid.correct_runs[1])} to {pct(review.share_valid.correct_runs[2])}) are fully supported.
          Of the {review.pipelines_correct_in_all_3_runs} pipelines the agent got right in all three runs, {review.of_those_without_any_valid_run} never had a fully valid run.
          {PRELIMINARY && ' ' + review.status_note}
        </p>
        <StackedBars rows={[
          { label: `Correct verdicts (${review.n.correct_runs})`, parts: parts(lv.correct) },
          { label: `Wrong or unsure (${review.n.wrong_or_unsure_runs})`, parts: parts(lv.wrong_or_unsure) },
        ]} />
        <Legend items={[{ name: 'Valid', color: 'var(--seq-3)' }, { name: 'Partly valid', color: 'var(--seq-2)' }, { name: 'Invalid', color: 'var(--seq-1)' }]} />
      </div>
      <div className="controls"><ConditionPicker value={cond} onChange={setCond} /></div>
      <div className="grid2">
        <div className="card">
          <h2>Stated confidence and accuracy</h2>
          <p className="sub">Share of correct runs by the confidence the agent states. The dashed line is the overall accuracy. Confidence separates correct from wrong runs with an AUROC of {fmt(r.confidence_auroc_correct_vs_wrong)}.</p>
          <Columns cols={cols} color={CONDITION_INFO[cond].color} reference={rf[cond].accuracy[0]} />
        </div>
        <div className="card">
          <h2>Agreement across three repeats</h2>
          <p className="sub">Each pipeline was investigated three times per condition with identical input.</p>
          <table className="wrap">
            <tbody>
              <tr><td>Pipelines with the same verdict in all 3 runs</td><td className="num">{pct(r.unanimous_rate_all.point)}</td></tr>
              <tr><td>… among flaky pipelines</td><td className="num">{pct(r.unanimous_rate_flaky.point)}</td></tr>
              <tr><td>… among deterministic pipelines</td><td className="num">{pct(r.unanimous_rate_det.point)}</td></tr>
              <tr><td>Majority verdict correct when all 3 agree ({r.majority_acc_when_unanimous.n} pipelines)</td><td className="num">{pct(r.majority_acc_when_unanimous.point)}</td></tr>
              <tr><td>Majority verdict correct when they disagree ({r.majority_acc_when_split.n} pipelines)</td><td className="num">{pct(r.majority_acc_when_split.point)}</td></tr>
              <tr><td>"Flaky" verdicts that are right ({r.acc_when_verdict_flaky.n} runs)</td><td className="num">{pct(r.acc_when_verdict_flaky.point)}</td></tr>
              <tr><td>"Deterministic" verdicts that are right ({r.acc_when_verdict_deterministic.n} runs)</td><td className="num">{pct(r.acc_when_verdict_deterministic.point)}</td></tr>
            </tbody>
          </table>
        </div>
      </div>
    </>
  )
}

function Errors() {
  const [cond, setCond] = useState<Condition>('ONLINE_BASE')
  const factors = Object.entries(review.factor_rates)
    .filter(([k, v]) => k in FACTOR_NAMES && (v.correct_runs[0] > 0 || v.wrong_or_unsure_runs[0] > 0))
    .sort((a, b) => b[1].wrong_or_unsure_runs[0] - a[1].wrong_or_unsure_runs[0])
  const outcomes: [string, string][] = [
    ['correct', 'Correct'],
    ['det_called_flaky', 'Deterministic called flaky (missed defect)'],
    ['flaky_called_det', 'Flaky called deterministic (false alarm)'],
    ['unsure', 'Unsure'],
  ]
  return (
    <>
      <div className="card">
        <h2>Reasoning problems found in the manual review <Prelim /></h2>
        <p className="sub">
          Share of runs in which the reviewer coded each problem (several can apply to one run), base condition. Most problems are about as common in correct runs as in wrong ones,
          so a correct verdict does not mean a sound investigation.
          {PRELIMINARY && ' ' + review.status_note}
        </p>
        <Legend items={[{ name: `Wrong or unsure runs (${review.n.wrong_or_unsure_runs})`, color: 'var(--series-2)' }, { name: `Correct runs (${review.n.correct_runs})`, color: 'var(--series-1)' }]} />
        <GroupedBars
          max={1}
          format={(x) => `${(x * 100).toFixed(0)}%`}
          groups={factors.map(([k, v]) => ({
            label: FACTOR_NAMES[k],
            values: [
              { series: 'wrong or unsure runs', color: 'var(--series-2)', value: v.wrong_or_unsure_runs[0], detail: `${pct(v.wrong_or_unsure_runs[0])} (95% interval ${pct(v.wrong_or_unsure_runs[1])} to ${pct(v.wrong_or_unsure_runs[2])})` },
              { series: 'correct runs', color: 'var(--series-1)', value: v.correct_runs[0], detail: `${pct(v.correct_runs[0])} (95% interval ${pct(v.correct_runs[1])} to ${pct(v.correct_runs[2])})` },
            ],
          }))}
        />
      </div>
      <div className="card">
        <h2>Two kinds of error look different</h2>
        <p className="sub">
          False alarms follow the longest investigations and always name a culprit commit. Missed defects never name one: the agent finds nothing suspicious and falls back to "flaky".
        </p>
        <div className="controls"><ConditionPicker value={cond} onChange={setCond} /></div>
        <div className="tablewrap">
          <table className="wrap">
            <thead>
              <tr><th>Outcome</th><th className="num">Runs</th><th className="num">Median tool calls</th><th className="num">Mean confidence</th><th className="num">Names a culprit commit</th></tr>
            </thead>
            <tbody>
              {outcomes.map(([k, name]) => {
                const p = summary.RQ3_error_profile[`${cond}|${k}`]
                return p ? (
                  <tr key={k}><td>{name}</td><td className="num">{p.n}</td><td className="num">{p.tools_median}</td><td className="num">{fmt(p.conf_mean)}</td><td className="num">{pct(p.culprit)}</td></tr>
                ) : null
              })}
            </tbody>
          </table>
        </div>
      </div>
    </>
  )
}

const PAGE = 25

function Runs() {
  const [cond, setCond] = useState<Condition | 'all'>('all')
  const [verdict, setVerdict] = useState<Verdict | 'all'>('all')
  const [stable, setStable] = useState<'all' | 'stable' | 'unstable'>('all')
  const [q, setQ] = useState('')
  const [sort, setSort] = useState<'pipeline' | 'confidence' | 'tools'>('pipeline')
  const [page, setPage] = useState(0)

  const byPipeline = useMemo(() => {
    const m = new Map<string, Run[]>()
    for (const r of runs) m.set(r.pipeline, [...(m.get(r.pipeline) ?? []), r])
    for (const rs of m.values()) rs.sort((a, b) => CONDITIONS.indexOf(a.condition) - CONDITIONS.indexOf(b.condition) || a.repeat - b.repeat)
    return m
  }, [])
  const unstable = useMemo(() => new Set([...byPipeline].filter(([, rs]) => new Set(rs.map((r) => r.verdict)).size > 1).map(([p]) => p)), [byPipeline])

  const rows = useMemo(() => {
    const f = runs.filter((r) =>
      (cond === 'all' || r.condition === cond) && (verdict === 'all' || r.verdict === verdict) &&
      (stable === 'all' || (stable === 'unstable') === unstable.has(r.pipeline)) &&
      (q === '' || r.pipeline.includes(q.trim()) || r.sha.startsWith(q.trim().toLowerCase())))
    if (sort === 'pipeline') f.sort((a, b) => a.pipeline.localeCompare(b.pipeline) || CONDITIONS.indexOf(a.condition) - CONDITIONS.indexOf(b.condition) || a.repeat - b.repeat)
    if (sort === 'confidence') f.sort((a, b) => (b.confidence ?? -1) - (a.confidence ?? -1))
    if (sort === 'tools') f.sort((a, b) => b.tools - a.tools)
    return f
  }, [cond, verdict, stable, q, sort, unstable])
  const pages = Math.max(1, Math.ceil(rows.length / PAGE))
  const p = Math.min(page, pages - 1)
  const reset = <T,>(set: (v: T) => void) => (v: T) => { set(v); setPage(0) }

  return (
    <div className="card">
      <h2>Every agent run</h2>
      <p className="sub">
        The structured output of all {runs.length} runs. Manual labels are not part of this page; they belong to the replication package of the baseline paper.
        The nine squares show the verdicts of the same pipeline in all its runs: 3 repeats each for base, no test history and structured.
      </p>
      <div className="controls">
        <label>Condition
          <select value={cond} onChange={(e) => reset(setCond)(e.target.value as Condition | 'all')}>
            <option value="all">All</option>
            {CONDITIONS.map((c) => <option key={c} value={c}>{CONDITION_INFO[c].name}</option>)}
          </select>
        </label>
        <label>Verdict
          <select value={verdict} onChange={(e) => reset(setVerdict)(e.target.value as Verdict | 'all')}>
            <option value="all">All</option><option value="flaky">Flaky</option><option value="deterministic">Deterministic</option><option value="unsure">Unsure</option>
          </select>
        </label>
        <label>Pipeline
          <select value={stable} onChange={(e) => reset(setStable)(e.target.value as 'all' | 'stable' | 'unstable')}>
            <option value="all">All</option><option value="stable">Same verdict in all 9 runs</option><option value="unstable">Verdict changes between runs</option>
          </select>
        </label>
        <label>Sort
          <select value={sort} onChange={(e) => reset(setSort)(e.target.value as 'pipeline' | 'confidence' | 'tools')}>
            <option value="pipeline">Pipeline</option><option value="confidence">Confidence, high first</option><option value="tools">Tool calls, most first</option>
          </select>
        </label>
        <input type="search" placeholder="Pipeline id or commit" value={q} onChange={(e) => reset(setQ)(e.target.value)} aria-label="Search pipeline id or commit" />
      </div>
      <Legend items={[{ name: 'Flaky', color: VERDICT_COLOR.flaky }, { name: 'Deterministic', color: VERDICT_COLOR.deterministic }, { name: 'Unsure', color: VERDICT_COLOR.unsure }]} />
      <div className="tablewrap runs-table">
        <table>
          <thead>
            <tr><th>Pipeline</th><th>Tested commit</th><th>Condition</th><th className="num">Run</th><th>Verdict</th><th className="num">Confidence</th><th className="num">Tool calls</th><th>Named culprit</th><th>All 9 runs</th></tr>
          </thead>
          <tbody>
            {rows.slice(p * PAGE, p * PAGE + PAGE).map((r) => (
              <tr key={`${r.pipeline}-${r.condition}-${r.repeat}`}>
                <td className="mono"><a href={`https://ci.chromium.org/b/${r.pipeline}`} target="_blank" rel="noreferrer">{r.pipeline}</a></td>
                <td className="mono"><a href={`https://chromium.googlesource.com/chromium/src/+/${r.sha}`} target="_blank" rel="noreferrer">{r.sha.slice(0, 10)}</a></td>
                <td>{CONDITION_INFO[r.condition].name}</td>
                <td className="num">{r.repeat}</td>
                <td><span className="pill" style={{ ['--dot' as string]: VERDICT_COLOR[r.verdict] }}>{r.verdict}</span></td>
                <td className="num">{fmt(r.confidence)}</td>
                <td className="num">{r.tools}</td>
                <td className="mono">{r.culprit ? r.culprit.slice(0, 10) : ''}</td>
                <td>
                  <div className="stability" title={(byPipeline.get(r.pipeline) ?? []).map((x) => `${CONDITION_INFO[x.condition].name} ${x.repeat}: ${x.verdict}`).join('\n')}>
                    {(byPipeline.get(r.pipeline) ?? []).map((x) => <i key={`${x.condition}${x.repeat}`} style={{ background: VERDICT_COLOR[x.verdict] }} />)}
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <ul className="runlist">
        {rows.slice(p * PAGE, p * PAGE + PAGE).map((r) => (
          <li key={`${r.pipeline}-${r.condition}-${r.repeat}`}>
            <div className="top">
              <a className="mono" href={`https://ci.chromium.org/b/${r.pipeline}`} target="_blank" rel="noreferrer">{r.pipeline}</a>
              <span className="pill" style={{ ['--dot' as string]: VERDICT_COLOR[r.verdict] }}>{r.verdict}</span>
            </div>
            <div className="meta">
              <span>{CONDITION_INFO[r.condition].name}, run {r.repeat}</span>
              <span>confidence <b>{fmt(r.confidence)}</b></span>
              <span><b>{r.tools}</b> tool calls</span>
              {r.culprit && <span>culprit <a className="mono" href={`https://chromium.googlesource.com/chromium/src/+/${r.culprit}`} target="_blank" rel="noreferrer">{r.culprit.slice(0, 10)}</a></span>}
              <div className="stability" aria-label="Verdicts of all 9 runs of this pipeline">
                {(byPipeline.get(r.pipeline) ?? []).map((x) => <i key={`${x.condition}${x.repeat}`} style={{ background: VERDICT_COLOR[x.verdict] }} />)}
              </div>
            </div>
          </li>
        ))}
      </ul>
      <div className="pager">
        <button disabled={p === 0} onClick={() => setPage(p - 1)}>Previous</button>
        <span>{rows.length} runs, page {p + 1} of {pages}</span>
        <button disabled={p >= pages - 1} onClick={() => setPage(p + 1)}>Next</button>
      </div>
    </div>
  )
}

export default function App() {
  const [tab, setTab] = useState<Tab>('Overview')
  return (
    <div className="wrap">
      <header>
        <h1>Can a coding agent tell flaky from deterministic CI failures?</h1>
        <p>
          A coding agent (Claude Sonnet 5.5 in Claude Code) investigated {summary.n.pipelines} Chromium pipeline failures that a rerun could not resolve,
          with read-only access to the repository as it was at the time of the failure: {summary.n.runs} runs across 3 input conditions and 3 repeats,
          scored against manual labels. Code, configuration and analysis are in the <a href={REPO}>repository</a>.
        </p>
      </header>
      <nav role="tablist">
        {TABS.map((t) => <button key={t} role="tab" aria-selected={tab === t} onClick={() => setTab(t)}>{t}</button>)}
      </nav>
      {tab === 'Overview' && <Overview />}
      {tab === 'Can a verdict be trusted?' && <Trust />}
      {tab === 'What goes wrong?' && <Errors />}
      {tab === 'All 963 runs' && <Runs />}
      <footer>
        Intervals are 95% bootstrap intervals (10,000 repetitions, resampling pipelines within each class, then runs). An "unsure" verdict counts as wrong.
        No run could see commits or data from after the failure: {summary.data_quality.leakage} isolation violations in {summary.data_quality.runs} runs.
      </footer>
    </div>
  )
}
