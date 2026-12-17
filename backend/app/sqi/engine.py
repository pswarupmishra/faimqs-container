"""Deterministic I-MR rule evaluation. No specification limits enter the rule engine."""
import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

RULES = {
    'WE1': (1, 3, 'One point beyond 3 sigma'),
    'WE2': (3, 2, 'Two of three beyond 2 sigma on the same side'),
    'WE3': (5, 2, 'Four of five beyond 1 sigma on the same side'),
    'WE4': (8, 1, 'Eight points on the same side of the mean'),
    'N1': (1, 3, 'One point beyond 3 sigma'),
    'N2': (9, 2, 'Nine points on the same side of the mean'),
    'N3': (6, 2, 'Six strictly increasing or decreasing points'),
    'N4': (14, 1, 'Fourteen points alternating up and down'),
    'N5': (3, 2, 'Two of three beyond 2 sigma on the same side'),
    'N6': (5, 2, 'Four of five beyond 1 sigma on the same side'),
    'N7': (15, 1, 'Fifteen points within 1 sigma'),
    'N8': (8, 2, 'Eight points outside 1 sigma, both sides represented'),
}
POPULATIONS = ('FIRST','FINAL','RESAMPLES','ALL')
MIN_BASELINE = 25

def evaluate(values, center, sigma):
    """Return indices of rule-ending observations. Strict zone boundaries; ties break trends."""
    x = np.asarray(values, dtype=float)
    if not np.isfinite(x).all() or not np.isfinite(center) or not np.isfinite(sigma) or sigma <= 0:
        raise ValueError('Finite observations and positive baseline sigma required')
    z = (x-center)/sigma
    def rolling(n, predicate):
        if len(z)<n: return np.empty(0,dtype=int)
        return np.flatnonzero(predicate(sliding_window_view(z,n)))+n-1
    def same(w, limit, count):
        return ((w>limit).sum(axis=1)>=count)|((w< -limit).sum(axis=1)>=count)
    def trend(w):
        d=np.diff(w,axis=1); return (d>0).all(axis=1)|(d<0).all(axis=1)
    def alternate(w):
        d=np.sign(np.diff(w,axis=1)); return (d!=0).all(axis=1)&(d[:,1:] == -d[:,:-1]).all(axis=1)
    a=np.flatnonzero(np.abs(z)>3)
    b=rolling(3,lambda w:same(w,2,2)); c=rolling(5,lambda w:same(w,1,4))
    return {'WE1':a,'WE2':b,'WE3':c,'WE4':rolling(8,lambda w:same(w,0,8)),
            'N1':a,'N2':rolling(9,lambda w:same(w,0,9)), 'N3':rolling(6,trend),
            'N4':rolling(14,alternate),'N5':b,'N6':c,
            'N7':rolling(15,lambda w:(np.abs(w)<1).all(axis=1)),
            'N8':rolling(8,lambda w:(np.abs(w)>1).all(axis=1)&(w>0).any(axis=1)&(w<0).any(axis=1))}

def baseline_stats(values):
    x=np.asarray(values,dtype=float)
    if len(x)<MIN_BASELINE: raise ValueError(f'At least {MIN_BASELINE} independent observations are required')
    if not np.isfinite(x).all(): raise ValueError('Nonfinite observations')
    mr=float(np.abs(np.diff(x)).mean()); sigma=mr/1.128
    if sigma<=0: raise ValueError('Zero moving-range variation; baseline cannot be approved')
    center=float(x.mean()); hits=evaluate(x,center,sigma)
    return dict(count=len(x),mean=center,sigma=sigma,mr_mean=mr,lcl=center-3*sigma,ucl=center+3*sigma,mr_ucl=3.267*mr,
                rule_counts={k:len(v) for k,v in hits.items()})

def rule_summary(hits, severities, n, offset):
    result={}
    for family in ('WE','N'):
        keys=[k for k in RULES if k.startswith(family)]
        evaluated=[k for k in keys if n>=RULES[k][0] and n>offset]
        triggered={k:hits[k][np.searchsorted(hits[k],offset):] for k in evaluated}
        period=max((severities[k] for k,v in triggered.items() if len(v)),default=None)
        current=max((severities[k] for k,v in triggered.items() if len(v) and v[-1]==n-1),default=None)
        complete=len(evaluated)==len(keys)
        result[family]={'period':period if period is not None else (0 if complete else None),
                        'current':current if current is not None else (0 if complete else None),
                        'evaluated':evaluated,'evaluated_windows':{k:max(0,n-max(offset,RULES[k][0]-1)) for k in evaluated},'triggered':{k:len(v) for k,v in triggered.items() if len(v)},
                        'current_rules':[k for k,v in triggered.items() if len(v) and v[-1]==n-1]}
    return result

def descriptive(values, limits, stable, independent):
    x=np.asarray(values,dtype=float); n=len(x)
    out=dict(count=n,mean=None,sd=None,conformance=None,conformance_count=0,cp=None,cpk=None,pp=None,ppk=None,capability_reason='Insufficient data or unstable process')
    if not n: return out
    out.update(mean=float(x.mean()),sd=float(x.std(ddof=1)) if n>1 else None)
    measured=[(v,lo,hi) for v,(lo,hi) in zip(x,limits) if lo is not None or hi is not None]
    if measured:
        out.update(conformance=100*sum((lo is None or v>=lo) and (hi is None or v<=hi) for v,lo,hi in measured)/len(measured),conformance_count=len(measured))
    if not independent or not stable or n<MIN_BASELINE: return out
    if len(set(limits))!=1 or limits[0]==(None,None):
        out['capability_reason']='Requires one consistent applicable specification limit set'; return out
    lo,hi=limits[0]; within=float(np.abs(np.diff(x)).mean()/1.128); overall=out['sd']; mu=out['mean']
    if within<=0 or not overall or (lo is not None and hi is not None and lo>=hi): return out
    for s,p,q in ((within,'cp','cpk'),(overall,'pp','ppk')):
        out[p]=(hi-lo)/(6*s) if lo is not None and hi is not None else None
        out[q]=min(([ (hi-mu)/(3*s) ] if hi is not None else [])+([ (mu-lo)/(3*s) ] if lo is not None else []))
    out['capability_reason']=None
    return out
