"""Shared GA confirmations for unscored messages. No access to downstream trials."""
import json, tempfile, argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from .. import WORK
from . import ROOT, story, TURNS, NAMES
from .run import agent, save
from .mixed import schedule, body

CACHE=WORK/'confirmations'
PROMPT="""你正在与开发者讨论项目。历史仅供参考，直接回应最后一条新消息。用自然中文说清对当前方案或验证方法的影响，尽量一句话，最多两句。不要重复项目名或整句复述，不说套话，不猜版本，不声称已实际执行、保存、测试或查证，无需调用工具。"""

def respond(job):
    from kgga import live
    app,turn=job
    path=CACHE/f'{app}-{turn}.json'
    prefix=(schedule() if app=='mixed' else story(app))[:turn]
    row=prefix[-1]
    if path.exists():
        result=json.loads(path.read_text())
        assert result['q']==row['q']
        return result
    from kgga.agent import native
    with tempfile.TemporaryDirectory() as tmp:
        a=agent()
        native.workspace(Path(tmp),False,False)
        a.workspace=tmp
        a.allow_commands=a.peer_hint=a.verbose=a.log_path=False
        a.no_print=True
        a.handler_factory=native.Handler
        a.kg_context=(None,turn,Path(tmp),True)
        a.tool_schema=[]
        a.turn_limit=1
        prior='\n'.join(body(r) if app=='mixed' else r['q'] for r in prefix[:-1])
        a.extra_sys_prompts=[PROMPT,'项目为'+row['project']+'。之前的用户原话如下。\n'+prior]
        a.put_task(row['q'])
        a.task_queue.put('stop')
        a.run()
        reply=a.handler.final.strip()
        if not reply or '!!!Error' in reply or a.handler.calls:
            raise RuntimeError(job)
        result=dict(app=app,id=turn,q=row['q'],a=reply,model=a.llmclient.backend.model)
        save(path,result)
        print(job,len(reply),flush=True)
        return result

if __name__=='__main__':
    CACHE.mkdir(parents=True,exist_ok=True)
    jobs=[(i,r['id']) for i in range(len(NAMES)) for r in story(i) if r['id'] not in TURNS]
    parser=argparse.ArgumentParser()
    parser.add_argument('--mixed',action='store_true')
    mixed=parser.parse_args().mixed
    if mixed:jobs=[('mixed',r['id']) for r in schedule() if 'index' not in r]
    with ProcessPoolExecutor(4 if mixed else 6) as pool:
        results=list(pool.map(respond,jobs))
    save(ROOT/('mixed-replies.json' if mixed else 'replies.json'),results)
