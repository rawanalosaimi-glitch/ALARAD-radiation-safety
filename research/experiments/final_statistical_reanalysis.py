"""Post-hoc paired statistical reanalysis of the frozen E2/E5 scenarios."""
import json, numpy as np
from pathlib import Path
import experiment2_geometry_detection as e2
import experiment5_forecasting as e5
import simulate_corrected as sc
P=Path(__file__).resolve().parent/'results'
def ci(a,b,n,rng,coverage=.95):
    a,b,n=map(np.asarray,(a,b,n)); idx=rng.integers(0,len(n),(30000,len(n)))
    v=(a[idx].sum(axis=1)-b[idx].sum(axis=1))/n[idx].sum(axis=1)
    return np.quantile(v,[(1-coverage)/2,1-(1-coverage)/2]).tolist()
def main():
    rng=np.random.default_rng(20261213); rec=[]
    for seed in e2.CONFIRMATORY_SEEDS:
        r=np.random.default_rng(seed); a=([sc.FAULT_TYPES[i%len(sc.FAULT_TYPES)] for i in range(sc.N_WORKERS_PER_SEED//2)]+[None]*(sc.N_WORKERS_PER_SEED-sc.N_WORKERS_PER_SEED//2));r.shuffle(a)
        row=dict(seed=seed,n_normal=0,n_physical=0,n_faulty=0,original_alarm=0,corrected_alarm=0,original_physical=0,corrected_physical=0,original_detected=0,corrected_detected=0)
        for widx,f in enumerate(a):
            w=sc.simulate_one_worker_shift(r,inject_fault_type=f); fo,fc=e2.run_both_detectors_on_shift(w,np.random.default_rng(100000+seed*1000+widx)); scores=[sc.score_detector_corrected(flags,w['fault_active'],w['fault_start']) for flags in (fo,fc)]
            if f is None:
                row['n_normal']+=1
                for name,s in zip(('original','corrected'),scores):row[name+'_alarm']+=int(s['n_false_episodes'])
            else:
                row['n_faulty']+=1
                for name,s in zip(('original','corrected'),scores):row[name+'_detected']+=int(s['new_fault_detected'])
                if w['fault_category']=='physical':
                    row['n_physical']+=1
                    for name,s in zip(('original','corrected'),scores):row[name+'_physical']+=int(s['new_fault_detected'])
        rec.append(row)
    v=lambda k:np.array([r[k] for r in rec]); z=np.zeros(len(rec)); assert sum(v('original_detected'))==2 and sum(v('corrected_detected'))==46
    e2out={'per_seed':rec,'physical_recall_difference_ci_pp':[100*x for x in ci(v('corrected_physical'),v('original_physical'),v('n_physical'),rng)],'false_alarm_difference_ci':ci(v('corrected_alarm'),v('original_alarm'),v('n_normal'),rng),'original_false_alarm_ci':ci(v('original_alarm'),z,v('n_normal'),rng),'corrected_false_alarm_ci':ci(v('corrected_alarm'),z,v('n_normal'),rng)}
    per=e5.run_seed_set(e5.CONFIRMATORY_SEEDS,.2); original=json.loads((P/'experiment5_results.json').read_text()); out={}
    for h in (1,2,3):
        per_h={}
        for m in per:
            per_h[m]=[{'seed':int(s),'n':len(a),'sum_abs':float(np.sum(a)),'sum_sq':float(np.sum(np.square(a)))} for s,a in sorted(per[m][h].items())]
            n=sum(x['n'] for x in per_h[m]); mae=sum(x['sum_abs'] for x in per_h[m])/n
            assert n==original['horizons'][f'horizon_{h}'][m]['n'] and abs(mae-original['horizons'][f'horizon_{h}'][m]['mae'])<1e-10
        n=np.array([x['n'] for x in per_h['persistence']]); p=np.array([x['sum_abs'] for x in per_h['persistence']]); cis={}
        for m in ['current_linear','moving_avg','ema']:
            assert np.array_equal(n,np.array([x['n'] for x in per_h[m]])); a=np.array([x['sum_abs'] for x in per_h[m]])
            cis[m]={'difference_mae':float((a-p).sum()/n.sum()),'bonferroni_interval':ci(a,p,n,rng,coverage=1-.05/9)}
        out[str(h)]={'seed_sufficient_statistics':per_h,'comparisons_vs_persistence':cis}
    result={'method':'Post-hoc reanalysis on fixed original evaluation seeds. Paired seed-block percentile bootstrap; 30000 resamples, RNG seed 20261213. E2 95% intervals; E5 nine Bonferroni-adjusted two-sided intervals (99.444% each; nominal familywise 95%). Bonferroni is a conservative post-hoc alternative to the originally planned Holm procedure.','E2':e2out,'E5':out}
    (P/'final_statistical_reanalysis.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({'E2':{k:v for k,v in e2out.items() if k!='per_seed'},'E5':{k:v['comparisons_vs_persistence'] for k,v in out.items()}},indent=2))
if __name__=='__main__':main()
