"""Typed, source-backed public edges and private project assertions."""
import re,hashlib
from collections import defaultdict
from functools import lru_cache
from kgga.graph.memory import load,root
from kgga.sources.archaeology import repos

def snapshot():
    a,b=load('evidence'),load('supplement')
    return {k:a[k]+b[k] for k in ('requests','items')}

def key(item):
    label=item['url']
    if item.get('direct'):
        label+='|'+item['origin']+'|'+item['rel']+'|'+item['b']
    return hashlib.sha256(label.encode()).hexdigest()[:16]

def triples(x):
    repo,kind,b,text=x['a'],x['rel'],x['b'],x['text']
    loc=lambda label:repo+' · '+label
    tag=lambda v:loc('Tag '+v)
    pr=lambda n:loc('PR #'+n)
    issue=lambda n:loc('Issue #'+n)
    if x.get('direct'):
        src=x['origin']
        for k in ('PR','Issue'):
            src=src.replace(repo+' '+k+' #',repo+' · '+k+' #')
        if src.startswith(repo+'@'):src=loc(src.split('@')[-1])
        dest=loc(b)
        if kind=='合入':dest=loc(b.split('@')[-1])
        if kind=='声明修复':dest=b.replace(' Issue #',' · Issue #')
        if kind=='公告引用':src=loc('Release '+src)
        yield src,kind,dest
    elif kind=='包含提交' and 'origin' in x:
        yield repo,kind,loc(b.split('@')[-1])
    elif kind in ('PR','Issue'):
        n=b.split('/')[-1]
        obj=pr(n) if kind=='PR' else issue(n)
        yield repo,'收录',obj
        if kind=='PR':
            if x.get('sha'):yield obj,'合入',loc(x['sha'][:10])
            for num in x.get('references',[]):yield obj,'提及',issue(str(num))
            for word,num in re.findall(r'(?i)\b(fixes|closes|resolves|refs)\s+#(\d+)',text):
                yield obj,'引用' if word.lower()=='refs' else '声明修复',issue(num)
    elif kind=='提交可达性':
        sha=loc(b[:10])
        yield repo,'包含提交',sha
        for v,flag in re.findall(r'(\S+) 包含该提交 = (True|False)',text):
            yield tag(v),'包含' if flag=='True' else '不含',sha
    elif kind=='Release':
        v=b.split('/')[-1]
        yield repo,'发布',loc('Release '+v)
        yield loc('Release '+v),'对应',tag(v)
        for num in re.findall(r'#(\d+)',text)[:6]:yield loc('Release '+v),'公告提及',loc('#'+num)
    elif kind=='源码':
        v,path=b.split(' ',1)
        file=loc(path+'@'+v)
        yield repo,'有标签',tag(v)
        yield tag(v),'含测试' if 'test' in path and not path.endswith('/testing.py') else '含文件',file
        for pkg,version in re.findall(r'"([\w@/.-]+)(?:":\s*"|(?=>=))(>=\d+\.\d+\.\d+|\d+\.\d+\.\d+)"',text):
            yield file,'声明依赖',pkg+'@'+version
        for link in re.findall(r'raw.githubusercontent.com/([\w-]+/[\w-]+)/',text):
            yield file,'读取版本',link.lower()
    elif kind=='讨论':
        num,cid=b.split('/')
        target=pr(num) if '/pull/' in x['url'] else issue(num)
        yield target,'讨论',loc('评论 '+cid)
    elif kind=='评审':
        m=re.search(r'/pull/(\d+)',x['url'])
        if m and text!='空列表':yield pr(m[1]),'收到评审',loc(b+' '+text.split()[0])
    elif kind=='包元数据':
        yield b,'来自',repo
    else:yield repo,kind,loc(b)

class History:
    def __init__(self,items):
        self.docs={key(x):x for x in items}
        self.edges=[]
        self.by_repo=defaultdict(list)
        self.adj=defaultdict(list)
        self.cross=defaultdict(set)
        def add(k,a,r,b):
            self.edges.append((a,r,b,k))
            self.adj[a].append((b,k));self.adj[b].append((a,k))
        for k,x in self.docs.items():
            self.by_repo[x['a']].append(k)
            for edge in triples(x):add(k,*edge)
        # Only map package identities backed by a package manifest or a known distribution.
        packages={'click':'pallets/click'}
        for x in items:
            if x['rel']=='包元数据':packages[x['b'].rsplit('@',1)[0]]=x['a']
        for a,r,b,k in self.edges.copy():
            if r=='声明依赖' and b.rsplit('@',1)[0] in packages:
                target=packages[b.rsplit('@',1)[0]]
                self.cross[self.docs[k]['a']].add(target)
                if (target,k) not in self.adj[b]:add(k,b,'包映射',target)
            if r=='读取版本':self.cross[self.docs[k]['a']].add(b)
        for name in list(self.by_repo):
            for k in self.by_repo[name]:
                if 'brew upgrade' in self.docs[k]['text'] and name!='homebrew/brew':
                    self.cross[name].add('homebrew/brew')
                    add(k,name,'调用 brew upgrade','homebrew/brew')
    def walk(self,names,q,limit=12):
        scope=set(names)
        for name in names:scope.update(self.cross[name])
        candidates=[k for repo in sorted(scope) for k in self.by_repo.get(repo,[]) if self.docs[k]['text'].strip()!='COMMENTED']
        hints={'讨论':'讨论|意见|回复|提议|建议|rebase','评审':'评审|approved','源码':'源码|测试|实现|参数|断言|代码|依赖|catalog|命令','提交可达性':'提交|哈希|标签|回滚|可达|合并','Release':'公告|release|正式发布','Issue':'问题|反馈|工单|issue','PR':'pr|合并|动机|为什么','包元数据':'npm|包名|元数据','上游文档':'手册|选项|包管理器','上游文件':'cask|架构'}
        words=re.findall(r'[\w.-]{3,}',q.lower(),re.ASCII)
        def score(k):
            x=self.docs[k];body=(x['b']+' '+x['text']).lower()
            weight=5*bool(re.search(hints.get(x['rel'],'(?!)'),q,re.I))
            return weight+sum(3 for w in set(words) if w in body)+2*(x['a'] in names)+int('APPROVED' in x['text'])
        ranked=sorted(candidates,key=score,reverse=True)
        selected=[]
        def take(k):
            if k in candidates and k not in selected and len(selected)<limit:selected.append(k)
        # Traverse the real PR, commit, tag and dependency joins before lexical backfill.
        for a,r,b,k in self.edges:
            if k in ranked[:3] and r in ('声明修复','合入','包含','声明依赖','对应'):
                for node in (a,b):
                    neighbors=[j for _,j in self.adj[node] if j in candidates]
                    for j in sorted(set(neighbors),key=lambda j:(-score(j),j))[:2]:take(j)
        for kind in ['PR','提交可达性','源码','上游文档','包元数据','Issue','Release','讨论','评审']:
            match=next((k for k in ranked if self.docs[k]['rel']==kind),None)
            if match:take(match)
        for repo in sorted(scope):
            match=next((k for k in ranked if self.docs[k]['a']==repo),None)
            if match:take(match)
        for k in ranked:take(k)
        return selected
@lru_cache(maxsize=1)
def history():return History(snapshot()['items'])

def project(q,known=()):
    explicit=re.findall('「([^」]{1,40})」',q)
    if not explicit:
        match=re.search(r'(?:名字叫|项目名叫|项目叫|平台叫|助手叫|叫)([一-龥A-Za-z0-9_-]{2,16}?)(?=的(?:发布平台|终端|项目|助手|工具|平台|应用)|[，。,. ]|$)',q)
        if match and re.search(r'项目叫|平台叫|助手叫|名字叫|项目名叫|做.*叫',q):
            explicit=[match[1]]
    return next(iter(explicit),None) or next((x for x in known if x in q),None)

def relevant(q):
    return bool(repos(q) or re.search(r'项目|仓库|软件|发布|回滚|锁定|部署|撤回|签批|分支|依赖|验收|代码|[A-Z]+-\d+|github|commit|pull request|版本|升级|源码|合并|编译|接口|程序|开源|测试|上游|技术选型',q,re.I))

def discover(q):
    h=history()
    direct=[x for x in repos(q) if x in h.by_repo]
    aliases={repo.split('/')[-1]:repo for repo in h.by_repo}
    aliases.update({'homebrew':'homebrew/brew'})
    return list(dict.fromkeys(direct+[v for k,v in aliases.items() if re.search(r'(?<![a-z])'+re.escape(k)+r'(?![a-z])',q.lower())]))

def install(db):
    db.executescript('''create table if not exists decisions(
    project text,turn integer,kind text,body text,phrase text,primary key(project,turn));
    create table if not exists bridges(project text,turn integer,repo text,doc text,
    primary key(project,turn,repo,doc));''')

def store(db,p,i,q,kind,phrase,keys,graph=None):
    if not p:return
    with db:
        if phrase and phrase in q and kind in ('需求','约束','计划','撤回','生效','回滚','选型','反馈'):
            db.execute('insert or replace into decisions values(?,?,?,?,?)',(p,i,kind,q,phrase))
        for k in keys:
            db.execute('insert or ignore into bridges values(?,?,?,?)',(p,i,(graph or history()).docs[k]['a'],k))

def trace(db,p,i):
    names=[x[0] for x in db.execute('select repo from bridges where project=? and turn<? group by repo order by min(turn),repo',(p,i))]
    facts=list(db.execute('select turn,kind,body from decisions where project=? and turn<? order by turn',(p,i)))
    return names,(facts[:4]+facts[-10:] if len(facts)>14 else facts)

def lookup(db,p,i,q,context='',limit=16):
    saved,facts=trace(db,p,i)
    names=list(dict.fromkeys(discover(q)+saved))
    keys=history().walk(names,q+' '+context,limit)
    return names,facts,keys

def citations(answer,keys):
    """Only link a document when its local reference occurs in this answer."""
    linked=[]
    for item in re.findall(r'\[([0-9 ,，–-]+)\]',answer):
        for part in re.split('[,，]',item):
            match=re.fullmatch(r' *(\d{1,4})(?: *[-–] *(\d{1,4}))? *',part)
            if match:
                start,end=int(match[1]),int(match[2] or match[1])
                if 1<=start<=end<=len(keys):linked.extend(keys[start-1:end])
    return list(dict.fromkeys(linked))

def record_citations(db,p,i,answer,keys):
    db.execute('''create table if not exists citations(
        project text,turn integer,doc text,primary key(project,turn,doc))''')
    with db:
        db.executemany('insert or ignore into citations values(?,?,?)',
                       [(p,i,k) for k in citations(answer,keys)])
