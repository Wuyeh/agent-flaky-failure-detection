#!/usr/bin/env python3
"""Build the agent inputs (deterministic, no LLM, no labels).

  python3 framework/build_inputs.py --rows data/failing_rows.parquet

`--rows` is a table with one row per failing test execution of the pipelines to investigate, taken from the Chromium
feature matrix of the replication package (see docs/DATA.md). Required columns: pipeline_id, commit_sha, commit_date,
test_case_name, job_name, test_case_environment and the feature columns named in configs/prompts/placeholders.py.
Label, rater and rerun-outcome columns are never copied into an input, and the script fails if one slips through.

Output: data/inputs/<CONDITION>/<pipeline_id>.json for the three conditions and data/inputs/input_manifest.csv.
Run `python3 framework/flaky.py setup` first: candidate test files are located in the local study history, at the
tested commit only.
"""
import argparse, csv, hashlib, json, os, re, subprocess, sys
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'configs' / 'prompts'))
from placeholders import FEATURE_DICTIONARY_FULL, HISTORY_FIELDS_REMOVED, AVAILABLE_EVIDENCE_AND_LIMITS_BASE, TRUNCATE_AT

CONDS = ['ONLINE_BASE', 'NO_TEST_HISTORY', 'STRUCTURED']
ALLOWED = [k.split('.', 1)[1] for k, _ in FEATURE_DICTIONARY_FULL if k.startswith('features.')]
FORBIDDEN = {'assigned_label', 'label_rater_a', 'label_rater_b', 'verdict', 'is_deterministic_failure', 'pipeline_id', 'job_id'}
STUDY = ROOT / 'work' / 'study.git'
OUT = ROOT / 'data' / 'inputs'

def snake(s): return re.sub(r'(?<!^)(?=[A-Z][a-z])|(?<=[a-z0-9])(?=[A-Z])', '_', s).lower()
_files = {}
def files_at(sha):
    if sha not in _files:
        _files[sha] = subprocess.run(['git', '-C', str(STUDY), 'ls-tree', '-r', '--name-only', sha],
                                     capture_output=True, text=True, check=True).stdout.split('\n')
    return _files[sha]
def candidate_test_files(name, sha):
    """Test source files at the tested commit that mention the failing test (may be empty)."""
    m = re.match(r'ninja://(.*?):(\w+)/(.*)$', name)
    if not m: return []
    target_dir, suite, rest = m.groups(); files = files_at(sha)
    if suite.startswith('blink_'):
        c = 'third_party/blink/web_tests/' + re.sub(r'^virtual/[^/]+/', '', rest)
        return [c] if c in set(files) else []
    t = [x for x in rest.split('/') if not x.isdigit()]
    cls = next((x for x in t if '.' in x), t[-1]).split('.')[0]
    stem = re.sub(r'_+$', '', snake(re.sub(r'(Browser|Interactive|Unit|Ui|UI|Api|Integration)?Tests?$', '', cls)))
    if not stem: return []
    cands = [f for f in files if re.search(r'(test|tests)\.(cc|mm|java)$', f) and
             (os.path.basename(f).startswith(stem + '_') or os.path.basename(f).startswith(stem + 'test'))]
    top = target_dir.split('/')[0]
    out = []
    for f in ([f for f in cands if f.startswith(top + '/')] or cands)[:8]:
        r = subprocess.run(['git', '-C', str(STUDY), 'show', f'{sha}:{f}'], capture_output=True, text=True, timeout=120)
        if r.returncode == 0 and re.search(r'\b' + re.escape(cls) + r'\b', r.stdout): out.append(f)
    return out

def val(v): return None if pd.isna(v) else (v.item() if hasattr(v, 'item') else v)
def h(o): return hashlib.sha256(json.dumps(o, sort_keys=True).encode()).hexdigest()

def build(rows, locate=candidate_test_files):
    manifest, problems = [], []
    for pid, g in rows.groupby('pipeline_id', sort=True):
        sha = g.commit_sha.iloc[0]; tests = list(g.to_dict('records')); shown = tests[:TRUNCATE_AT]
        limits = list(AVAILABLE_EVIDENCE_AND_LIMITS_BASE)
        if len(tests) > TRUNCATE_AT:
            limits.append(f'{len(tests)} failing test entries in total; only the first {TRUNCATE_AT} (in source order) are shown, '
                          f'{len(tests) - TRUNCATE_AT} are omitted.')
        base = {'tested_sha': sha, 'decision_time': str(g.commit_date.iloc[0])[:19].replace(' ', 'T') + 'Z',
                'failing_tests': [{'test_case_name': t['test_case_name'], 'job_name': t['job_name'], 'environment': t['test_case_environment'],
                                   'features': {k: val(t.get(k)) for k in ALLOWED},
                                   'candidate_test_files': locate(t['test_case_name'], sha)} for t in shown],
                'available_evidence_and_limits': limits}
        no_hist = json.loads(json.dumps(base, default=str))
        for t in no_hist['failing_tests']:
            for k in HISTORY_FIELDS_REMOVED: t['features'].pop(k)
        data = {'ONLINE_BASE': base, 'NO_TEST_HISTORY': no_hist, 'STRUCTURED': base}   # STRUCTURED differs in the prompt only
        for c in CONDS:
            (OUT / c).mkdir(parents=True, exist_ok=True)
            txt = json.dumps(data[c], indent=1, default=str)
            (OUT / c / f'{pid}.json').write_text(txt)
            bad = [k for k in FORBIDDEN if f'"{k}"' in txt]
            if bad: problems.append(f'{pid} {c}: forbidden keys {bad}')
            manifest.append(dict(pipeline_id=pid, condition=c, content_sha256=h(json.loads(txt)), n_tests_total=len(tests), n_tests_shown=len(shown),
                                 truncation_rule=f'first {TRUNCATE_AT} in source order' if len(tests) > TRUNCATE_AT else 'none',
                                 removed_fields=','.join(HISTORY_FIELDS_REMOVED) if c == 'NO_TEST_HISTORY' else '',
                                 decision_time_source='tested commit committer time (UTC); pipeline completion time unavailable'))
    with open(OUT / 'input_manifest.csv', 'w', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=manifest[0].keys()); w.writeheader(); w.writerows(manifest)
    return manifest, problems

if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--rows', required=True, help='parquet or csv with the failing test rows (see docstring)')
    a = ap.parse_args()
    if not (STUDY / 'READY').exists(): sys.exit('run `python3 framework/flaky.py setup` first')
    rows = pd.read_parquet(a.rows) if a.rows.endswith('.parquet') else pd.read_csv(a.rows)
    rows['pipeline_id'] = rows.pipeline_id.astype(str)
    manifest, problems = build(rows)
    print(len(manifest), 'inputs written to', OUT, '| problems:', problems or 'none')
    if problems: sys.exit(1)
