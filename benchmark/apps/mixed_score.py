"""Verify the order, memory boundary and both budgets of the interleaved replay."""
import json
from hashlib import sha256
from . import ROOT
from .mixed import schedule,load,SEED,CACHE,ARMS
from .score import fingerprint,report
from .run import save

OUTPUT=ROOT/'mixed.json'

def digest(rows):
    return sha256((fingerprint(5)+fingerprint(10)+json.dumps(rows,ensure_ascii=False)).encode()).hexdigest()

def verify(data):
    rows=schedule()
    assert data['seed']==SEED and data['fingerprint']==digest(rows)
    for project,turn,kind,quote in data['facts']:
        assert 0<turn<=240 and quote in rows[turn-1]['q']
    for limit in (5,10):
        trial=data[str(limit)]
        for arm in ARMS:
            for r in trial['rows'][arm]:
                q=rows[r['turn']-1]
                assert q['index']==r['index'] and q['q']==r['q']
                assert all(0<i<=r['turn'] for i in r['refs'])
        assert report(trial['rows'],limit)==trial['scores']
    return data

def package():
    rows=schedule()
    result=dict(seed=SEED,fingerprint=digest(rows),facts=[f for chunk in load('graph',4) for f in chunk])
    for limit in (5,10):
        trials={a:[json.loads((CACHE/f'{a}-{limit}-{i}.answer').read_text()) for i in range(15)] for a in ARMS}
        result[str(limit)]=dict(rows=trials,scores=report(trials,limit))
    save(OUTPUT,verify(result))
    show(result)

def show(result):
    for limit in ('5','10'):
        for arm,s in result[limit]['scores'].items():
            print(limit,arm,s['passed'],s['calls'],s['steps'])

if __name__=='__main__':
    show(verify(json.loads(OUTPUT.read_text())))
