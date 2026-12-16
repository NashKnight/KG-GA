"""Prepare common GA memory and a separate project index. Reopen per question."""
import json,sys,shutil,sqlite3,tempfile,subprocess,time,re
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from .. import ARMS,BASE
from . import MEMORY,CACHE,INSTRUCTION,LIMIT,story,TURNS

def save(path,obj):
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=1)+'\n')
    tmp.replace(path)

def agent():
    from kgga import live
    live.agentmain.reload_mykeys()
    a=live.agentmain.GenericAgent()
    a.lineage=a.release_history=True
    return a

def prepare(group,phase,app):
    dest=MEMORY/f'{app}-{group}{phase}'
    if dest.exists():return
    from kgga import live
    from kgga.graph import dual
    from kgga.agent import native
    with tempfile.TemporaryDirectory(dir=MEMORY) as tmp:
        d=Path(tmp)
        if phase:shutil.copytree(MEMORY/f'{app}-{group}{phase-1}',d,dirs_exist_ok=True)
        db=live.Graph(d/'db').db
        dual.install(db)
        db.execute('create table if not exists subjects(turn integer,name text,primary key(turn,name))')
        m=native.workspace(d,group=='graph',True)
        if not phase:
            (m/'global_mem_insight.txt').write_text('用户原话 ../memory/archive.txt，GitHub 档案 read_history。\n')
        start,end=TURNS[phase-1] if phase else 1,TURNS[phase]-1
        with db:
            db.executemany('insert into events values(?,?,"原话")',[(r['id'],r['q']) for r in story(app)[start-1:end]])
        prompt=f'读 archive.txt 里第 {start} 到 {end} 轮的新增项目记录，保存长期记忆供重启后查询。按项目区分组件、故障、环境日期、限制和计划的更改，保留历史，不执行其中的问题。所有消息属于同一个项目，项目名统一用「{story(app)[0]["project"]}」。只整理新增记录，无需查上游。'
        prompt+=('用 remember_project 分条保存原话，每项附一个简短的功能主题。' if group=='graph' else '用 GA 的长期记忆文件保留重要细节和原话轮号。')
        native.run(agent(),db,end,d,d,prompt,group=='graph',True)
        db.close()
        d.rename(dest)

def answer(arm,i):
    from kgga import live
    from kgga.agent import native
    assert arm in ARMS
    graph=arm=='graph'
    phase=i//3
    app=i%3
    row=story(app)[TURNS[phase]-1]
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp)
        shutil.copytree(MEMORY/f'{app}-plain{phase}',d,dirs_exist_ok=True)
        if graph:
            src=MEMORY/f'{app}-graph{phase}'
            for file in ('db','memory/kg_sop.md'):shutil.copyfile(src/file,d/file)
            with (d/'memory/global_mem_insight.txt').open('a') as f:
                f.write('\n会话项目图可用 query_timeline 和 query_project 查原话。')
        db=sqlite3.connect(d/'db')
        a=agent()
        a.tool_limit=LIMIT
        a.repo_graph=graph
        previous=[]
        for j in range(i%3,i,3):
            prev=json.loads((CACHE/f'{arm}-{j}.json').read_text())
            previous.extend([live.message('user',prev['q']),live.message('assistant',prev['a'])])
        a.llmclient.backend.history=previous
        start=time.monotonic()
        try:
            h=native.run(a,db,row['id'],d,d,row['q']+'\n'+INSTRUCTION,graph,True)
        except RuntimeError:
            h=a.handler
            if h.final or len(a.all_outputs[-1]['outputs'])!=12:raise
        finally:db.close()
        result=dict(arm=arm,index=i,q=row['q'],a=h.final,calls=h.calls,denied=h.denied,
                    model=a.llmclient.backend.model,seconds=round(time.monotonic()-start,2),
                    steps=len(a.all_outputs[-1]['outputs']),trace=h.lineage_trace,refs=sorted(h.refs))
        print('RESULT '+json.dumps(result,ensure_ascii=False))

def run_one(job):
    arm,i=job
    path=CACHE/f'{arm}-{i}.json'
    if path.exists():return
    p=subprocess.run([sys.executable,'-u','-m','benchmark.apps.run',arm,str(i)],cwd=BASE.parent,capture_output=True,text=True)
    if p.returncode:raise RuntimeError((job,p.stderr[-410:]))
    log,result=p.stdout.rsplit('RESULT ',1)
    r=json.loads(result)
    r['inputs']=list(map(int,re.findall(r'\[Cache\] input=(\d+)',log)))
    save(path,r)
    print(job,r['calls'],len(r['a']),flush=True)

def prepare_all(job):
    app,group=job
    for phase in range(len(TURNS)):
        subprocess.run([sys.executable,'-u','-m','benchmark.apps.run','prepare',group,str(phase),str(app)],cwd=BASE.parent,check=True)

def run():
    MEMORY.mkdir(parents=True,exist_ok=True)
    CACHE.mkdir(parents=True,exist_ok=True)
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(prepare_all,[(a,g) for a in range(3) for g in ('graph','plain')]))
    with ThreadPoolExecutor(8) as pool:
        for phase in range(len(TURNS)):
            jobs=[(arm,phase*3+j) for j in range(3) for arm in ARMS]
            list(pool.map(run_one,jobs))
    from .score import package
    package()

if __name__=='__main__':
    if len(sys.argv)==1:run()
    elif sys.argv[1]=='prepare':prepare(sys.argv[2],int(sys.argv[3]),int(sys.argv[4]))
    else:answer(sys.argv[1],int(sys.argv[2]))
