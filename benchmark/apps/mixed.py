"""One mixed archive. Interleave messages, keeping the order inside each app."""
import sys,random,json,tempfile,sqlite3,re,time,subprocess
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from .. import ARMS,WORK,BASE
from . import ROOT,story,TURNS,instruction
from .run import agent,save

CACHE=WORK/'mixed'
SEED=208
def schedule():
    rng=random.Random(SEED)
    apps=[iter(story(i)) for i in range(3)]
    rows=[]
    start=1
    for end in TURNS:
        order=list(range(3))*(end-start)
        rng.shuffle(order)
        tasks=list(range(3))
        rng.shuffle(tasks)
        for i in order+tasks:
            r=next(apps[i])
            rows.append(dict(r,local=r['id'],id=len(rows)+1,app=i))
        start=end+1
    return rows

def body(r):
    return f"[{r['project']}] {r['q']}"

def memory(path,rows,graph):
    from kgga import live
    from kgga.graph import dual
    from kgga.agent import native
    db=live.Graph(path/'db').db
    dual.install(db)
    db.execute('create table subjects(turn integer,name text,primary key(turn,name))')
    m=native.workspace(path,graph,True)
    (m/'global_mem_insight.txt').write_text('多项目会话，方括号内是当前项目。按轮次保存的用户原话 ../memory/archive.txt，GitHub 档案 read_history。'+('可用 query_timeline 和 query_project 检索项目。' if graph else ''))
    with db:
        db.executemany('insert into events values(?,?,"原话")',[(r['id'],body(r)) for r in rows])
    return db,m

def prepare(group,start,end):
    from kgga import live
    from kgga.agent import native
    graph=group=='graph'
    rows=schedule()[start-1:end]
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp)
        db,m=memory(d,rows,graph)
        prompt='读取 archive.txt 这一段交错的项目记录。方括号是项目名。保留需求、限制、变更和环境日期。只整理记忆，不回答其中的提问，不查上游。'
        prompt+=('用 remember_project 对每轮分条保存用户原话，项目名逐字采用方括号里的内容，quote 不含前缀。' if graph else '用 file_write 将分项目整理的中文文字笔记写入 ../memory/notes.txt，保留原话轮号。')
        native.run(agent(),db,end,d,d,prompt,graph,True)
        result=list(db.execute('select project,turn,kind,phrase from decisions order by turn')) if graph else (m/'notes.txt').read_text()
        assert result
        print('RESULT '+json.dumps(result,ensure_ascii=False))

def chunks(phase):
    first=1 if phase==0 else 3*TURNS[phase-1]-2
    end=3*TURNS[phase]-3
    count=(end-first+20)//20
    for i in range(count):
        yield (first+i*(end-first+1)//count, first+(i+1)*(end-first+1)//count-1)

def load(group,phase):
    return [json.loads((CACHE/f'{group}-{a}-{b}.json').read_text()) for j in range(phase+1) for a,b in chunks(j)]

def answer(arm,limit,i):
    from kgga import live
    from kgga.graph import dual
    from kgga.agent import native
    graph=arm=='graph'
    rows=schedule()
    r=next(t for t in rows if t.get('index')==i)
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp)
        db,m=memory(d,rows[:r['id']-1],graph)
        (m/'notes.txt').write_text('\n'.join(load('plain',i//3)))
        with (m/'global_mem_insight.txt').open('a') as f:f.write(' 项目文字笔记 ../memory/notes.txt。')
        if graph:
            for chunk in load('graph',i//3):
                for p,t,k,q in chunk:
                    assert t<r['id'] and q in body(rows[t-1])
                    dual.store(db,p,t,body(rows[t-1]),k,q,[])
        a=agent()
        a.tool_limit=limit
        a.repo_graph=graph
        previous=[]
        for t in rows:
            j=t.get('index')
            if j is None or j//3>=i//3:continue
            prev=json.loads((CACHE/f'{arm}-{limit}-{j}.answer').read_text())
            previous.extend([live.message('user',body(t)),live.message('assistant',prev['a'])])
        a.llmclient.backend.history=previous
        start=time.monotonic()
        try:h=native.run(a,db,r['id'],d,d,body(r)+'\n'+instruction(limit),graph,True)
        except RuntimeError:
            h=a.handler
            if h.final or len(a.all_outputs[-1]['outputs'])!=12:raise
        finally:db.close()
        result=dict(arm=arm,index=i,turn=r['id'],q=r['q'],a=h.final,calls=h.calls,denied=h.denied,
                    model=a.llmclient.backend.model,seconds=round(time.monotonic()-start,2),
                    steps=len(a.all_outputs[-1]['outputs']),trace=h.lineage_trace,refs=sorted(h.refs))
        print('RESULT '+json.dumps(result,ensure_ascii=False))

def job(args):
    op,group,x,y=args
    path=CACHE/(f'{group}-{x}-{y}.'+('json' if op=='prepare' else 'answer'))
    if path.exists():return
    p=subprocess.run([sys.executable,'-u','-m','benchmark.apps.mixed',*map(str,args)],cwd=BASE.parent,capture_output=True,text=True)
    if p.returncode:raise RuntimeError((args,p.stderr[-420:]))
    log,result=p.stdout.rsplit('RESULT ',1)
    r=json.loads(result)
    if op=='answer':r['inputs']=list(map(int,re.findall(r'\[Cache\] input=(\d+)',log)))
    save(path,r)
    print(path.name,len(r),flush=True)

def run():
    CACHE.mkdir(parents=True,exist_ok=True)
    with ThreadPoolExecutor(10) as pool:
        ready=[ [pool.submit(job,('prepare',arm,*pair)) for pair in chunks(j) for arm in ARMS] for j in range(5)]
        for phase in range(5):
            for f in ready[phase]:f.result()
            list(pool.map(job,[('answer',arm,limit,3*phase+i) for i in range(3) for arm in ARMS for limit in (5,10)]))
    from .mixed_score import package
    package()

if __name__=='__main__':
    if len(sys.argv)==1:run()
    else:
        op,group,x,y=sys.argv[1:]
        (prepare if op=='prepare' else answer)(group,int(x),int(y))
