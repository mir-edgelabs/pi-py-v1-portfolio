#!/usr/bin/env python3
"""Exploratory first-order thermal twin for controlled cooling traces.

Model: TEMP1(t) = ambient_temp2_mean + (TEMP1_0 - ambient_temp2_mean)exp(-k*t).
Fit k on first ~70% of cooling segment and compute holdout RMSE for last ~30%.
No model is valid for all regimes or validated until measured data is gathered.
"""
import argparse
import csv
import json
import math
from pathlib import Path
from common import load_trace, seconds_since_start


def fit(path, lower=24.5, upper=27.0):
    rows=[r for r in load_trace(path) if lower<=r['_t1']<=upper]
    # Select longest contiguous trial segment to avoid fitting a heat pulse + cooldown.
    segments=[]; chunk=[]
    for r in rows:
        if chunk and (r['_time']-chunk[-1]['_time']).total_seconds()>8:
            segments.append(chunk);chunk=[]
        chunk.append(r)
    if chunk:segments.append(chunk)
    if not segments:raise ValueError(f'{path}: No observations in selected temperature band')
    rows=max(segments,key=len)
    if len(rows)<12:raise ValueError('Need >=12 points for train/holdout model')
    times=seconds_since_start(rows)
    ambient=sum(r['_t2'] for r in rows)/len(rows)
    t0=rows[0]['_t1']
    if t0-ambient < 2.0:raise ValueError('Initial probe should be >=2C above ambient proxy')
    n_train=max(8,int(len(rows)*0.7))
    x=[];z=[]
    for r,t in zip(rows[:n_train],times[:n_train]):
        theta=(r['_t1']-ambient)/(t0-ambient)
        if t>0 and theta>0:
            x.append(t)
            z.append(-math.log(theta))
    denom=sum(t*t for t in x)
    if denom<=0:raise ValueError('Cannot fit model with these observations')
    k=sum(t*y for t,y in zip(x,z))/denom
    if k<=0 or not math.isfinite(k):
        raise ValueError('No physical cooling decay observed; k<=0')
    predictions=[ambient+(t0-ambient)*math.exp(-k*t) for t in times]
    held=rows[n_train:]
    hold_rmse=math.sqrt(sum((r['_t1']-predictions[i+n_train])**2
                       for i,r in enumerate(held))/len(held))
    res={
        'trial':Path(path).name,'label':'EMPIRICAL 1ST-ORDER PROBE TWIN — PROVISIONAL',
        'model':'T(t)=T_ambient+(T0-T_ambient)*exp(-k*t)',
        'model_parameters':{'ambient_temp2_proxy_c':round(ambient,4),
                            'initial_temp1_c':round(t0,4),
                            'k_per_sec':round(k,8),
                            'tau_sec':round(1/k,3)},
        'train_samples':n_train,'validation_samples':len(held),
        'validation_rmse_c':round(hold_rmse,5),
        'constraints':['Not calibrated or validated across different heat inputs.',
                       'TEMP2 is an ambient proxy, not a controlled chamber reference.',
                       'This describes probe cooling only; not industrial equipment.',
                       'Independent repeat trials required for validation.'],
    }
    prediction_rows=[{'timestamp':r['timestamp'],'measured_temp1_c':r['_t1'],
                      'predicted_temp1_c':round(predictions[i],5),
                      'set':'train' if i<n_train else 'holdout'}
                     for i,r in enumerate(rows)]
    return res,prediction_rows


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('trace'); p.add_argument('--lower',type=float,default=24.5)
    p.add_argument('--upper',type=float,default=27.0)
    p.add_argument('--output',required=True,help='Output model summary JSON')
    p.add_argument('--predictions',required=True,help='Output train/holdout prediction CSV')
    a=p.parse_args()
    result,preds=fit(a.trace,a.lower,a.upper)
    Path(a.output).write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    with Path(a.predictions).open('w',newline='',encoding='utf-8') as h:
        writer=csv.DictWriter(h,fieldnames=list(preds[0]));writer.writeheader();writer.writerows(preds)
    print(json.dumps(result,indent=2))
