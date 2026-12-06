// Copies the aggregated results of ../results into src/data so that the page always shows what the analysis wrote.
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const here = dirname(fileURLToPath(import.meta.url))
const results = join(here, '..', '..', 'results')
const out = join(here, '..', 'src', 'data')
mkdirSync(out, { recursive: true })

for (const f of ['summary.json', 'rf_baseline.json', 'manual_review.json']) {
  writeFileSync(join(out, f), JSON.stringify(JSON.parse(readFileSync(join(results, f), 'utf8'))))
}

const [header, ...lines] = readFileSync(join(results, 'agent_runs.csv'), 'utf8').trim().split('\n')
const cols = header.split(',')
const runs = lines.map((line) => {
  const v = line.split(',')
  const r = Object.fromEntries(cols.map((c, i) => [c, v[i]]))
  return {
    pipeline: r.pipeline_id,
    condition: r.condition,
    repeat: Number(r.repeat),
    sha: r.tested_sha,
    time: r.decision_time,
    verdict: r.verdict,
    confidence: r.confidence === '' ? null : Number(r.confidence),
    culprit: r.culprit_commit || null,
    tools: Number(r.n_tool_calls),
    evidence: Number(r.n_evidence),
    seconds: Math.round(Number(r.duration_ms) / 1000),
  }
})
writeFileSync(join(out, 'runs.json'), JSON.stringify(runs))
console.log(`synced ${runs.length} runs`)
