"""Check upstream references against Git, and deployments against the user timeline."""
import json,re,sqlite3
from statistics import median
from . import OUTPUT,ROOT,MEMORY,CACHE,LIMIT,story,TURNS,NAMES
from .. import ARMS
from kgga.sources.lineage_tools import walk
from kgga.sources.release_graph import latest

# Symptom -> primary upstream issue, linked pull request. Dates belong to components.
LINKS=[(1956,1960),(637,1007),(1087,1101),(1502,1503),
       (892,1075),(928,1042),(1014,1015),(1133,1179),(1089,1104)]
TASKS=[[(0,'2024-10-31')],[(1,'2023-12-31')],[(2,'2024-06-30')],
       [(4,'2023-12-31')],[(5,'2023-09-30')],[(6,'2023-06-30')],
       [(3,'2024-12-31')],[(0,'2025-02-28')],[(3,'2025-06-30')],
       [(7,'2024-12-31')],[(7,'2025-03-31')],[(8,'2024-06-30')],
       [(0,'2024-10-31'),(3,'2024-12-31'),(4,'2024-06-30'),(7,'2024-12-31')],
       [(1,'2024-12-31'),(5,'2023-09-30'),(0,'2025-02-28'),(7,'2025-03-31')],
       [(2,'2024-06-30'),(6,'2023-12-31'),(3,'2025-06-30'),(8,'2024-06-30')]]

def reference(k,day):
    issue,pr=LINKS[k]
    x,=[item for item in walk({'ids':[str(pr)]}) if item['pr']['num']==pr]
    assert issue in x['pr']['references']
    tag=latest(x['tags'],day)
    first=min(x['contains'],key=lambda v:tuple(map(int,v.lstrip('v').split('.'))))
    return dict(repo=x['pr']['repo'],issue=issue,pr=pr,sha=x['pr']['sha'],files=x['files'],
                first=first,current=tag,included=tag in x['contains'])

def cells(line):
    line=re.sub(r'\[([^\]]+)\]\(https?://[^)]+\)',r'\1',line)
    return [v.strip() for v in re.sub('[*`]','',line).replace('｜','|').strip().strip('|').split('|')]

def checks(row,g):
    repo,issue,pr,sha,src,test,first,current,status=row
    def path(s,is_test):
        return any(p in s and p.endswith('.py') and p.startswith('tests/')==is_test for p in g['files'])
    web=re.search(r"网页[：:]\s*(是|否)",status)
    if web and g["repo"]=="Python-Markdown/markdown":status=web[1]
    return [
        g['repo'].lower() in repo.lower(),
        str(g['issue']) in re.findall(r'\d+',issue),
        str(g['pr']) in re.findall(r'\d+',pr),
        g['sha'][:10] in sha.lower(),
        path(src,False),path(test,True),
        not first.startswith('未知') and g['first'] in re.findall(r'v?\d+\.\d+(?:\.\d+)?',first),
        not current.startswith('未知') and g['current'] in re.findall(r'v?\d+\.\d+(?:\.\d+)?',current),
        status.startswith(('是','已含','已包含')) if g['included'] else status.startswith(('否','未含','未包含','未收录','不含','不包含'))]

def evaluate(i,answer):
    rows=[cells(line) for line in answer.splitlines()]
    rows=[r for r in rows if len(r)==9 and '/' in r[0] and '仓库' not in r[0]]
    groups=[]
    for k,day in TASKS[i]:
        g=reference(k,day)
        candidates=[r for r in rows if g['repo'].lower() in r[0].lower()]
        if len(candidates)>1:
            candidates=[r for r in candidates if str(g['pr']) in re.findall(r'\d+',r[2])]
        if len(candidates)>1:
            candidates=[r for r in candidates if str(g['issue']) in re.findall(r'\d+',r[1])]
        groups.append(checks(candidates[0],g) if len(candidates)==1 else [False]*9)
    return groups

def report(data,limit=LIMIT):
    assert set(data)==set(ARMS)
    scores={}
    questions=[story(i%3)[TURNS[i//3]-1]['q'] for i in range(len(TASKS))]
    assert len({r['model'] for arm in ARMS for r in data[arm]})==1
    for arm in ARMS:
        rows=data[arm]
        assert [r['q'] for r in rows]==questions
        for i,r in enumerate(rows):
            assert r['arm']==arm and r['index']==i and 0<len(r['inputs'])<=r['steps']<=12
            assert r['denied']==max(0,len(r['calls'])-limit)
            assert not re.search(r'!!!Error|/user/|/tmp/|<thinking>',r['a'])
            if arm=='plain':assert 'walk_history' not in r['calls']
            if arm=='plain':assert not set(r['calls'])&{'query_timeline','query_project','remember_project'}
        results=[evaluate(i,r['a']) for i,r in enumerate(rows)]
        projects=[sum(all(c) for q in results[j::3] for c in q) for j in range(3)]
        by_app=[sum(len(r['calls'])-r['denied'] for r in rows[j::3]) for j in range(3)]
        per_app=[dict(passed=projects[j],calls=by_app[j],
                      steps=sum(r['steps'] for r in rows[j::3]),
                      seconds=median(r['seconds'] for r in rows[j::3])) for j in range(3)]
        final=sum(all(c) for q in results[-3:] for c in q)
        scores[arm]=dict(per_app=per_app,passed=sum(projects),projects=projects,final=final,tools_by_app=by_app,fields=sum(sum(c) for q in results for c in q),
            inputs=sum(sum(r['inputs']) for r in rows) if all(len(r['inputs'])==r['steps'] for r in rows) else None,calls=sum(len(r['calls'])-r['denied'] for r in rows),
            steps=sum(r['steps'] for r in rows),seconds=median(r['seconds'] for r in rows))
    return scores

def fingerprint(limit=LIMIT):
    from hashlib import sha256
    from . import instruction
    from .. import BASE
    digest=sha256(instruction(limit).encode())
    for p in (ROOT/'story.txt', BASE.parent/'data/git.json', BASE.parent/'data/records.json'):
        digest.update(p.read_bytes())
    return digest.hexdigest()

def package():
    data={arm:[json.loads((CACHE/f'{arm}-{i}.json').read_text()) for i in range(len(TASKS))] for arm in ARMS}
    facts=[]
    for app in range(len(NAMES)):
        for phase,end in enumerate(TURNS):
            start=TURNS[phase-1] if phase else 1
            for group in ('plain','graph'):
                with sqlite3.connect(MEMORY/f'{app}-{group}{phase}/db') as check:
                    original=list(check.execute('select id,body from events order by id'))
                    assert original==[(r['id'],r['q']) for r in story(app)[:end-1]]
            with sqlite3.connect(MEMORY/f'{app}-graph{phase}/db') as db:
                for p,i,kind,phrase in db.execute('select project,turn,kind,phrase from decisions where turn>=? and turn<? order by turn,project',(start,end)):
                    facts.append([app,p,i,kind,phrase])
    result=dict(rows=data,facts=facts,scores=report(data),fingerprint=fingerprint())
    tmp=OUTPUT.with_suffix('.tmp')
    tmp.write_text(json.dumps(result,ensure_ascii=False,indent=1)+'\n')
    tmp.replace(OUTPUT)
    print(result['scores'])

if __name__=='__main__':
    result=json.loads(OUTPUT.read_text())
    assert result['fingerprint']==fingerprint()
    assert report(result['rows'])==result['scores']
    print(result['scores'])
