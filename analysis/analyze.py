"""RQ1-RQ3 analysis of the full experiment (963 runs = 107 pipelines x 3 conditions x 3 repeats).

  python3 analysis/analyze.py --runs runs --labels data/labels.csv

Writes results/summary.json (aggregated metrics only) and results/agent_runs.csv (one row per run: the agent's
structured output, without labels or correctness).

Bootstrap: stratified by label, two levels (pipelines, then runs within a pipeline), 10,000 repetitions, seed 42.
An 'unsure' verdict counts as wrong (main analysis); sensitivity analysis: 'unsure' treated as 'flaky'.
"""
import argparse, json, os, numpy as np, pandas as pd
from load import load
B = 10_000; SEED = 42; CONDS = ['ONLINE_BASE', 'NO_TEST_HISTORY', 'STRUCTURED']
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
ap = argparse.ArgumentParser(); ap.add_argument('--runs', required=True, help='folder with <CONDITION>/<pipeline>_r<k>.json run records')
ap.add_argument('--labels', required=True, help='csv with pipeline_id, assigned_label (1 = deterministic, 0 = flaky)')
args = ap.parse_args()
d = load(args.runs, args.labels); out = {}

def metrics(y, v):          # y: 1=det/0=flaky, v: array of verdict strings
    det = v == 'deterministic'; fl = v == 'flaky'
    tp = np.sum(det & (y == 1)); tn = np.sum(fl & (y == 0))
    fp = np.sum(det & (y == 0)); fn = np.sum((y == 1) & ~det)          # unsure on det = miss
    fpu = np.sum((y == 0) & ~fl)                                          # flaky wrongly not called flaky (det or unsure)
    nd, nf = np.sum(y == 1), np.sum(y == 0)
    rd, rf = tp / nd, tn / nf
    pd_ = tp / (tp + fp) if tp + fp else np.nan
    den = np.sqrt(float((tp + fpu) * (tp + fn) * (tn + fn) * (tn + fpu)))   # pessimistic binary: unsure -> wrong class
    return dict(accuracy=(tp + tn) / len(y), balanced_acc=(rd + rf) / 2, det_recall=rd, flaky_recall=rf,
                det_precision=pd_, mcc=(tp * tn - fpu * fn) / den if den else 0.0, unsure_rate=np.mean(v == 'unsure'))

def majority(vs):
    vals, cnt = np.unique(vs, return_counts=True)
    return vals[cnt.argmax()] if cnt.max() > len(vs) / 2 else 'unsure'

def pipes(dc, unsure_as=None):
    P = {}
    for p, g in dc.groupby('pipeline_id'):
        v = g.sort_values('repeat').verdict.to_numpy().astype(object)
        if unsure_as: v = np.where(v == 'unsure', unsure_as, v)
        P[p] = (int(g.assigned_label.iloc[0]), v)
    return P

def evaluate(P, keys, mode):
    ys, vs = [], []
    for p in keys:
        y, v = P[p]
        if mode == 'single': ys += [y] * len(v); vs += list(v)
        else: ys.append(y); vs.append(majority(v))
    return metrics(np.array(ys), np.array(vs, dtype=object))

def boot_keys(P, rng):
    keys = list(P); st = [[p for p in keys if P[p][0] == 1], [p for p in keys if P[p][0] == 0]]
    return st

def ci(a): a = np.array([x for x in a if not np.isnan(x)]); return [float(np.percentile(a, 2.5)), float(np.percentile(a, 97.5))]

def rq1(dc, unsure_as=None):
    P = pipes(dc, unsure_as); rng = np.random.default_rng(SEED); st = boot_keys(P, rng); res = {}
    for mode in ['single', 'majority']:
        pt = evaluate(P, list(P), mode); bs = []
        for _ in range(B):
            Q = {}
            ks = []
            for i, ids in enumerate(st):
                for j, p in enumerate(rng.choice(ids, len(ids))):
                    y, v = P[p]; Q[(p, i, j, len(ks))] = (y, rng.choice(v, len(v))); ks.append((p, i, j, len(ks)))
            bs.append(evaluate(Q, ks, mode))
        res[mode] = {m: dict(point=float(pt[m]), ci=ci([b[m] for b in bs])) for m in pt}
    return res

for c in CONDS:
    out[f'RQ1_{c}'] = rq1(d[d.condition == c])
    out[f'RQ1_{c}_unsure_as_flaky'] = rq1(d[d.condition == c], 'flaky')
out['RQ1_pooled_all_conditions'] = {'single': {m: v for m, v in evaluate(pipes(d.assign(repeat=d.groupby('pipeline_id').cumcount())), list(pipes(d)), 'single').items()}}

# ---- RQ2: stability across repeats and confidence
rq2 = {}
for c in CONDS:
    dc = d[d.condition == c]; P = pipes(dc)
    same = {p: len(set(v)) == 1 for p, (y, v) in P.items()}
    ncorr = {p: int(sum(x == ('deterministic' if y else 'flaky') for x in v)) for p, (y, v) in P.items()}
    rng = np.random.default_rng(SEED); r = {}
    for name, lab in [('all', None), ('det', 1), ('flaky', 0)]:
        ks = [p for p in P if lab is None or P[p][0] == lab]
        a = np.array([same[p] for p in ks], float)
        r[f'unanimous_rate_{name}'] = dict(point=float(a.mean()), ci=ci([rng.choice(a, len(a)).mean() for _ in range(B)]), n=len(ks))
        r[f'correct_k_of_3_{name}'] = {k: int(sum(ncorr[p] == k for p in ks)) for k in range(4)}
    # accuracy of the majority verdict when the 3 runs agree vs disagree
    for name, cond in [('unanimous', True), ('split', False)]:
        ks = [p for p in P if same[p] == cond]
        r[f'majority_acc_when_{name}'] = dict(point=float(np.mean([majority(P[p][1]) == ('deterministic' if P[p][0] else 'flaky') for p in ks])) if ks else None, n=len(ks))
    # confidence
    dc = dc.dropna(subset=['confidence'])
    corr = dc.correct.to_numpy(); conf = dc.confidence.to_numpy()
    from itertools import product
    pos, neg = conf[corr], conf[~corr]
    auc = float(np.mean([(a > b) + 0.5 * (a == b) for a, b in product(pos, neg)])) if len(pos) and len(neg) else None
    r['confidence_auroc_correct_vs_wrong'] = auc
    r['mean_conf_correct'] = float(pos.mean()); r['mean_conf_wrong'] = float(neg.mean())
    bins = [0, .6, .7, .8, .9, 1.01]
    t = dc.assign(b=pd.cut(dc.confidence, bins, right=False)).groupby('b', observed=True).agg(n=('correct', 'size'), acc=('correct', 'mean'), mean_conf=('confidence', 'mean'))
    r['calibration'] = {str(k): {kk: float(vv) for kk, vv in row.items()} for k, row in t.iterrows()}
    for lab in ['deterministic', 'flaky']:
        x = dc[dc.verdict == lab]; r[f'acc_when_verdict_{lab}'] = dict(point=float(x.correct.mean()) if len(x) else None, n=len(x))
    rq2[c] = r
out['RQ2'] = rq2

# ---- RQ3: paired condition effects + error characteristics
def paired(ca, cb):
    A, Bp = pipes(d[d.condition == ca]), pipes(d[d.condition == cb]); keys = sorted(set(A) & set(Bp))
    st = [[p for p in keys if A[p][0] == 1], [p for p in keys if A[p][0] == 0]]
    def stats(sample):
        ya = np.array([A[p][0] for p, _, _ in sample]); va = np.concatenate([a for _, a, _ in sample]); vb = np.concatenate([b for _, _, b in sample])
        yy = np.concatenate([[A[p][0]] * len(a) for p, a, _ in sample])
        ma, mb = metrics(yy, va), metrics(yy, vb)
        ch = np.mean([majority(a) != majority(b) for _, a, b in sample])
        return [mb['accuracy'] - ma['accuracy'], mb['det_recall'] - ma['det_recall'], mb['flaky_recall'] - ma['flaky_recall'], mb['balanced_acc'] - ma['balanced_acc'], ch]
    pt = stats([(p, A[p][1], Bp[p][1]) for p in keys]); rng = np.random.default_rng(SEED); bs = []
    for _ in range(B):
        s = []
        for ids in st:
            for p in rng.choice(ids, len(ids)): s.append((p, rng.choice(A[p][1], len(A[p][1])), rng.choice(Bp[p][1], len(Bp[p][1]))))
        bs.append(stats(s))
    bs = np.array(bs); names = ['d_accuracy', 'd_det_recall', 'd_flaky_recall', 'd_balanced_acc', 'majority_verdict_change_rate']
    return {n: dict(point=float(pt[i]), ci=ci(bs[:, i])) for i, n in enumerate(names)}
out['RQ3_paired'] = {f'{b}_minus_{a}': paired(a, b) for a, b in [('ONLINE_BASE', 'NO_TEST_HISTORY'), ('ONLINE_BASE', 'STRUCTURED')]}

def ev_types(ev):
    try: return [e.get('source_type') for e in (ev or []) if isinstance(e, dict)]
    except Exception: return []
d['ev_types'] = d.evidence.apply(ev_types)
d['n_evidence'] = d.ev_types.apply(len)
d['cites_input_field'] = d.ev_types.apply(lambda t: 'input_field' in t)
d['cites_code'] = d.ev_types.apply(lambda t: any(x in ('source_file', 'commit', 'diff', 'test_expectations') for x in t))
d['has_culprit'] = d.culprit_commit.notna() & (d.culprit_commit.astype(str).str.len() > 6)
d['error_type'] = np.where(d.correct, 'correct', np.where(d.verdict == 'unsure', 'unsure', np.where(d.label == 'deterministic', 'det_called_flaky', 'flaky_called_det')))
grp = d.groupby(['condition', 'error_type']).agg(n=('correct', 'size'), tools_median=('n_tool_calls', 'median'), tools_mean=('n_tool_calls', 'mean'),
                                                  conf_mean=('confidence', 'mean'), cites_input=('cites_input_field', 'mean'), cites_code=('cites_code', 'mean'), culprit=('has_culprit', 'mean'))
out['RQ3_error_profile'] = {f'{a}|{b}': {k: float(v) for k, v in row.items()} for (a, b), row in grp.iterrows()}
out['source_type_counts'] = pd.Series([t for ts in d.ev_types for t in ts]).value_counts().to_dict()
pp = d.groupby('pipeline_id').agg(label=('label', 'first'), n_correct=('correct', 'sum'), n=('correct', 'size'))
out['n_pipelines_never_correct'] = pp[pp.n_correct == 0].groupby('label').size().to_dict()          # counts only, no ids
out['det_pipelines_by_correct_runs_of_9'] = {int(k): int(v) for k, v in pp[pp.label == 'deterministic'].n_correct.value_counts().sort_index().items()}
out['confusion'] = {c: {f'{lab}|{v}': int(n) for (lab, v), n in d[d.condition == c].groupby(['label', 'verdict']).size().items()} for c in CONDS}
out['tool_calls_by_outcome'] = {c: {e: g.n_tool_calls.astype(int).value_counts().sort_index().to_dict() for e, g in d[d.condition == c].groupby('error_type')} for c in CONDS}
out['n'] = dict(pipelines=int(d.pipeline_id.nunique()), deterministic=int((pp.label == 'deterministic').sum()), flaky=int((pp.label == 'flaky').sum()), runs=len(d))
out['always_flaky_baseline_accuracy'] = float((pp.label == 'flaky').mean())
out['data_quality'] = dict(runs=len(d), runner_version=d.runner_version.unique().tolist(), leakage=int(d.leakage.sum()), denied_tool_calls=int(d.n_denials.sum()),
                           command_timeouts=int(d.n_command_timeouts.sum()), reparsed_tolerant=int((d.reparsed == True).sum()), recovered_regex=int((d.reparsed == 'regex').sum()),
                           interrupted_by_machine_sleep=int(d.slept.sum()), models=sorted({m for ms in d.models_seen for m in ms if m != '<synthetic>'}))
def clean(o):   # NaN -> null so that the file is valid JSON
    if isinstance(o, dict): return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, list): return [clean(v) for v in o]
    if isinstance(o, (float, np.floating)): return None if np.isnan(o) else float(o)
    if isinstance(o, np.integer): return int(o)
    return o
os.makedirs(os.path.join(ROOT, 'results'), exist_ok=True)
json.dump(clean(out), open(os.path.join(ROOT, 'results', 'summary.json'), 'w'), indent=1)
# per-run agent outputs: no label, no correctness, no free text
keep = ['pipeline_id', 'condition', 'repeat', 'tested_sha', 'decision_time', 'verdict', 'confidence', 'culprit_commit', 'n_tool_calls',
        'n_evidence', 'cites_code', 'duration_ms', 'output_parsed', 'valid', 'leakage']
d.sort_values(['pipeline_id', 'condition', 'repeat'])[keep].to_csv(os.path.join(ROOT, 'results', 'agent_runs.csv'), index=False)
print('wrote results/summary.json and results/agent_runs.csv')
