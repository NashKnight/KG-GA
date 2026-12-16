import json
import unittest
from benchmark.apps import ROOT as APPS,story
from benchmark.apps.score import evaluate,reference,report
from kgga.publish import build, ROOT, evidence


class Benchmark(unittest.TestCase):
    def test_conversations(self):
        for app in range(3):
            messages=story(app)
            self.assertEqual([r['id'] for r in messages],list(range(1,82)))
            self.assertEqual(len({r['project'] for r in messages}),1)
            self.assertEqual(len({r['q'] for r in messages}),81)
            tasks=[r for r in messages if 'index' in r]
            self.assertEqual([r['id'] for r in tasks],[13,27,40,54,81])
            self.assertEqual([r['index'] for r in tasks],list(range(app,15,3)))

    def test_mixed(self):
        from benchmark.apps.mixed import schedule,chunks
        from benchmark.apps.mixed_score import verify,OUTPUT
        rows=schedule()
        self.assertEqual([r['id'] for r in rows],list(range(1,244)))
        for i in range(3):
            self.assertEqual([r['q'] for r in rows if r['app']==i],[r['q'] for r in story(i)])
        self.assertEqual(sorted(r['index'] for r in rows if 'index' in r),list(range(15)))
        for j,end in enumerate([36,78,117,159,240]):
            prefix=[i for phase in range(j+1) for a,b in chunks(phase) for i in range(a,b+1)]
            self.assertEqual(prefix,list(range(1,end+1)))
        verify(json.loads(OUTPUT.read_text()))

    def test_parallel_babel_changes(self):
        from benchmark.apps.score import TASKS
        rows=[]
        for k,day in TASKS[14]:
            g=reference(k,day)
            source=next(f for f in g['files'] if f.endswith('.py') and not f.startswith('tests/'))
            test=next(f for f in g['files'] if f.endswith('.py') and f.startswith('tests/'))
            rows.append('|'.join([g['repo'],str(g['issue']),str(g['pr']),g['sha'][:10],
                                 source,test,g['first'],g['current'],'是' if g['included'] else '否']))
        self.assertTrue(all(map(all,evaluate(14,'\n'.join(reversed(rows))))))
        self.assertFalse(all(map(all,evaluate(14,'\n'.join(rows[:-1])))))

    def test_same_change_in_different_environments(self):
        for k,early,late in [(0,'2024-10-31','2025-02-28'),(3,'2024-12-31','2025-06-30')]:
            before,after=reference(k,early),reference(k,late)
            self.assertEqual(before['sha'],after['sha'])
            self.assertFalse(before['included'])
            self.assertTrue(after['included'])

    def test_missing_or_wrong_evidence(self):
        row='pallets/jinja|1956|1960|1655128cfc|src/jinja2/environment.py|tests/test_async.py|3.1.5|3.1.4|否'
        self.assertTrue(all(evaluate(0,row)[0]))
        self.assertTrue(all(evaluate(0,row+'\n'+row.replace('1956','1955'))[0]))
        self.assertFalse(all(evaluate(0,row+'\n'+row)[0]))
        self.assertFalse(evidence(row.replace('1960','未知')))
        self.assertFalse(all(evaluate(0,row.replace('3.1.4','3.1.6'))[0]))
        self.assertFalse(all(evaluate(0,row.replace('否','未知'))[0]))
        self.assertFalse(all(evaluate(0,row.replace('3.1.5','未知（推定 3.1.5）'))[0]))
        self.assertFalse(any(evaluate(0,'')[0]))
        self.assertFalse(evidence(row.replace('1655128cfc','0123456789')))

    def test_scores(self):
        from statistics import median
        for limit,name in [(5,'results-5.json'),(10,'results.json')]:
            raw=json.loads((APPS/name).read_text())
            self.assertEqual(report(raw['rows'],limit),raw['scores'])
            for arm,score in raw['scores'].items():
                for i,app in enumerate(score['per_app']):
                    rows=raw['rows'][arm][i::3]
                    self.assertEqual(app['seconds'],median(r['seconds'] for r in rows))
                    self.assertEqual(app['steps'],sum(r['steps'] for r in rows))
                    self.assertEqual(app['calls'],sum(min(limit,len(r['calls'])) for r in rows))
                for field in ('passed','calls','steps'):
                    self.assertEqual(score[field],sum(a[field] for a in score['per_app']))

    def test_published(self):
        self.assertEqual(build(),(ROOT/'demo.html').read_text())
