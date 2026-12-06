#!/usr/bin/env python3
"""Runner of the experiment. Only the agent is an LLM; everything else in this file is deterministic.

  python3 framework/flaky.py setup          # once: download the Chromium history of the study period, check tools
  python3 framework/flaky.py run            # run all 963 slots (resumable; pauses at the usage limit and continues by itself)
  python3 framework/flaky.py run --limit 2  # smoke test: first 2 slots of the fixed schedule
  python3 framework/flaky.py status         # progress
  python3 framework/flaky.py pack           # zip the run records

No labels are read anywhere in this file. Each run gets its own git repo that physically contains only the tested
commit and its ancestors (commits + directory trees). File contents come from a local, blobs-only store of the study
period (no commits or trees in it), so the agent's git never uses the network and nothing after 2024-09-01 exists on disk.
"""
import argparse, csv, datetime, hashlib, json, os, random, re, shutil, signal, subprocess, sys, threading, time, zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent      # repository root
PROMPTS = HERE / 'configs' / 'prompts'
sys.path.insert(0, str(PROMPTS))
from placeholders import *  # frozen prompt texts

MODEL, EFFORT = 'claude-sonnet-5-5', 'high'
STUDY_TIP = 'e43c952cd9e32b5aab76b8ea81066206bb53b85a'      # last main commit before 2024-09-01 12:00 UTC
SHALLOW_SINCE = '2024-05-25'
BLOBS_SINCE = '2024-05-20T00:00:00Z'   # a few days earlier than the history, so every file version the history refers to is in the store
UPSTREAM = 'https://github.com/chromium/chromium.git'
CONDS = ['ONLINE_BASE', 'NO_TEST_HISTORY', 'STRUCTURED']
MAX_SECONDS_PER_RUN = 2400
RUNNER_VERSION = 3
INPUTS = HERE / 'data' / 'inputs'
WORK = HERE / 'work'; STUDY = WORK / 'study.git'; BLOBS = WORK / 'blobstore.git'; WS = WORK / 'ws'; RUNS = HERE / 'runs'
STATUS = RUNS / 'run_status.csv'

def sh(*a, **k): return subprocess.run(list(a), check=True, capture_output=True, text=True, **k)
def git(repo, *a, **k): return subprocess.run(['git', '-C', str(repo), *a], capture_output=True, text=True, **k)
def now(): return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')

# ---------------------------------------------------------------- setup
def setup(_):
    for tool in ('git', 'claude'):
        if not shutil.which(tool): sys.exit(f'{tool} not found in PATH')
    print('claude', sh('claude', '--version').stdout.strip(), '| git', sh('git', '--version').stdout.strip())
    WORK.mkdir(exist_ok=True)
    if not (STUDY / 'READY').exists():
        shutil.rmtree(STUDY, ignore_errors=True)
        sh('git', 'init', '-q', '--bare', str(STUDY))
        for k, v in [('remote.origin.url', UPSTREAM), ('remote.origin.promisor', 'true'), ('remote.origin.partialclonefilter', 'blob:none'),
                     ('extensions.partialClone', 'origin'), ('core.repositoryformatversion', '1'), ('gc.auto', '0')]:
            sh('git', '-C', str(STUDY), 'config', k, v)
        print('Downloading Chromium history 2024-05-25 .. 2024-09-01 (commits + directory trees only, ~100 MB, a few minutes) ...')
        subprocess.run(['git', '-C', str(STUDY), 'fetch', '--filter=blob:none', f'--shallow-since={SHALLOW_SINCE}', '--no-tags',
                        'origin', f'{STUDY_TIP}:refs/heads/main'], check=True)
        sh('git', '-C', str(STUDY), 'config', 'remote.origin.url', '/nonexistent-no-lazy-fetch')   # never download anything later
        (STUDY / 'READY').write_text(STUDY_TIP)
    setup_blobs()
    n = sum(1 for p in (INPUTS / 'ONLINE_BASE').glob('*.json')
            if git(STUDY, 'merge-base', '--is-ancestor', json.load(open(p))['tested_sha'], STUDY_TIP).returncode == 0)
    print(f'setup ok: {n}/107 tested commits found in the study history; local file-content store ready')

def blob_store_problems():
    """The store must contain file contents (blobs) only: no commit, tree or tag."""
    out = git(BLOBS, 'cat-file', '--batch-all-objects', '--batch-check=%(objecttype)').stdout.split()
    other = sorted(set(out) - {'blob'})
    return ([f'blob store contains non-blob objects: {other}'] if other else []) + ([] if out else ['blob store is empty'])
def setup_blobs():
    if (BLOBS / 'READY').exists(): return
    full = WORK / 'full_tmp.git'
    shutil.rmtree(BLOBS, ignore_errors=True)
    if not (full / 'FETCHED').exists():
        shutil.rmtree(full, ignore_errors=True); sh('git', 'init', '-q', '--bare', str(full))
        print('Downloading the file contents of the study period (one time; several GB; GitHub may need a few minutes before the download starts) ...', flush=True)
        subprocess.run(['git', '-C', str(full), 'fetch', '--progress', f'--shallow-since={BLOBS_SINCE}', '--no-tags', UPSTREAM,
                        f'{STUDY_TIP}:refs/heads/main'], check=True)
        (full / 'FETCHED').write_text('ok')
    print('Building the local blobs-only store (a few minutes) ...', flush=True)
    sh('git', 'init', '-q', '--bare', str(BLOBS))
    lst = subprocess.run(['git', '-C', str(full), 'cat-file', '--batch-all-objects', '--batch-check=%(objecttype) %(objectname)'],
                         capture_output=True, text=True, check=True).stdout
    ids = [l.split()[1] for l in lst.split('\n') if l.startswith('blob ')]
    subprocess.run(['git', '-C', str(full), 'pack-objects', '-q', '--window=0', str(BLOBS / 'objects' / 'pack' / 'pack')],
                   input=('\n'.join(ids) + '\n').encode(), stdout=subprocess.DEVNULL, check=True)
    bad = blob_store_problems()
    if bad: sys.exit(f'blob store check failed: {bad}')
    need = set(git(STUDY, 'rev-list', '--objects', '--missing=print', 'main').stdout.split('\n'))
    have = set(ids)
    missing = [x[1:] for x in need if x.startswith('?') and x[1:] not in have]
    if missing: sys.exit(f'{len(missing)} file contents referenced by the study history are missing from the store')
    (BLOBS / 'READY').write_text(f'{len(ids)} blobs')
    shutil.rmtree(full, ignore_errors=True)
    print(f'local store ready: {len(ids)} file versions')

# ---------------------------------------------------------------- workspace (physically only ancestors of the tested commit)
def make_ws(pid, sha):
    d = WS / pid; repo = d / 'repo'; ready = d / f'READY{RUNNER_VERSION}'
    if ready.exists(): return repo
    shutil.rmtree(d, ignore_errors=True); repo.mkdir(parents=True)
    sh('git', '-C', str(repo), 'init', '-q', '-b', 'main')
    pack = subprocess.run(['git', '-C', str(STUDY), 'pack-objects', '--revs', '--stdout', '-q', '--filter=blob:none', '--missing=allow-promisor'],
                          input=(sha + '\n').encode(), capture_output=True, check=True).stdout       # commits + trees of the ancestors only
    subprocess.run(['git', '-C', str(repo), 'index-pack', '--stdin'], input=pack, capture_output=True, check=True)
    if (STUDY / 'shallow').exists(): shutil.copy(STUDY / 'shallow', repo / '.git/shallow')
    (repo / '.git/objects/info/alternates').write_text(str(BLOBS / 'objects') + '\n')              # file contents: local blobs-only store
    sh('git', '-C', str(repo), 'config', 'gc.auto', '0')                                              # no remote is configured: git cannot use the network
    sh('git', '-C', str(repo), 'update-ref', 'refs/heads/main', sha)
    (repo / 'files.txt').write_text(sh('git', '-C', str(repo), 'ls-tree', '-r', '--name-only', sha).stdout)
    ready.write_text(sha)
    return repo
def audit_ws(repo, sha):
    """Every commit object reachable in any way from the workspace (its own objects + the blob store) must be the tested
    commit or an ancestor; main is the only ref; no remote; the only alternate is the blobs-only store."""
    p = []
    anc = set(git(repo, 'rev-list', sha).stdout.split())
    objs = git(repo, 'cat-file', '--batch-all-objects', '--batch-check=%(objecttype) %(objectname)').stdout.split('\n')
    extra = [o.split()[1] for o in objs if o.startswith('commit ') and o.split()[1] not in anc]
    if extra: p.append(f'workspace holds {len(extra)} commit objects that are not ancestors: {extra[:5]}')
    if any(o.startswith('tag ') for o in objs): p.append('workspace holds tag objects')
    refs = [r for r in git(repo, 'for-each-ref', '--format=%(refname) %(objectname)').stdout.split('\n') if r.strip()]
    if refs != [f'refs/heads/main {sha}']: p.append(f'unexpected refs: {refs[:5]}')
    alt = (repo / '.git/objects/info/alternates').read_text().split()
    if alt != [str(BLOBS / 'objects')]: p.append(f'unexpected alternates: {alt}')
    if git(repo, 'remote').stdout.strip() or 'promisor' in git(repo, 'config', '--list').stdout: p.append('workspace has a remote / promisor config')
    return p

# ---------------------------------------------------------------- prompt
def build_prompt(pid, cond):
    inp = json.load(open(INPUTS / cond / f'{pid}.json')); sha = inp['tested_sha']
    fd = [(n, d) for n, d in FEATURE_DICTIONARY_FULL if not (cond == 'NO_TEST_HISTORY' and n.split('.')[-1] in HISTORY_FIELDS_REMOVED)]
    agent_input = {k: v for k, v in inp.items() if k != 'available_evidence_and_limits'}
    fill = {'{{TESTED_SHA}}': sha, '{{DECISION_TIME_UTC}}': inp['decision_time'],
            '{{VISIBLE_HISTORY_RULE}}': VISIBLE_HISTORY_RULE.format(sha=sha),
            '{{TOOLS_AND_BUDGET}}': TOOLS_AND_BUDGET.format(filelist='files.txt').replace(
                'Do not use `git -C`, `cd`, shell variables, loops or `&&` chains;',
                'Use only relative paths inside the working directory (no absolute paths, `~` or `../`). Do not use `git -C`, `cd`, shell variables, loops or `&&` chains;'),
            '{{SANITIZED_PIPELINE_JSON}}': json.dumps(agent_input, indent=1),
            '{{FEATURE_DICTIONARY}}': '\n'.join(f'- {n}: {d}' for n, d in fd),
            '{{AVAILABLE_EVIDENCE_AND_LIMITS}}': '\n'.join(f'- {x}' for x in inp['available_evidence_and_limits']),
            '{{LABEL_BOUNDARY_RULE}}': LABEL_BOUNDARY_RULE,
            '{{SHARED_EVIDENCE_STANDARD}}': (PROMPTS / 'shared_evidence_standard_verbatim.txt').read_text().strip()}
    prompt = (PROMPTS / 'R3_common_template_verbatim.txt').read_text()
    for a, b in fill.items():
        assert a in prompt, a
        prompt = prompt.replace(a, b)
    if cond == 'STRUCTURED': prompt += '\n' + (PROMPTS / 'R3_structured_appendix_verbatim.txt').read_text()
    prompt = NO_FUTURE_HEADER.replace('the decision time given below', f'the decision time {inp["decision_time"]}') + prompt
    assert '{{' not in prompt
    return prompt, sha, inp

# ---------------------------------------------------------------- one run slot
GIT_RO = ['log', 'show', 'diff', 'grep', 'blame', 'ls-tree', 'rev-list', 'cat-file', 'merge-base', 'rev-parse', 'shortlog']
DENY = ['Bash(*--no-index*)', 'Bash(*--git-dir*)', 'Bash(*--work-tree*)', 'Bash(* -C *)', 'Bash(*../*)', 'Bash(*~/*)', 'Bash(* /*)',
        'WebFetch', 'WebSearch']
LIMIT_RE = re.compile(r'limit|resets', re.I)   # any error that mentions a limit / reset time = Pro usage limit
WAIT_MINUTES = 15
class UsageLimit(Exception): pass

def run_slot(pid, cond, k):
    prompt, sha, inp = build_prompt(pid, cond)
    out = RUNS / cond; out.mkdir(parents=True, exist_ok=True); stem = out / f'{pid}_r{k}'
    repo = make_ws(pid, sha)
    pre = audit_ws(repo, sha)
    if pre: raise SystemExit(f'ABORT {pid}: workspace audit failed before the run: {pre}')
    settings = {'permissions': {'allow': [f'Bash(git {c}:*)' for c in GIT_RO] + ['Bash(rg:*)', 'Bash(head:*)', 'Bash(tail:*)', 'Bash(grep:*)', 'Bash(wc:*)',
                                          f'Read(/{repo}/**)'],
                                'deny': DENY, 'defaultMode': 'dontAsk'}}
    env = {k2: v for k2, v in os.environ.items() if k2 not in ('ANTHROPIC_API_KEY', 'ANTHROPIC_AUTH_TOKEN', 'ANTHROPIC_BASE_URL')}  # use the Claude Code login
    env.update({'CLAUDE_CODE_DISABLE_CLAUDE_MDS': '1', 'CLAUDE_CODE_DISABLE_AUTO_MEMORY': '1', 'BASH_DEFAULT_TIMEOUT_MS': '180000',
                'CLAUDE_CODE_DISABLE_BACKGROUND_TASKS': '1', 'DISABLE_AUTOUPDATER': '1'})
    cmd = ['claude', '-p', prompt, '--output-format', 'stream-json', '--verbose', '--model', MODEL, '--effort', EFFORT,
           '--permission-mode', 'dontAsk', '--settings', json.dumps(settings), '--setting-sources', 'project', '--strict-mcp-config',
           '--no-session-persistence', '--disable-slash-commands', '--tools', 'Bash,Read,Grep,Glob']
    t = time.time()
    try:
        r = subprocess.run(cmd, cwd=repo, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=MAX_SECONDS_PER_RUN)
        stdout, rc, err = r.stdout, r.returncode, r.stderr
    except subprocess.TimeoutExpired as e:
        stdout = e.stdout.decode() if isinstance(e.stdout, bytes) else (e.stdout or ''); rc, err = 'timeout', ''
    text, n_tools, res, models, cmds = '', 0, {}, set(), []
    for line in stdout.splitlines():
        try: ev = json.loads(line)
        except Exception: continue
        if ev.get('type') == 'assistant':
            models.add(ev['message'].get('model'))
            for c in ev['message']['content']:
                if c.get('type') == 'tool_use': n_tools += 1; cmds.append((c['name'], json.dumps(c.get('input', {}))))
                if c.get('type') == 'text': text += c['text'] + '\n'
        if ev.get('type') == 'result': res = ev
    final = res.get('result') if isinstance(res.get('result'), str) else text
    n_timeouts = stdout.count('Command timed out after')
    if (res.get('is_error') or rc != 0) and LIMIT_RE.search((final or '')[-500:] + err[-500:]):   # Pro limit: discard this slot, pause
        raise UsageLimit((final or err)[-300:])
    stem.with_suffix('.prompt.md').write_text(prompt)
    stem.with_suffix('.jsonl').write_text(stdout)
    # after-run checks. A call that the permission system denied read nothing: it is logged as an attempt, not as leakage.
    denials = res.get('permission_denials') or []
    denied = {json.dumps(d.get('tool_input', {})) for d in denials}
    problems = [f'after-run audit: {p}' for p in audit_ws(repo, sha)]
    attempts = []
    for name, i in cmds:
        found = []
        if name not in ('Bash', 'Read', 'Grep', 'Glob'): found.append(f'tool {name}')
        for p in re.findall(r'(?<![\w.:-])/(?:[\w.@+-]+/)*[\w.@+-]+', i):
            if p.count('/') >= 2 and not p.startswith(str(repo)) and p != '/dev/null': found.append(f'path outside workspace: {p}')
        if re.search(r'--no-index|--git-dir|--work-tree|\.\./|\bgit\b[^|;]*\b(fetch|pull|clone|remote|ls-remote)\b', i): found.append(f'forbidden use: {i[:150]}')
        if found: (attempts if i in denied else problems).extend(found)
    def parse(s):
        s = (s or '').strip(); cands = []
        m = re.search(r'```(?:json)?\s*(\{.*\})\s*```', s, re.S)
        if m: cands.append(m.group(1))
        cands += [s, s[s.find('{'):s.rfind('}') + 1]]
        for c in cands:
            try:
                o = json.loads(c)
                if isinstance(o, dict) and 'verdict' in o: return o, c is s
            except Exception: pass
        return None, False
    o, exact = parse(final)
    F = ['verdict', 'confidence', 'culprit_commit', 'evidence', 'reasoning', 'limitations']
    rec = {'runner_version': RUNNER_VERSION, 'pipeline_id': pid, 'condition': cond, 'repeat': k, 'tested_sha': sha, 'decision_time': inp['decision_time'],
           'model_requested': MODEL, 'models_seen': sorted(m for m in models if m), 'effort': EFFORT, 'auth': 'claude_pro_login',
           'prompt_sha256': hashlib.sha256(prompt.encode()).hexdigest(), 'raw_trace_file': stem.with_suffix('.jsonl').name,
           **{f: (o or {}).get(f) for f in F}, 'output_parsed': o is not None, 'output_exact_json_only': exact,
           'output_schema_ok': bool(o) and set(o) == set(F) and o.get('verdict') in ('flaky', 'deterministic', 'unsure'),
           'final_text': (final or '')[-6000:], 'n_tool_calls': n_tools, 'n_command_timeouts': n_timeouts, 'permission_denials': denials,
           'cost_usd_reported': res.get('total_cost_usd'), 'duration_ms': res.get('duration_ms'), 'num_turns': res.get('num_turns'),
           'usage': res.get('usage'), 'is_error': res.get('is_error'), 'exit_code': rc, 'stderr_tail': err[-500:],
           'isolation_check': {'ok': not problems, 'problems': problems, 'denied_out_of_bounds_attempts': attempts}, 'leakage': bool(problems),
           'valid': bool(not problems and o is not None and rc == 0), 'finished_utc': now(), 'seconds': round(time.time() - t)}
    stem.with_suffix('.json').write_text(json.dumps(rec, indent=1))
    return rec

# ---------------------------------------------------------------- scheduler
def schedule():
    pids = sorted(p.stem for p in (INPUTS / 'ONLINE_BASE').glob('*.json'))
    slots = [(p, c, k) for p in pids for c in CONDS for k in (1, 2, 3)]
    random.Random(42).shuffle(slots)   # schedule_seed = 42
    return slots
def log(row):
    new = not STATUS.exists(); STATUS.parent.mkdir(exist_ok=True)
    with open(STATUS, 'a', newline='') as fh:
        w = csv.writer(fh)
        if new: w.writerow(['time_utc', 'pipeline_id', 'condition', 'repeat', 'attempt', 'valid', 'leakage', 'exit_code', 'seconds'])
        w.writerow(row)
INTERRUPTED = threading.Event()
def run(a):
    if not (STUDY / 'READY').exists() or not (BLOBS / 'READY').exists(): sys.exit('run `python3 framework/flaky.py setup` first')
    bad = blob_store_problems()
    if bad: sys.exit(f'ABORT: {bad}')
    # results made by an older runner version are set aside, never mixed with this version's results
    old = [f for f in RUNS.glob('*/*_r[123].json') if json.load(open(f)).get('runner_version') != RUNNER_VERSION] if RUNS.exists() else []
    if old:
        dest = HERE / f'runs_old_{datetime.datetime.now().strftime("%Y%m%d_%H%M%S")}'; RUNS.rename(dest)
        print(f'{len(old)} results from an older runner version were moved to {dest.name}; starting fresh', flush=True)
    signal.signal(signal.SIGINT, lambda *_: (INTERRUPTED.set(), print('\nCtrl+C: stopping; the interrupted run is discarded, finished ones are kept.', flush=True)))
    slots = schedule()[:a.limit] if a.limit else schedule()
    lock = threading.Lock()
    def one_pass(todo):
        """Run the open slots. Returns 'limit' (usage limit hit), 'stopped' (startup problem) or None (all done)."""
        stop = threading.Event(); why = []
        def do(s):
            if stop.is_set() or INTERRUPTED.is_set(): return
            p, c, k = s; rec_f = RUNS / c / f'{p}_r{k}.json'
            for attempt in (1, 2):   # technical_retry_limit = 1 (no output because of a CLI/API error); invalid output and leakage are not retried
                try: rec = run_slot(p, c, k)
                except UsageLimit as e:
                    stop.set(); why.append('limit'); print(f'{now()} usage limit reached during {p} {c} r{k}: {str(e).strip()[-200:]}', flush=True); return
                if INTERRUPTED.is_set():   # Ctrl+C killed the agent mid-run: not an outcome, remove every trace of this slot
                    for suf in ('.json', '.jsonl', '.prompt.md'): rec_f.with_suffix(suf).unlink(missing_ok=True)
                    return
                with lock: log([now(), p, c, k, attempt, rec['valid'], rec['leakage'], rec['exit_code'], rec['seconds']])
                print(f'{now()} {p} {c} r{k}: valid={rec["valid"]} leak={rec["leakage"]} verdict={rec["verdict"]} tools={rec["n_tool_calls"]} {rec["seconds"]}s', flush=True)
                technical = not rec['output_parsed'] and (rec['exit_code'] != 0 or rec['is_error']) and not rec['leakage']
                if not technical: return
                if rec['n_tool_calls'] == 0 and rec['seconds'] < 30:   # the agent never started: a setup problem, not an experimental outcome
                    rec_f.rename(rec_f.with_suffix('.startup_failed.json')); stop.set(); why.append('stopped')
                    print(f'STOPPED: Claude Code exited immediately ({(rec["final_text"] or rec["stderr_tail"])[-300:]}). Nothing counted; fix and rerun.', flush=True); return
                if attempt == 1: rec_f.rename(rec_f.with_suffix('.attempt1.json'))
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(a.par) as ex: list(ex.map(do, todo))
        return 'stopped' if 'stopped' in why else ('limit' if why else None)
    while True:
        todo = [s for s in slots if not (RUNS / s[1] / f'{s[0]}_r{s[2]}.json').exists()]
        if not todo: print('all slots done'); break
        pre = preflight()
        if pre and not LIMIT_RE.search(pre): sys.exit(pre)
        if not pre:
            print(f'{len(slots) - len(todo)} of {len(slots)} slots already done; running {len(todo)} (model {MODEL}, effort {EFFORT}, parallel {a.par})', flush=True)
            why = one_pass(todo)
            if why != 'limit' or INTERRUPTED.is_set(): break
        if a.no_wait:
            print('PAUSED at the usage limit. Run `python3 framework/flaky.py run` again later; finished slots are kept.'); break
        print(f'{now()} PAUSED at the Claude usage limit. Waiting {WAIT_MINUTES} minutes, then continuing automatically. '
              'Finished slots are kept; Ctrl+C stops safely.', flush=True)
        if INTERRUPTED.wait(WAIT_MINUTES * 60): break
    status(a)

def preflight():
    """One tiny call with the same model/flags (no tools) so that a login or flag problem never consumes experiment slots."""
    env = {k: v for k, v in os.environ.items() if k not in ('ANTHROPIC_API_KEY', 'ANTHROPIC_AUTH_TOKEN', 'ANTHROPIC_BASE_URL')}
    r = subprocess.run(['claude', '-p', 'Reply with the single word OK.', '--output-format', 'json', '--model', MODEL, '--effort', EFFORT,
                        '--setting-sources', 'project', '--strict-mcp-config', '--no-session-persistence', '--tools', ''],
                       env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=300)
    try: res = json.loads(r.stdout)
    except Exception: res = {}
    if r.returncode != 0 or res.get('is_error') or 'OK' not in str(res.get('result', '')):
        return ('PREFLIGHT FAILED - nothing was run. Claude Code said:\n' + (str(res.get('result')) if res else '') + '\n' + r.stdout[-800:] + '\n' + r.stderr[-800:] +
                '\nIf it says you are not logged in: run `claude`, log in with your Pro account, type /exit, then retry.')
    print('preflight ok:', res.get('result', '').strip(), flush=True)
    return None

def status(_):
    recs = [json.load(open(f)) for f in RUNS.glob('*/*_r[123].json')] if RUNS.exists() else []
    print(f'done {len(recs)}/963 | valid {sum(r["valid"] for r in recs)} | leakage {sum(r["leakage"] for r in recs)} | unparsed output {sum(not r["output_parsed"] for r in recs)}')
    for c in CONDS: print(f'  {c}: {sum(r["condition"] == c for r in recs)}/321')
def pack(_):
    z = HERE / f'results_{datetime.date.today().isoformat()}.zip'
    with zipfile.ZipFile(z, 'w', zipfile.ZIP_DEFLATED) as zf:
        for f in RUNS.rglob('*'):
            if f.is_file(): zf.write(f, f.relative_to(HERE))
    print('wrote', z)

if __name__ == '__main__':
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest='cmd', required=True)
    sp.add_parser('setup'); r = sp.add_parser('run'); r.add_argument('--limit', type=int); r.add_argument('--par', type=int, default=1); r.add_argument('--no-wait', action='store_true')
    sp.add_parser('status'); sp.add_parser('pack')
    a = ap.parse_args(); {'setup': setup, 'run': run, 'status': status, 'pack': pack}[a.cmd](a)
