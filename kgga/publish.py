"""Publish the three app conversations and the measured, source-backed results."""
from html import escape
import json,os,re
from pathlib import Path
from benchmark.apps import ROOT as APPS, story, NAMES, instruction, TURNS
from benchmark.apps.score import report, cells, fingerprint
from benchmark import ARMS
from benchmark.apps.mixed import schedule
from benchmark.apps.mixed_score import verify,OUTPUT as MIXED
from kgga.sources.lineage_tools import walk
from web.ontology import render

ROOT=Path(__file__).resolve().parents[1]
WEB=ROOT/'web'

def evidence(answer):
    # Display only chains actually reported by the agent and matched to a Git commit.
    result=[]
    for line in answer.splitlines():
        row=cells(line)
        if len(row)!=9 or '/' not in row[0]:continue
        numbers=re.findall(r'\d+',row[2])
        if not numbers:continue
        for x in walk({'ids':numbers}):
            pr=x['pr']
            if str(pr['num']) not in re.findall(r'\d+',row[2]):continue
            if pr['repo'].lower() not in row[0].lower() or pr['sha'][:10] not in row[3].lower():continue
            issue=next((v for v in x['issues'] if str(v['num']) in re.findall(r'\d+',row[1])),None)
            if not issue:continue
            def path(s):return next((p for p in x['files'] if p in s and p.endswith('.py')),None)
            def tag(s):return None if s.startswith('未知') else next((v for v in re.findall(r'v?\d+\.\d+(?:\.\d+)?',s) if v in x['tags']),None)
            result.append(dict(repo=pr['repo'],pr=pr['num'],issue=issue['num'],summary=pr['title'],
                sha=pr['sha'],src=path(row[4]),test=path(row[5]),first=tag(row[6]),current=tag(row[7]),
                included=tag(row[7]) in x['contains']))
    return result

def presentation(limit):
    name='results.json' if limit==10 else 'results-5.json'
    raw=json.loads((APPS/name).read_text())
    assert raw['fingerprint']==fingerprint(limit)
    scores=report(raw['rows'],limit)
    assert scores==raw['scores']
    rows=[story(i) for i in range(len(NAMES))]
    for app,project,i,kind,phrase in raw['facts']:
        row=rows[app][i-1]
        assert phrase in row['q']
        if project==row['project']:
            row['fact']=dict(kind=kind,quote=phrase)
    model=raw['rows']['graph'][0]['model']
    replies=json.loads((APPS/'replies.json').read_text())
    for reply in replies:
        row=rows[reply['app']][reply['id']-1]
        assert reply['model']==model and reply['q']==row['q'] and 'index' not in row and 'reply' not in row
        assert reply['a'].strip() and not re.search('!!!Error|/user/|/tmp/|<thinking>',reply['a'])
        row['reply']=reply['a']
    mixed=verify(json.loads(MIXED.read_text()))
    trial=mixed[str(limit)]
    timeline=schedule()
    for reply in json.loads((APPS/'mixed-replies.json').read_text()):
        row=timeline[reply['id']-1]
        assert reply['model']==model and row['q']==reply['q'] and 'index' not in row and 'reply' not in row
        assert reply['a'].strip() and not re.search('!!!Error|/user/|/tmp/|<thinking>',reply['a'])
        row['reply']=reply['a']
    for row in timeline:row['mixed']=True
    for project,turn,kind,phrase in mixed['facts']:
        row=timeline[turn-1]
        if project==row['project']:row['fact']=dict(kind=kind,quote=phrase)
    rows.append(timeline)
    for arm in ARMS:
        scores[arm]['mixed']=trial['scores'][arm]
    for row in (r for session in rows for r in session):
        assert 'reply' in row or 'index' in row
        if 'index' not in row:continue
        row['answers']={}
        for arm in ARMS:
            r=(trial if row.get('mixed') else raw)['rows'][arm][row['index']]
            assert r['model']==model
            row['answers'][arm]=dict(a=r['a'],refs=r['refs'],evidence=evidence(r['a']),
                                    calls=len(r['calls'])-r['denied'],steps=r['steps'],seconds=r['seconds'])
    return dict(sessions=rows,names=NAMES,turns=TURNS,extra=instruction(limit),model=model,docs={},edges=[]),scores

def results(body):
    head="""<table><caption>GitHub 历史查证<span>单项目各 5 题 · 混合会话 15 题</span>
<select id="resultBudget" aria-label="结果表每题工具上限"><option value="5">每题最多 5 次工具</option><option value="10">每题最多 10 次工具</option></select></caption>
<thead><tr><th>项目</th><th>配置</th><th>完整证据链正确率</th><th>工具执行次数</th>
<th>模型轮数</th></tr></thead><tbody id="scoreRows">"""
    return head+body+'</tbody></table>'

def score_rows(scores):
    body=[]
    for j in [0,1,2,3,None]:
        name='总计' if j is None else '<a href="#app-4-243">混合会话</a>' if j==3 else f'<a href="#task-{13+j}">{NAMES[j]}</a>'
        total=48 if j is None else 24 if j==3 else 8
        group=f'<th scope="rowgroup" rowspan="2">{name}</th>'
        for arm,label in [('graph','KG-GA · 有图'),('plain','GA · 无图')]:
            trial=scores[arm]
            if j is None:
                s={k:trial[k]+trial['mixed'][k] for k in ('passed','calls','steps')}
            else:
                s=trial['mixed'] if j==3 else trial['per_app'][j]
            rate=100*s['passed']/total
            style='dual' if arm=='graph' else ''
            body.append(f"""<tr class="{style}">{group}<th scope="row">{label}</th>
<td><div class="rate"><b>{rate:.1f}%</b><small>{s['passed']} / {total}</small></div>
<div class="track"><i style="width:{rate:.2f}%"></i></div></td>
<td>{s['calls']}</td><td>{s['steps']}</td></tr>""")
            group=''
    return ''.join(body)

def build():
    runs={}
    for limit in (5,10):
        replay,scores=presentation(limit)
        replay['scoreRows']=score_rows(scores)
        runs[limit]=replay
    assert runs[5]['model']==runs[10]['model']
    payload=runs
    page=(WEB/'template.html').read_text().replace('ONTOLOGY',render()).replace('RESULT_TABLE',results(runs[5]['scoreRows']))
    page=page.replace('MODEL_NAME',escape(runs[5]['model']))
    for name in ('cases.js','live.html','live.js'):
        source=(WEB/name).read_text()
        if name=='cases.js':
            for part in ('apps.js','graph.js'):
                source=source.replace('/* '+part+' */',(WEB/part).read_text())
        page=page.replace('{{'+name+'}}',source)
    return page.replace('DATA_JSON',json.dumps(payload,ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c'))

if __name__=='__main__':
    tmp=ROOT/f'.demo-{os.getpid()}.tmp'
    tmp.write_text(build())
    tmp.replace(ROOT/'demo.html')
