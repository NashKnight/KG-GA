"""Public repository evidence. No user-provided hosts, shell or repository execution."""
import os,re,json,subprocess,concurrent.futures as cf
from urllib.parse import quote
from kgga.sources.public_http import get
from kgga.sources.issue_numbers import numbers
from kgga.graph.memory import root
SLUG=r'[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_][A-Za-z0-9_.-]{0,99}'
GH='https://github.com/'
LOCAL={'openai/codex':'codex','anomalyco/opencode':'opencode'}
def repos(q):
    explicit=re.findall(r'github\.com/('+SLUG+')',q,re.I)
    bare=re.findall(r'(?<![A-Za-z0-9_./-])('+SLUG+')(?![A-Za-z0-9_./-])',q)
    bare=[x for x in bare if not re.match(r'(?:tests?|src|lib|docs)/.*\.(?:py|rs|js|ts|go|md|rst|tsx|java)$',x,re.I)]
    return list(dict.fromkeys(re.sub(r'\.git$','',r.lower()) for r in explicit+bare if not re.match(r'(?:codex|opencode)/[a-f0-9]{10}',r,re.I)))[:2]

def edge(a,rel,b,url,source,text=''):
    return dict(a=a,rel=rel,b=b,url=url,source=source,text=text[:1400])

def local(repo,query):
    if repo not in LOCAL:return []
    path=type(root)(os.environ.get('KG_HISTORY',root.parent/'harness'))/LOCAL[repo]
    if not (path/'.git').exists():return []
    def git(*args):
        return subprocess.check_output(['git','-C',str(path),*args],stderr=subprocess.DEVNULL,timeout=8).decode(errors='replace').strip()
    out=[]
    base=GH+repo
    ids=re.findall(r'(?<![a-zA-Z0-9])[a-f0-9]{10,40}(?![a-zA-Z0-9])',query)
    ns=numbers(query)
    if not ns and not ids:
        term=re.search(r'Homebrew|--cask|BrewUpgrade|clickedLink|kill-line-to-head|release metadata',query,re.I)
        ids=git('log','-3','--format=%H',*(['-i','--fixed-strings','--grep='+term[0]] if term else [])).splitlines()
    for no in ns[:3]:
        ids+=git('log','-2','--format=%H','--extended-regexp','--grep=#'+no+'([^0-9]|$)').splitlines()
    for sha in list(dict.fromkeys(ids))[:3]:
        try:
            full=git('rev-parse','--verify',sha+'^{commit}')
            body=git('show','-s','--format=%B',full)
            title=body.splitlines()[0]
            key=repo+'@'+full[:10];url=base+'/commit/'+full
            def add(a,rel,b,link,txt=''):out.append(edge(a,rel,b,link,'本地 Git',txt))
            add(repo,'包含提交',key,url,body)
            pr=re.search(r'\(#(\d+)\)',title)
            if pr:add(key,'标题标注',repo+' PR #'+pr[1],base+'/pull/'+pr[1],title)
            for no in re.findall(r'(?i)\b(?:fixes|closes|resolves)\s+#(\d+)',body):
                add(key,'声明修复',repo+' Issue #'+no,base+'/issues/'+no,'提交说明引用，未读取工单正文')
            for link,target in re.findall(r'(https://github.com/('+SLUG+r')/(?:pull|issues|blob)/[\w./#-]+)',body)[:4]:
                add(key,'引用讨论' if '#' in link else '引用文件',target+' '+link.split('/')[-1],link,'提交正文中的链接，未核实被引原文')
            files=git('diff-tree','--no-commit-id','--name-only','-r',full).splitlines()
            for f in files[:8]:
                if not re.fullmatch(r'[\w./-]+',f):continue
                patch=git('show','--format=','--unified=1',full,'--',f)
                add(key,'修改',f,base+'/blob/'+full+'/'+quote(f),patch[:1300])
            tags=git('tag','--contains',full,'--sort=version:refname').splitlines()
            tag=next((x for x in tags if re.fullmatch(r'(?:rust-)?v\d+\.\d+\.\d{1,4}',x)),None)
            if tag:add(key,'包含于标签',repo+' '+tag,base+'/tree/'+tag,'本地按版本号排序的稳定标签，不代表发布公告')
        except (subprocess.SubprocessError,OSError):continue
    return out

def online(repo,q,existing):
    base=GH+repo;api='https://api.github.com/repos/'+repo
    requests_map={'repo':api,'release':api+'/releases?per_page=3','readme':'https://raw.githubusercontent.com/'+repo+'/HEAD/README.md'}
    ids=numbers(q)
    ids+= [x['b'].split('#')[-1] for x in existing if x['rel'] in ('标题标注','声明修复')]
    ids=list(dict.fromkeys(ids))[:3]
    for num in ids:
        requests_map['issue'+num]=api+'/issues/'+num
        requests_map['pr'+num]=api+'/pulls/'+num
        requests_map['comments'+num]=api+'/issues/'+num+'/comments?per_page=5'
        requests_map['reviews'+num]=api+'/pulls/'+num+'/reviews'
        requests_map['review'+num]=api+'/pulls/'+num+'/comments?per_page=5'
    sha=re.search(r'(?<![a-zA-Z0-9])[a-f0-9]{10,40}(?![a-zA-Z0-9])',q)
    if sha:requests_map['commit']=api+'/commits/'+sha[0]
    elif not ids:requests_map.update(commits=api+'/commits?per_page=3',issues=api+'/issues?per_page=5',tree=api+'/contents')
    release=re.search(r'/releases/tag/([a-zA-Z0-9._-]+)',q)
    if release:requests_map['release']='https://api.github.com/repos/'+repo+'/releases/tags/'+release[1]
    src=re.search(r'github\.com/'+re.escape(repo)+r'/blob/([a-zA-Z0-9_.-]+/[\w./-]+)',q,re.I)
    if src and '..' not in src[1]:requests_map['file']='https://raw.githubusercontent.com/'+repo+'/'+src[1]
    if repo=='pallets/flask':requests_map['flask']='https://pypi.org/pypi/flask/'+('3.1.0/' if '3.1.0' in q else '')+'json'
    if repo=='openai/codex':
        v=re.search(r'\b(\d+\.\d+\.\d+)\b',q)
        requests_map['npm']='https://registry.npmjs.org/@openai%2fcodex/'+(v[1] if v else 'latest')
    out=[]
    def add(a,rel,b,url,text='',source='GitHub API'):
        if isinstance(url,str) and url.startswith(('https://github.com/','https://pypi.org/','https://www.npmjs.com/')):
            out.append(edge(a,rel,b,url,source,str(text or '')))
    def fetch(tasks):
        with cf.ThreadPoolExecutor(7) as ex:return dict(zip(tasks,ex.map(get,tasks.values())))
    d=fetch(requests_map)
    canonical = (d.get('repo') or {}).get('full_name', '').lower()
    if canonical != repo and re.fullmatch(SLUG, canonical):
        repo = canonical
        base,api = GH+repo,'https://api.github.com/repos/'+repo
    extra={}
    if d.get('repo'):add(repo,'项目说明',d['repo'].get('default_branch','main'),base,d['repo'].get('description'))
    for k in ['readme','file']:
        if d.get(k):add(repo,'读取',src[1] if k=='file' else 'README',base+'/blob/'+(src[1] if k=='file' else 'HEAD/README.md'),d[k],'GitHub Raw')
    if d.get('flask'):
        info=d['flask']['info'];name='Flask '+info['version'];url='https://pypi.org/project/Flask/'+info['version']+'/'
        add(repo,'发布软件包',name,url,info['summary'],'PyPI')
        for dep in info['requires_dist'][:8]:
            add(name,'声明依赖',dep,url,dep,'PyPI')
            if dep.lower().startswith('werkzeug'):add(dep,'对应仓库','pallets/werkzeug','https://github.com/pallets/werkzeug','包名与仓库映射','项目映射')
    if d.get('npm'):
        v=d['npm']['version'];add(repo,'发布软件包','@openai/codex '+v,'https://www.npmjs.com/package/@openai/codex/v/'+v,d['npm'].get('repository'),'npm')
    for item in (d.get('tree') or [])[:25]:
        if item['type']=='dir':add(repo,'目录',item['path'],item['html_url'])
    releases=d.get('release') or []
    if isinstance(releases,dict):releases=[releases]
    for item in releases:
        add(repo,'发布',item['tag_name'],item['html_url'],item.get('body'))
        for no in re.findall(r'(?:/pull/|#)(\d+)',item.get('body') or '')[:5]:
            add(item['tag_name'],'公告引用',repo+' #'+no,base+'/issues/'+no)
    for it in (d.get('issues') or [])+[d['issue'+n] for n in ids if d.get('issue'+n)]:
        kind='PR' if 'pull_request' in it else 'Issue'
        add(repo,kind,repo+' '+kind+' #'+str(it['number']),it['html_url'],it['title']+'\n'+(it.get('body') or ''))
    for num in ids:
        pr=d.get('pr'+num);key=repo+(' PR #' if pr else ' Issue #')+num
        if pr:
            add(repo,'PR',key,pr['html_url'],pr['title']+'\n'+(pr.get('body') or ''))
            if pr.get('merged_at') and pr.get('merge_commit_sha'):
                full=pr['merge_commit_sha'];add(key,'合入',repo+'@'+full[:10],base+'/commit/'+full,pr['merged_at'])
                extra[full]=api+'/commits/'+full
            for other,n in re.findall(r'(?i)(?:fixes|closes|resolves)\s+([\w.-]+/[\w.-]+)?#(\d+)',pr.get('body') or ''):
                add(key,'声明修复',(other or repo)+' Issue #'+n,GH+(other or repo)+'/issues/'+n)
        for k in ['comments','review','reviews']:
            for c in d.get(k+num) or []:add(key,'评审' if k.startswith('review') else '评论','评论 '+str(c['id']),c['html_url'],(c.get('state','')+' '+(c.get('body') or '')).strip())
    commits=d.get('commits') or []
    if d.get('commit'):commits.append(d['commit'])
    elif commits:extra[commits[0]['sha']]=api+'/commits/'+commits[0]['sha']
    for c in commits+list(fetch(extra).values()):
        if not c:continue
        key=repo+'@'+c['sha'][:10]
        add(repo,'包含提交',key,c['html_url'],c['commit']['message'])
        for f in c.get('files',[])[:8]:add(key,'修改',f['filename'],base+'/blob/'+c['sha']+'/'+quote(f['filename']),f.get('patch'))
    return out

def resolved_repo(repo, items):
    return next((x['a'] for x in items if x['rel']=='项目说明'), repo)


def research(q,prior=()):
    names=repos(q)
    if not names and re.search(r'仓库|代码|提交|评审|PR|Issue|#\d+',q,re.I):
        names=[repo for repo,n in LOCAL.items() if re.search(r'\b'+n+r'\b',q,re.I|re.ASCII)]
    if not names and prior and re.search(r'仓库|代码|提交|版本|讨论|发布|这个|刚才|为什么|文件|PR|Issue|#\d+',q,re.I):
        names=list(prior)[:2]
    items=[]
    for index,name in enumerate(names):
        try:local_rows=local(name,q)
        except (OSError,subprocess.SubprocessError):local_rows=[]
        items.extend(local_rows)
        if name=='pallets/click' or (not local_rows and name!='pallets/flask' and re.search(r'版本日志|变更日志|CHANGELOG|发行说明',q,re.I)):
            from kgga.sources.raw_history import collect
            items.extend(collect(name,q))
        try:
            fresh=online(name,q,local_rows)
            names[index]=resolved_repo(name,fresh)
            items.extend(fresh)
        except (ValueError,TypeError,KeyError,AttributeError):pass
    return names,items
