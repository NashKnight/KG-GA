"""Local-only GA chat. Serve the presentation and a session-scoped memory API."""
import shutil
from kgga.graph import dual, timeline, public_graph
from kgga.graph import repo_context as rc
import os, sys, json, re, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit
from kgga.sources.archaeology import research, repos
from kgga.graph.memory import Graph, root
os.environ['GA_LANG']='zh'
sys.path.insert(0,os.environ.get('GA_HOME',str(root/'third_party/GenericAgent')))
import agentmain
from kgga.agent import native

folder=root/'live_sessions'
folder.mkdir(mode=0o700,exist_ok=True)
lock=threading.RLock()
workers=threading.BoundedSemaphore(3)
busy=set()

def database(sid):
    g=Graph(folder/(sid+'.db'))
    dual.install(g.db)
    g.db.execute("""create table if not exists project_facts(
        id integer primary key,project text,turn integer,kind text,quote text,subjects text,
        retired_by integer,unique(project,turn,kind,quote))""")
    g.db.execute('create table if not exists subjects(turn integer,name text,primary key(turn,name))')
    g.db.execute('create table if not exists citations(project text,turn integer,doc text,primary key(project,turn,doc))')
    g.db.execute('create table if not exists ga_session(slot integer primary key,turn integer,state text)')
    g.db.execute('create table if not exists chat(id integer primary key,answer text,refs text,git text)')
    g.db.execute('create table if not exists sources(id integer primary key, repos text, evidence text)')
    g.db.execute('create table if not exists calls(id integer,label text)')
    g.db.execute('create table if not exists metrics(id integer primary key, seconds real,error text)')
    g.db.executescript('''create table if not exists objects(key text primary key, payload text);
    create table if not exists observations(id integer,key text, primary key(id,key));''')
    g.db.execute('''create view if not exists validity as
        select l.entity,l.id as start,min(u.new) as until_turn
        from links l left join updates u on l.id=u.old and l.entity=u.entity
        group by l.entity,l.id''')
    return g

def snapshot(sid):
    g=database(sid)
    try:
        rows=[]
        for i,q,k,a,refs,git in g.db.execute('select id,body,kind,answer,refs,git from events join chat using(id) order by id'):
            tags=[x for x, in g.db.execute('select entity from links where id=? order by entity',(i,))]
            prev=[x for x, in g.db.execute('select distinct old from updates where new=?',(i,))]
            entry=g.db.execute('select repos,evidence from sources where id=?',(i,)).fetchone()
            sources=json.loads(entry[1]) if entry else []
            tags=rc.semantic_tags(q,tags,json.loads(entry[0]) if entry else [])
            k=rc.question_kind(q,k)
            for item in sources:
                if item['rel']!='提交可达性':item['text']=item['text'][:320]
            calls=[x for x, in g.db.execute('select label from calls where id=? order by rowid',(i,))]
            seconds,error=g.db.execute('select seconds,error from metrics where id=?',(i,)).fetchone() or (None,None)
            decision=g.db.execute('select phrase from decisions where turn=?',(i,)).fetchone()
            rows.append(dict(decision=decision[0] if decision else '',seconds=seconds,error=error,calls=calls,sources=sources,repos=json.loads(entry[0]) if entry else [],id=i,q=q,kind=k,a=a,tags=tags,prev=prev,refs=json.loads(refs),git=json.loads(git)))
        visual=timeline.relations(g.db)
        projects=dict(g.db.execute('select turn,project from decisions union select turn,project from bridges'))
        graph_docs={}
        for r in rows:
            i=r['id']
            r['project']=projects.get(i)
            r['visual']=visual.get(i,{})
            r['facts']=[dict(id=j,kind=k,quote=s,retired_by=t,project=p,subjects=json.loads(names)) for j,k,s,t,p,names in g.db.execute(
                'select id,kind,quote,retired_by,project,subjects from project_facts where turn=? order by id',(i,))]
            if r['facts']:
                retired=[j for j, in g.db.execute('select distinct turn from project_facts where retired_by=?',(i,))]
                r['visual']['retires']=[j for j in retired if not g.db.execute(
                    'select 1 from project_facts where turn=? and (retired_by is null or retired_by>?)',(j,i)).fetchone()]
                r['prev'].extend(retired)
                r['visual']['label']=' · '.join(x['kind'] for x in r['facts']) if len(r['facts'])>1 else r['visual']['label']
            r['prev']=sorted(set(r['prev']+r['visual'].get('retires',[])))
            r['keys']=[]
            r['graphDocs']=[]
            for item in r['sources']:
                if not item.get('url','').startswith('https://'):continue
                if 'origin' not in item and 'source' in item:
                    item=next((d for name in r['repos'] if (d:=public_graph.normalize(item,name))),item)
                key=dual.key(item)
                r['graphDocs'].append({field:item[field] for field in ('a','b','rel','url','direct') if field in item})
                graph_docs[key]=item
                r['keys'].append(key)
            r['cited']=dual.citations(r['a'] or '',r['keys'])
        # Send only edges supported by documents visible in this conversation.
        # No exposure of other sessions' public lookup history.
        edges=[]
        for key,item in graph_docs.items():
            if item.get('rel') in ('源码','提交可达性','PR','Issue','讨论','评审') and 'origin' not in item and key not in dual.history().docs:
                continue
            if key in dual.history().docs and 'origin' not in item:
                edges.extend(e for e in dual.history().edges if e[3]==key)
            elif item.get('origin'):
                edges.extend([a,rel,b,key] for a,rel,b in dual.triples(item))
        return dict(rows=rows,busy=sid in busy,edges=edges)
    finally:g.db.close()

def begin(sid,q):
    g=database(sid)
    try:
        c=g.db
        i=c.execute('select coalesce(max(id),0)+1 from events').fetchone()[0]
        with c:
            c.execute('insert into events values(?,?,?)',(i,q,'闲聊'))
            c.execute('insert into chat values(?,null,?,?)',(i,'[]','[]'))
        return i,[],None
    finally:g.db.close()

def clear_session(sid):
    private=folder/(sid+'.ga')
    if private.exists():shutil.rmtree(private)
    g=database(sid)
    try:
        with g.db as c:
            for table in ('project_facts','subjects','ga_session','decisions','bridges','citations','observations','objects','metrics','calls','sources','chat','events','links','updates','digest','repo'):
                c.execute('delete from '+table)
    finally:g.db.close()

def retrieve(sid,q,i):
    g=database(sid)
    try:
        past=g.db.execute('select repos,evidence from sources where id<? order by id desc limit 1',(i,)).fetchone()
        prior=json.loads(past[0]) if past else []
        if prior and not repos(q) and '刚才' in q and not re.search('刷新|联网|最新',q):
            names,items=prior,json.loads(past[1])
        else:
            names,items=research(q,prior)
            public_graph.ingest(folder,names,items)
        current=g.db.execute('select repos,evidence from sources where id=?',(i,)).fetchone()
        if current:
            names=list(dict.fromkeys(json.loads(current[0])+names))
            items=json.loads(current[1])+items
        return save_sources(g.db,i,names,items)
    finally:g.db.close()

def save_sources(db,i,names,items):
    if not names:return [],[]
    items=list({(x['a'],x['rel'],x['b'],x['url']):x for x in items}.values())[:75]
    with db as c:
        for item in items:
            key=json.dumps([item['a'],item['rel'],item['b'],item['url']],ensure_ascii=False)
            c.execute('insert or replace into objects values(?,?)',(key,json.dumps(item)))
            c.execute('insert or ignore into observations values(?,?)',(i,key))
        c.execute('insert or replace into sources values(?,?,?)',(i,json.dumps(names),json.dumps(items)))
        c.executemany('insert or ignore into links values(?,?)',[(x,i) for x in names])
    return names,items


def message(role,text):
    return {'role':role,'content':[{'type':'text','text':text}]}


def restore_agent(db,sid,i,q):
    """Rehydrate the GA backend, handler summaries and checkpoint for this session only."""
    with lock:
        agent=agentmain.GenericAgent()
    agent.verbose=False
    agent.llmclient.log_path=False
    row=db.execute('select turn,state from ga_session where slot=1 and turn<?',(i,)).fetchone()
    last,state=(row[0],json.loads(row[1])) if row else (0,{})
    history=state.get('messages',[])
    agent.history=state.get('summaries',[])
    # Migrate old sessions and include uncheckpointed turns after a failed call.
    for body,answer in db.execute("""select body,answer from events join chat using(id)
                                    where id>? and id<? order by id""",(last,i)):
        history.append(message('user',body))
        agent.history.append('[USER]: '+agentmain.smart_format(body,max_str_len=200))
        if answer:
            history.append(message('assistant',answer))
            agent.history.append('[Agent] '+agentmain.smart_format(answer,max_str_len=80))
    agent.llmclient.backend.history=history
    from types import SimpleNamespace
    agent.handler=SimpleNamespace(working=state.get('working',{}))
    return agent

def checkpoint(handler,result):
    # Keep GA's pruned messages including tool exchanges. The next turn should see
    # the user-facing answer, not the graph extractor's JSON or entity markup.
    messages=[]
    for msg in handler.parent.llmclient.backend.history:
        blocks=[b for b in msg['content'] if b.get('type') in ('text','tool_use','tool_result')]
        if blocks:messages.append(dict(role=msg['role'],content=blocks))
    if messages and messages[-1]['role']=='assistant':
        messages[-1]=message('assistant',result)
    return json.dumps(dict(messages=messages,summaries=handler.history_info,
                           working=handler.working),ensure_ascii=False)


def record_calls(db,i,handler):
    docs=handler.docs
    if docs:save_sources(db,i,list(dict.fromkeys(x['a'] for x in docs)),docs)
    keys=[dual.key(x) for x in docs]
    with db:
        db.executemany('insert into calls values(?,?)',[(i,name) for name in handler.calls])
        db.execute('update chat set refs=?,git=? where id=?',(json.dumps(sorted(handler.refs-{i})),json.dumps([x['url'] for x in docs]),i))
        if set(handler.calls)&{'query_project','query_timeline','query_repository','refresh_repository','git_history','git_links','query_changes','query_shared','read_history','walk_history'}:
            db.execute("update events set kind='提问' where id=? and kind='闲聊'",(i,))
        for k in dual.citations(handler.final,keys):
            db.execute('insert or ignore into citations select project,turn,doc from bridges where turn=? and doc=?',(i,k))


def generate_reply(sid,q,job):
    import time
    start=time.monotonic()
    failure=state=None
    i,_,_=job
    try:
        g=database(sid)
        try:
            agent=restore_agent(g.db,sid,i,q)
            handler=native.run(agent,g.db,i,folder,folder/(sid+'.ga'),q)
            result,tags=handler.final,[]
            record_calls(g.db,i,handler)
        finally:g.db.close()
        state=checkpoint(handler,result)
        print('answered',i,len(result),flush=True)
    except Exception as exc:
        print('GA failure',type(exc).__name__,flush=True)
        result='';tags=[]
        failure=type(exc).__name__
    g=database(sid)
    try:
        with g.db as c:
            c.execute('replace into metrics values(?,?,?)',(i,time.monotonic()-start,failure))
            c.execute('update chat set answer=? where id=?',(result,i))
            if state:
                c.execute('insert or replace into ga_session values(1,?,?)',(i,state))
            src=c.execute('select repos from sources where id=?',(i,)).fetchone()
            tags=rc.semantic_tags(q,tags,json.loads(src[0]) if src else [])
            c.executemany('insert or ignore into links values(?,?)',[(x,i) for x in tags])
        g.consolidate()
    finally:
        g.db.close()

def answer(sid,q,job):
    try:
        generate_reply(sid,q,job)
    finally:
        with lock:
            busy.discard(sid)
            workers.release()

class Api(BaseHTTPRequestHandler):
    def reply(self,obj,status=200):
        html=isinstance(obj,bytes)
        body=obj if html else json.dumps(obj,ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type',('text/html' if html else 'application/json')+'; charset=utf-8')
        self.send_header('Content-Length',str(len(body)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Frame-Options','SAMEORIGIN')
        self.end_headers()
        self.wfile.write(body)
    def valid(self):
        return self.headers.get('Host','').split(':')[0] in ('localhost','127.0.0.1')
    def do_GET(self):
        if self.valid() and urlsplit(self.path).path in ('/','/demo.html','/arch.html'):
            return self.reply((root/'demo.html').read_bytes())
        self.reply({},404)
    def do_POST(self):
        if (not self.valid() or self.path!='/api/live' or self.headers.get('X-GA')!='live'
            or (self.headers.get('Origin') and urlsplit(self.headers['Origin']).netloc!=self.headers['Host'])):
            return self.reply({},403)
        try:
            size=int(self.headers['Content-Length'])
            if not 0<size<12000:raise ValueError()
            data=json.loads(self.rfile.read(size))
            sid=data['sid']
            if not re.fullmatch('[a-f0-9]{32}',sid):raise ValueError()
            q=data.get('q','').strip()
            if len(q)>1800:raise ValueError()
        except (KeyError,ValueError,TypeError,AttributeError):return self.reply({},400)
        with lock:
            if data.get('action')=='clear':
                if sid in busy:return self.reply({},409)
                clear_session(sid)
                return self.reply(snapshot(sid))
            if q:
                if sid in busy or not workers.acquire(False):return self.reply({},409)
                try:
                    job=begin(sid,q)
                    busy.add(sid)
                    threading.Thread(target=answer,args=(sid,q,job),daemon=True).start()
                except Exception:
                    busy.discard(sid)
                    workers.release()
                    raise
            self.reply(snapshot(sid))
    def log_message(self,*args):pass
if __name__=='__main__':
    port=int(os.environ.get('PORT','8793'))
    http=ThreadingHTTPServer(('127.0.0.1',port),Api)
    print('Ready',port,flush=True)
    http.serve_forever()
