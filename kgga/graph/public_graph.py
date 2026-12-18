"""Persistent, public-only additions to the frozen experiment graph."""
import json,re,sqlite3,time
from contextlib import closing
from datetime import datetime,timezone
from urllib.parse import urlsplit,urlencode
from kgga.sources.archaeology import SLUG,online,resolved_repo
from kgga.sources.issue_numbers import numbers as issue_numbers
from kgga.sources.public_http import get
from kgga.graph import dual

TTL=6*3600
REFRESH=re.compile(r'联网|刷新|最新|最近|刚发布|同步仓库|更新图谱|当前版本|有新.{0,4}(版本|提交|发布)')
CATEGORIES=[('Issue',r'issues?|工单'),('PR',r'\bpr\b|合并请求'),('Release',r'release|发布公告|发行版'),
            ('提交',r'commit|提交'),('源码',r'源码|代码文件'),('README',r'readme|自述文件')]


def database(folder):
    db=sqlite3.connect(folder/'public-graph.sqlite',timeout=15)
    db.executescript('''create table if not exists documents(
        repo text, uid text, payload text, fetched real, primary key(repo,uid));
        create table if not exists refresh(repo text primary key, fetched real);''')
    return db


def item_is_summary(doc):
    return bool(doc.get('summary_only'))


def normalize(item,repo):
    """Convert public API evidence to the schema used by dual.History."""
    if item.get('source') not in ('GitHub API','GitHub Raw'):return
    u=urlsplit(item['url'])
    if u.scheme!='https' or u.hostname!='github.com' or not re.fullmatch(SLUG,repo):return
    if not (u.path.lower()+'/').startswith('/'+repo.lower()+'/'):return
    path=u.path[len(repo)+2:]
    doc=dict(item,a=repo,origin=item['a'])
    rel=doc['rel']
    if rel in ('Issue','PR'):
        m=re.fullmatch(r'(?:issues|pull)/(\d+)',path)
        if not m:return
        if item['b'].isdigit():doc['summary_only']=True
        doc['b']=('issues/' if rel=='Issue' else 'pulls/')+m[1]
    elif rel=='发布':
        doc.update(rel='Release',b='releases/tags/'+item['b'])
    elif rel=='读取':
        doc['rel']='README' if item['b']=='README' else '源码'
        if doc['rel']=='源码':
            if '/' not in item['b']:return
            doc['b']=item['b'].replace('/',' ',1)
    elif rel in ('评论','评审','声明修复','合入','修改','公告引用'):
        doc['direct']=True
    elif rel not in ('包含提交','目录','项目说明','Star','未关闭 Issue','已关闭 Issue'):return
    return doc


def ingest(folder,names,items,now=None):
    now=time.time() if now is None else now
    docs=[]
    for item in items:
        for repo in names:
            doc=normalize(item,repo)
            if doc:
                doc['fetched']=datetime.fromtimestamp(now,timezone.utc).isoformat()
                docs.append(doc)
                break
    if not docs:return 0
    with closing(database(folder)) as db,db:
        for doc in docs:
            uid=dual.key(doc)
            if item_is_summary(doc):
                prior=db.execute('select payload from documents where repo=? and uid=?',(doc['a'],uid)).fetchone()
                if prior and not item_is_summary(json.loads(prior[0])):continue
            db.execute('''insert into documents values(?,?,?,?) on conflict(repo,uid)
                        do update set payload=excluded.payload,fetched=excluded.fetched
                        where excluded.fetched>=documents.fetched''',
                       (doc['a'],uid,json.dumps(doc,ensure_ascii=False),now))
    return len(docs)


def load(folder):
    docs=dict(dual.history().docs)
    with closing(database(folder)) as db:
        for uid,raw in db.execute('select uid,payload from documents order by fetched,uid'):
            docs[uid]=json.loads(raw)
    return dual.History(list(docs.values()))


def search(name):
    if not re.fullmatch(r'[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,99}',name):return []
    result=get('https://api.github.com/search/repositories?'+urlencode(
        dict(q=name+' in:name',sort='stars',per_page=5))) or {}
    return [x['full_name'].lower() for x in result.get('items',[])
            if x['name'].lower()==name.lower() and re.fullmatch(SLUG,x['full_name'])]


def wanted(q):
    return [key for key,pat in CATEGORIES if re.search(pat,q,re.I|re.ASCII)]


def matches(doc,q):
    numbers=issue_numbers(q)
    if numbers:
        return any(re.search(r'/(?:pull|issues)/'+n+r'(?:$|[#/])',doc['url']) for n in numbers)
    kinds=wanted(q)
    return any(k in doc['rel'] for k in kinds)


def topic(q):
    if not re.search('issue|工单|合并请求|PR|反馈|报错|讨论',q,re.I):return ''
    explicit=re.search(r'(?:关键词|关键字|搜索词)[：: ]*["“]?([一-龥A-Za-z0-9_.-]{2,32})',q)
    if explicit:return explicit[1]
    return next((s for s in ('订阅链接','订阅地址','自动更新','输入法','内存泄漏','安装失败','启动失败','连接超时','鼠标捕获','折行链接','兼容性','崩溃','乱码','闪退') if s in q),'')


def find_discussion(repo,q,term):
    from kgga.sources.archaeology import edge
    kind='pr' if re.search(r'合并请求|\bpr\b',q,re.I|re.ASCII) else 'issue'
    params=urlencode(dict(q=f'repo:{repo} is:{kind} in:title,body "{term}"',per_page=5))
    result=get('https://api.github.com/search/issues?'+params)
    if not result or result.get('incomplete_results'):return []
    return [edge(repo,'PR' if kind=='pr' else 'Issue','#'+str(x['number']),x['html_url'],'GitHub API',
                 x['title']+' '+(x.get('body') or '')) for x in result.get('items',[])]


def refresh(folder,h,repo,q,force=False):
    """Refresh a referenced repository, never mark a failed fetch as fresh."""
    if not re.fullmatch(SLUG,repo):return repo,''
    now=time.time()
    docs=[h.docs[k] for k in h.by_repo.get(repo,[])]
    with closing(database(folder)) as db:
        last=db.execute('select fetched from refresh where repo=?',(repo,)).fetchone()
    old=not last or now-last[0]>TTL
    numbers=set(issue_numbers(q))
    term=topic(q) if not numbers else ''
    need_search=term and not any(term in d['text'] and not item_is_summary(d) and d['rel'] in ('Issue','PR') for d in docs)
    missing=any(not any(matches(d,'#'+n) and not item_is_summary(d) and d['rel'] in ('Issue','PR') for d in docs) for n in numbers)
    missing |= any(not any(k in d['rel'] for d in docs) for k in wanted(q))
    versions=re.findall(r'(?<![\d.])v?\d+\.\d+\.\d+',q)
    missing |= any(not any(v in d['b'] or v in d['text'] for d in docs) for v in versions)
    explicit=repo in dual.repos(q)
    requested=re.findall(r'github\.com/'+re.escape(repo)+r'/blob/([A-Za-z0-9_.-]+/[\w./-]+)',q,re.I)
    missing |= any(not any(d['url'].endswith('/blob/'+path) for d in docs) for path in requested)
    if not any(d['rel'] not in ('Star','未关闭 Issue','已关闭 Issue') and not item_is_summary(d) for d in docs):
        missing=True
    if not (force or REFRESH.search(q) or need_search or missing or not docs or
            (old and (explicit or wanted(q) or numbers or repo not in dual.history().by_repo))):
        return repo,''
    query=q
    if versions and 'Release' in wanted(q) and '/releases/tag/' not in query:
        query+=' /releases/tag/'+versions[0]
    try:
        items=online(repo,query,[])
    except (ValueError,KeyError,TypeError,AttributeError):
        items=[]
    repo=resolved_repo(repo,items)
    if term:items.extend(find_discussion(repo,q,term))
    count=ingest(folder,[repo],items,now)
    if not count:return repo,repo+' 联网未取得资料，保留已有快照，无法确认最新状态'
    with closing(database(folder)) as db,db:
        if any(x['rel']=='项目说明' for x in items):
            db.execute('insert or replace into refresh values(?,?)',(repo,now))
    fresh=[d for item in items if (d:=normalize(item,repo))]
    note=f'{repo} · GitHub 更新 {count} 条公开资料'
    incomplete=bool(term and not any(term in d['text'] for d in fresh)) or any(not any(k in d['rel'] for d in fresh) for k in wanted(q))
    if incomplete or any(not any(matches(d,'#'+n) and d['rel'] in ('Issue','PR') for d in fresh) for n in numbers):
        note+='，部分目标资料未能更新，旧资料不能证明最新状态'
    return repo,note


def prioritize(h,names,q,keys,limit=16):
    candidates=[k for repo in names for k in h.by_repo.get(repo,[])]
    versions=re.findall(r'(?<![\d.])v?\d+\.\d+\.\d+',q)
    ranked=[k for k in candidates if matches(h.docs[k],q) or h.docs[k]['url'] in q or
            any(v in h.docs[k]['b'] for v in versions)]
    if REFRESH.search(q) or any(r not in dual.history().by_repo for r in names):
        ranked.extend(k for k in candidates if 'origin' in h.docs[k] and h.docs[k]['rel'] in
                      ('项目说明','README','Release','包含提交'))
    ranked=list(dict.fromkeys(ranked))
    ranked.sort(key=lambda k:h.docs[k].get('fetched',''),reverse=True)
    ranked.sort(key=lambda k:(not matches(h.docs[k],q),not any(v in h.docs[k]['b'] for v in versions),h.docs[k]['url'] not in q,
                              'origin' not in h.docs[k],h.docs[k].get('direct',False)))
    term=topic(q)
    if term:ranked.sort(key=lambda k:term not in h.docs[k]['text'])
    return list(dict.fromkeys(ranked[:10]+keys))[:limit]


def context(folder,db,p,i,q,recent):
    h=load(folder)
    saved,facts=dual.trace(db,p,i)
    direct=dual.repos(q) or dual.discover(q)
    if not direct:
        mentioned=[r for r in h.by_repo if re.search(r'(?<![A-Za-z0-9_.-])'+re.escape(r.split('/')[-1])+r'(?![A-Za-z0-9_.-])',q,re.I)]
        if len(mentioned)==1:direct=mentioned
    names=list(dict.fromkeys(direct+saved))
    notes=[]
    if not names and re.fullmatch(SLUG,p):names=[p]
    from kgga.graph.repo_context import public_name
    slug=public_name(q)
    if slug and not dual.repos(q) and not dual.discover(q):
        matches_by_name=[n for n in h.by_repo if n.split('/')[-1].lower()==slug]
        candidates=matches_by_name or search(slug)
        if candidates:
            direct=candidates[:1]
            names=list(dict.fromkeys(direct+names))
            notes.append('只按名称匹配了候选仓库 '+direct[0]+'，请注明未确认归属。')
    if not direct and not names and slug:
        notes.append('未核实仓库名称，请向用户确认完整仓库地址。')
    targets=direct or names[:1]
    has_number = bool(issue_numbers(q))
    if not direct and len(names)>1 and not has_number:
        targets=names[:2] if REFRESH.search(q) else names[:1]
    if has_number and len(names)>1 and not direct:
        targets=[next((r for r in names if any(matches(h.docs[k],q) for k in h.by_repo[r])),names[0])]
    for index, repo in enumerate(targets):
        canonical, note = refresh(folder, h, repo, q)
        if canonical != repo:
            names[names.index(repo)] = canonical
            targets[index] = canonical
        if note:notes.append(note)
    if notes:h=load(folder)
    keys=h.walk(names,q+' '+recent,16)
    keys=prioritize(h,targets,q,keys)
    if has_number and not any(matches(h.docs[k],q) for k in keys):
        notes.append('未核实指定编号，不能用其他记录替代。')
    return h,facts,keys,notes
