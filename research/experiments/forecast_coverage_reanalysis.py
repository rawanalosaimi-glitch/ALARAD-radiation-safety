"""Reconstruct eligible prediction counts for the fixed E5 test set."""
import json,numpy as np
from pathlib import Path
import experiment5_forecasting as e5
import simulate_corrected as sc

def main():
    total={h:{k:0 for k in ['eligible','issued','missing_current','insufficient_history','missing_target','scored']} for h in (1,2,3)}
    for seed in e5.CONFIRMATORY_SEEDS:
        rng=np.random.default_rng(seed)
        assignments=([sc.FAULT_TYPES[i%len(sc.FAULT_TYPES)] for i in range(sc.N_WORKERS_PER_SEED//2)]+[None]*(sc.N_WORKERS_PER_SEED-sc.N_WORKERS_PER_SEED//2));rng.shuffle(assignments)
        for f in assignments:
            w=sc.simulate_one_worker_shift(rng,inject_fault_type=f);sensor=w['sensor_rates'];hist=0
            for t,v in enumerate(sensor):
                hist=0 if np.isnan(v) else hist+1
                for h,c in total.items():
                    if t+h>=len(sensor):continue
                    c['eligible']+=1
                    if np.isnan(v):c['missing_current']+=1
                    elif hist<sc.MIN_HISTORY_FOR_FORECAST:c['insufficient_history']+=1
                    else:
                        c['issued']+=1
                        if np.isnan(sensor[t+h]):c['missing_target']+=1
                        else:c['scored']+=1
    p=Path(__file__).resolve().parent/'results';e=json.loads((p/'experiment5_results.json').read_text())
    for h,c in total.items():
        assert c['eligible']==c['issued']+c['missing_current']+c['insufficient_history'];assert c['issued']==c['scored']+c['missing_target'];assert c['scored']==e['horizons'][f'horizon_{h}']['ema']['n'];c['issued_fraction']=c['issued']/c['eligible'];c['scored_fraction']=c['scored']/c['eligible']
    (p/'forecast_coverage_reanalysis.json').write_text(json.dumps(total,indent=2)+'\n');print(json.dumps(total,indent=2))
if __name__=='__main__':main()
