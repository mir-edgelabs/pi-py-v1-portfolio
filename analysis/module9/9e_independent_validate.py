#!/usr/bin/env python3
"""Test fixed k fitted on a prior 9D trial against an independent trial.

The independent-trial starting temperature and ambient proxy are measured
anew; the exponential time constant k remains frozen from the training trial.
Never treats this as a complete thermal twin of industrial equipment.
"""
import argparse
import json
import math
from pathlib import Path
from common import load_trace, seconds_since_start


def validate(model_path, independent_trace, lower=24.5, upper=27.0):
    model=json.loads(Path(model_path).read_text(encoding='utf-8'))
    k=float(model['model_parameters']['k_per_sec'])
    if not math.isfinite(k) or k <= 0:
        raise ValueError('Invalid fixed decay parameter in fitted model')
    rows=[r for r in load_trace(independent_trace) if lower <= r['_t1'] <= upper]
    segments=[]; chunk=[]
    for r in rows:
        if chunk and (r['_time']-chunk[-1]['_time']).total_seconds() > 8:
            segments.append(chunk); chunk=[]
        chunk.append(r)
    if chunk: segments.append(chunk)
    if not segments: raise ValueError('No trial segment within specified temperature band')
    rows=max(segments,key=len)
    if len(rows)<12:raise ValueError('Independent trial requires >=12 samples')
    if Path(model_path).stem == Path(independent_trace).stem:
        raise ValueError('Training model and independent trial appear identical by basename')
    t=seconds_since_start(rows)
    ambient=sum(r['_t2'] for r in rows)/len(rows)
    t0=rows[0]['_t1']
    if t0-ambient<2:raise ValueError('Too little initial temperature above ambient proxy')
    predictions=[ambient+(t0-ambient)*math.exp(-k*x) for x in t]
    rmse=math.sqrt(sum((r['_t1']-p)**2 for r,p in zip(rows,predictions))/len(rows))
    ambient_span=max(r['_t2'] for r in rows)-min(r['_t2'] for r in rows)
    return {
        'training_model':Path(model_path).name,
        'independent_trial':Path(independent_trace).name,
        'label':'INDEPENDENT PROBE-COOLING MODEL CHECK — REQUIRES PHYSICAL REVIEW',
        'fixed_k_per_sec':round(k,8),
        'trial_initial_temp_c':round(t0,4),
        'trial_ambient_proxy_c':round(ambient,4),
        'trial_ambient_span_c':round(ambient_span,4),
        'n_samples':len(rows),
        'independent_trial_rmse_c':round(rmse,5),
        'warnings':(['Ambient proxy changed >1C during independent trial'] if ambient_span>1 else []),
        'status':'MODEL_COMPARISON_ONLY_NOT_A_HARDWARE_PASS',
    }


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--model',required=True)
    p.add_argument('--trial',required=True)
    p.add_argument('--lower',type=float,default=24.5)
    p.add_argument('--upper',type=float,default=27.0)
    p.add_argument('--output',required=True)
    a=p.parse_args()
    report=validate(a.model,a.trial,a.lower,a.upper)
    Path(a.output).parent.mkdir(parents=True,exist_ok=True)
    Path(a.output).write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print('9E INDEPENDENT TRIAL MODEL CHECK COMPLETE: physical validation pending')
    print('Report:',a.output)
