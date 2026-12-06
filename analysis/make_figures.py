"""Draw the figures of the README from the aggregated results (no raw data needed).

  python3 analysis/make_figures.py        # results/*.json -> results/figures/*.png
"""
import json, os
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
R = lambda f: json.load(open(os.path.join(ROOT, 'results', f)))
rf, review, summary = R('rf_baseline.json'), R('manual_review.json'), R('summary.json')
PRELIM = ' Preliminary: the review is being re-checked.' if review.get('status') == 'preliminary' else ''
OUT = os.path.join(ROOT, 'results', 'figures'); os.makedirs(OUT, exist_ok=True)

INK, MUTED, GRID = '#191919', '#666666', '#ececea'
BLUE, ORANGE, AQUA, GREY = '#257de0', '#f47230', '#00b894', '#8a8a8a'
SEQ = ['#84b9f3', '#257de0', '#0f4a96']          # one hue, light -> dark: invalid, partly valid, valid
plt.rcParams.update({'font.family': 'DejaVu Sans', 'font.size': 10.5, 'text.color': INK, 'axes.labelcolor': MUTED,
                     'xtick.color': MUTED, 'ytick.color': INK, 'axes.edgecolor': GRID, 'figure.dpi': 200, 'savefig.bbox': 'tight',
                     'savefig.facecolor': 'white'})
def clean(ax):
    for s in ax.spines.values(): s.set_visible(False)
    ax.tick_params(length=0); ax.set_axisbelow(True)

# ---- Figure 1: the three conditions and the baseline on three headline metrics
SYSTEMS = [('ONLINE_BASE', 'Agent, base', BLUE), ('NO_TEST_HISTORY', 'Agent, no test history', ORANGE), ('STRUCTURED', 'Agent, structured', AQUA),
           ('RF', 'Random forest baseline', GREY)]
METRICS = [('mcc', 'MCC'), ('det_recall', 'Deterministic recall'), ('accuracy', 'Accuracy')]
fig, axes = plt.subplots(1, 3, figsize=(11, 2.9), sharey=True)
for ax, (m, name) in zip(axes, METRICS):
    for i, (k, label, col) in enumerate(SYSTEMS):
        p, lo, hi = rf[k][m]; y = len(SYSTEMS) - 1 - i
        ax.plot([lo, hi], [y, y], color=col, lw=2, solid_capstyle='round')
        ax.plot(p, y, 'o', color=col, ms=8, mec='white', mew=1.5)
        ax.annotate(f'{p:.2f}', (p, y), xytext=(0, 9), textcoords='offset points', ha='center', fontsize=9.5, color=INK,
                    bbox=dict(boxstyle='round,pad=0.15', fc='white', ec='none'), zorder=5)
    if m == 'accuracy':
        b = summary['always_flaky_baseline_accuracy']
        ax.axvline(b, color=MUTED, ls=(0, (4, 4)), lw=1); ax.text(b - 0.02, -0.72, f'always "flaky" {b:.2f}', ha='right', va='center', fontsize=8.5, color=MUTED)
    ax.set_title(name, loc='left', fontsize=11, fontweight='bold', pad=10)
    ax.set_xlim(0, 1.04); ax.set_ylim(-1.0, len(SYSTEMS) - 0.4); ax.set_xticks([0, 0.25, 0.5, 0.75, 1]); ax.grid(axis='x', color=GRID, lw=1); clean(ax)
axes[0].set_yticks(range(len(SYSTEMS))); axes[0].set_yticklabels([s[1] for s in SYSTEMS][::-1])
fig.suptitle('The three input conditions perform alike; all separate the classes better than the baseline, but miss most real defects',
             x=0.02, y=1.08, ha='left', fontsize=12, fontweight='bold')
fig.text(0.02, -0.06, '107 Chromium pipeline failures (89 flaky, 18 deterministic), 3 runs each per condition. Lines: 95 % bootstrap intervals. '
         'Baseline: final outcome of the cost-aware random-forest system, 1,000 seeds.', fontsize=8.5, color=MUTED)
fig.savefig(os.path.join(OUT, 'fig1_conditions.png')); plt.close(fig)

# ---- Figure 2: reasoning problems coded in the blind manual review, wrong vs. correct runs
NAMES = {'INPUT_LIMITATION': 'Input lacked needed information', 'MISSED_VISIBLE_EVIDENCE': 'Missed evidence that was visible',
         'UNSUPPORTED_CLAIM': 'Claim without support', 'MISREAD_SOURCE': 'Misread a source', 'HISTORY_OVERRELIANCE': 'Leaned too much on test history',
         'WRONG_SCOPE': 'Looked at the wrong scope', 'ABSENCE_AS_PROOF': 'Took "found nothing" as proof',
         'SUSPECTED_MEMORIZATION': 'Suspected memorisation', 'TOOL_LIMITATION': 'Tool limitation'}
fr = review['factor_rates']
keys = sorted([k for k in NAMES if fr[k]['correct_runs'][0] > 0 or fr[k]['wrong_or_unsure_runs'][0] > 0], key=lambda k: fr[k]['wrong_or_unsure_runs'][0])
nw, nc = review['n']['wrong_or_unsure_runs'], review['n']['correct_runs']
fig, ax = plt.subplots(figsize=(8.6, 4.6)); h = 0.36
for j, (field, col, label, off) in enumerate([('wrong_or_unsure_runs', ORANGE, f'Wrong or unsure runs (n = {nw})', h / 2 + 0.02),
                                              ('correct_runs', BLUE, f'Correct runs (n = {nc})', -h / 2 - 0.02)]):
    vals = [fr[k][field][0] for k in keys]
    ax.barh([i + off for i in range(len(keys))], vals, height=h, color=col, label=label)
    for i, v in enumerate(vals): ax.text(v + 0.012, i + off, f'{v:.0%}', va='center', fontsize=9, color=INK)
ax.set_yticks(range(len(keys))); ax.set_yticklabels([NAMES[k] for k in keys]); ax.set_xlim(0, 1.08)
ax.set_xticks([0, 0.25, 0.5, 0.75, 1]); ax.set_xticklabels(['0%', '25%', '50%', '75%', '100%']); ax.grid(axis='x', color=GRID, lw=1); clean(ax)
ax.legend(frameon=False, loc='lower right', fontsize=9.5)
ax.set_title('Reasoning problems are about as common in correct runs as in wrong ones', loc='left', fontsize=12, fontweight='bold', pad=22, x=-0.52)
ax.text(-0.52, 1.035, f'Share of runs in which the reviewer coded each problem. Blind manual review of {review["n_runs"]} runs, base condition; several problems can apply to one run.',
        transform=ax.transAxes, fontsize=8.5, color=MUTED)
ax.text(1.0, -0.115, PRELIM.strip(), transform=ax.transAxes, ha='right', fontsize=8.5, color=MUTED)
fig.savefig(os.path.join(OUT, 'fig2_error_causes.png')); plt.close(fig)

# ---- Figure 3: evidence validity of correct vs. wrong verdicts
lv = review['evidence_level_by_correct']
rows = [(f'Wrong or unsure\n(n = {nw})', lv['wrong_or_unsure']), (f'Correct verdicts\n(n = {nc})', lv['correct'])]
fig, ax = plt.subplots(figsize=(8.6, 2.3))
for y, (label, o) in enumerate(rows):
    total = sum(o.values()); left = 0
    for name, key, col in [('Valid', 'VALID', SEQ[2]), ('Partly valid', 'PARTIAL', SEQ[1]), ('Invalid', 'INVALID', SEQ[0])]:
        w = o[key] / total
        ax.barh(y, w - 0.004, left=left, height=0.56, color=col, label=name if y == 0 else None)
        if w > 0.05: ax.text(left + w / 2, y, f'{w:.0%}', ha='center', va='center', fontsize=10, fontweight='bold', color='white' if key != 'INVALID' else INK)
        left += w
ax.set_yticks(range(2)); ax.set_yticklabels([r[0] for r in rows]); ax.set_xlim(0, 1); ax.set_xticks([]); clean(ax)
ax.legend(frameon=False, ncol=3, loc='upper left', bbox_to_anchor=(-0.01, -0.02), fontsize=9.5)
v = review['share_valid']['correct_runs']
ax.set_title(f'Only {v[0]:.0%} of the correct verdicts rest on fully valid evidence', loc='left', fontsize=12, fontweight='bold', pad=22, x=-0.2)
ax.text(-0.2, 1.06, f'Evidence rating in the blind manual review ({review["n_runs"]} runs, base condition). 95 % interval for the valid share of correct verdicts: {v[1]:.0%} to {v[2]:.0%}.',
        transform=ax.transAxes, fontsize=8.5, color=MUTED)
ax.text(1.0, -0.2, PRELIM.strip(), transform=ax.transAxes, ha='right', fontsize=8.5, color=MUTED)
fig.savefig(os.path.join(OUT, 'fig3_evidence_validity.png')); plt.close(fig)
print('wrote', sorted(os.listdir(OUT)))
