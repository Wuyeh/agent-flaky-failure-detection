"""Agent vs. the random-forest baseline of the central paper on the same 107 pipelines.

  python3 analysis/compare_rf.py --runs runs --labels data/labels.csv --rf data/rf_107.csv.gz

`--rf` holds the published predictions of the random forest for the 107 pipelines (one row per pipeline and seed,
1,000 seeds, column pred_system_status = the final outcome of the cost-aware system, including requested reruns),
extracted from the replication package (see docs/DATA.md). Same rule as in analyze.py: an 'unsure' agent run counts
as wrong. Bootstrap: stratified by label, pipelines then runs/seeds within a pipeline, 10,000 repetitions, seed 42.
Writes results/rf_baseline.json: for every metric [point, 2.5 %, 97.5 %], plus diff_* = agent minus random forest.
"""
import argparse, json, os, numpy as np, pandas as pd
from load import load
ap = argparse.ArgumentParser(); ap.add_argument('--runs', required=True); ap.add_argument('--labels', required=True); ap.add_argument('--rf', required=True)
args = ap.parse_args()
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
B=10_000; rng=np.random.default_rng(42)
lab=pd.read_csv(args.labels, dtype={'pipeline_id': str})
rf=pd.read_csv(args.rf, dtype={'pipeline_id': str})
if 'assigned_label' not in rf: rf=rf.merge(lab[['pipeline_id','assigned_label']], on='pipeline_id')
rf['y']=(rf.assigned_label==1).astype(float); rf['p']=rf.pred_system_status.astype(float)
ag=load(args.runs, args.labels); ag=ag[ag.valid==True].copy(); ag['y']=(ag.assigned_label==1).astype(float)
ag['p']=np.where(ag.verdict=='deterministic',1.0,np.where(ag.verdict=='flaky',0.0,1-ag.y))
def metr(y,s):
    tp=np.sum(y*s); fn=np.sum(y*(1-s)); fp=np.sum((1-y)*s); tn=np.sum((1-y)*(1-s)); n=len(y)
    rd=tp/(tp+fn); rfl=tn/(tn+fp); den=np.sqrt((tp+fp)*(tp+fn)*(tn+fp)*(tn+fn))
    return dict(accuracy=(tp+tn)/n,balanced_acc=(rd+rfl)/2,det_recall=rd,det_precision=tp/(tp+fp) if tp+fp else np.nan,flaky_recall=rfl,mcc=(tp*tn-fp*fn)/den if den else 0.0)
tab=lambda d:d.groupby('pipeline_id').agg(y=('y','first'),s=('p','mean'),n=('p','size'))
T={'RF':tab(rf)}
for c in ['ONLINE_BASE','NO_TEST_HISTORY','STRUCTURED']: T[c]=tab(ag[ag.condition==c])
ids=T['RF'].index; y=T['RF'].y.to_numpy()
for k in T: T[k]=T[k].reindex(ids)
det=np.where(y==1)[0]; fl=np.where(y==0)[0]; bs={k:[] for k in T}
for _ in range(B):
    idx=np.concatenate([rng.choice(det,len(det)),rng.choice(fl,len(fl))])
    for k,t in T.items():
        n=t.n.to_numpy()[idx].astype(int); bs[k].append(metr(y[idx],rng.binomial(n,t.s.to_numpy()[idx])/n))
res={}
for k,t in T.items():
    pt=metr(y,t.s.to_numpy()); res[k]={m:[pt[m],*np.nanpercentile([b[m] for b in bs[k]],[2.5,97.5])] for m in pt}
    print(k,{m:'%.3f (%.3f-%.3f)'%tuple(v) for m,v in res[k].items()})
for k in T:
    if k=='RF':continue
    for m in ['accuracy','balanced_acc','mcc','det_recall','flaky_recall']:
        d=[a[m]-b[m] for a,b in zip(bs[k],bs['RF'])]; res[k]['diff_'+m]=[res[k][m][0]-res['RF'][m][0],*np.nanpercentile(d,[2.5,97.5])]
    print('diff',k,{m:'%+.3f (%+.3f to %+.3f)'%tuple(v) for m,v in res[k].items() if m.startswith('diff')})
json.dump(res,open(os.path.join(ROOT,'results','rf_baseline.json'),'w'),indent=1)
