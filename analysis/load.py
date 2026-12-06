"""Load the run records written by framework/flaky.py, re-parse outputs the runner could not parse and merge the
manual labels (1 = deterministic, 0 = flaky). The labels file is not part of this repository (see docs/DATA.md)."""
import json, glob, re, os
import pandas as pd
F = ['verdict', 'confidence', 'culprit_commit', 'evidence', 'reasoning', 'limitations']
def tolerant(s):
    dec = json.JSONDecoder(); best = None
    for m in re.finditer(r'\{', s or ''):
        try:
            o, _ = dec.raw_decode(s[m.start():])
            if isinstance(o, dict) and 'verdict' in o: best = o
        except Exception: pass
    return best
def final_from_trace(path):
    last = None
    for l in open(path):
        try: e = json.loads(l)
        except Exception: continue
        if e.get('type') == 'result': last = e.get('result')
    return last
def load(runs_dir, labels_csv):
    rows = []
    for f in sorted(glob.glob(os.path.join(runs_dir, '*', '*_r[0-9].json'))):
        r = json.load(open(f)); r['reparsed'] = False
        if not r['output_parsed']:
            txt = final_from_trace(f[:-5] + '.jsonl') or r['final_text']
            o = tolerant(txt)
            if o: r.update({k: o.get(k) for k in F}); r['reparsed'] = True
            else:   # malformed JSON written by the agent: recover only verdict and confidence from the text
                mv = re.search(r'"verdict"\s*:\s*"(flaky|deterministic|unsure)"', txt or ''); mc = re.search(r'"confidence"\s*:\s*([0-9.]+)', txt or '')
                if mv: r['verdict'] = mv.group(1); r['confidence'] = float(mc.group(1)) if mc else None; r['reparsed'] = 'regex'
        r['slept'] = '<synthetic>' in (r.get('models_seen') or [])
        r['n_denials'] = len(r['permission_denials'] or [])
        rows.append(r)
    d = pd.DataFrame(rows)
    lab = pd.read_csv(labels_csv, dtype={'pipeline_id': str})
    d['pipeline_id'] = d.pipeline_id.astype(str)
    d = d.merge(lab[['pipeline_id', 'assigned_label']], on='pipeline_id', how='left')
    d['label'] = d.assigned_label.map({1: 'deterministic', 0: 'flaky'})
    d['confidence'] = pd.to_numeric(d.confidence, errors='coerce')
    d['correct'] = d.verdict == d.label
    return d
