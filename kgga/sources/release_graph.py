"""Frozen Git history and general file co-change aggregation over tagged commits."""
from pathlib import Path
from functools import lru_cache
from collections import defaultdict
import json,subprocess,re
base=Path(__file__).resolve().parents[2]/'data'
repos=['pallets/jinja','pallets/markupsafe','Python-Markdown/markdown','python-babel/babel']
start='2021-06-30'
def git(path,*args):
    return subprocess.check_output(['git','-C',str(path),*args],text=True,errors='replace').strip()
def collect(folder):
    obj={}
    for repo in repos:
        path=folder/repo.split('/')[-1]
        tags={}
        for name in git(path,'tag').splitlines():
            if not re.fullmatch(r'v?\d+\.\d+(\.\d+)?',name):continue
            date=git(path,'log','-1','--format=%cs',name)
            if date<='2025-06-30':tags[name]=date
        anchor=latest(tags,start)
        tags={k:v for k,v in tags.items() if v>start or k==anchor}
        commits={}
        edges={}
        for tag in tags:
            raw=git(path,'log','--no-merges','--no-renames','--name-only','--format=@@%H %ct %s',anchor+'..'+tag)
            edges[tag]=[]
            for chunk in raw.split('@@')[1:]:
                head,*files=chunk.strip().splitlines()
                sha,ts,subject=head.split(' ',2)
                commits[sha]=[int(ts),subject,[x for x in files if x]]
                edges[tag].append(sha)
        print(repo,anchor,len(commits),len(tags))
        obj[repo]=dict(tags=tags,commits=commits,edges=edges)
    (base/'git.json').write_text(json.dumps(obj,ensure_ascii=False,separators=(',',':')))

def latest(tags,date):
    return max((k for k in tags if tags[k]<=date),key=lambda k:tuple(map(int,k.lstrip('v').split('.'))))

@lru_cache(maxsize=1)
def snapshot():return json.loads((base/'git.json').read_text())

@lru_cache(maxsize=256)
def interval(repo,since,through):
    r=snapshot()[repo]
    prev,tag=[latest(r['tags'],d) for d in (since,through)]
    ids=set(r['edges'][tag])-set(r['edges'][prev])
    return prev,tag,sorted(ids,key=lambda k:(-r['commits'][k][0],k))

def lookup(paths,since,through,prefix='',suffix='',aggregate=False):
    results={}
    for path in paths[:32]:
        candidates=[]
        for repo,r in snapshot().items():
            a,b,ids=interval(repo,since,through)
            for k in ids:
                ts,title,files=r['commits'][k]
                if path in files:
                    candidates.append((repo,k,ts,title,[f for f in files if f!=path and f.startswith(prefix) and f.endswith(suffix)]))
        if not candidates:
            results[path]='此区间无记录，请核对路径和日期。'
            continue
        repo=candidates[0][0]
        a,b,_=interval(repo,since,through)
        record=dict(repo=repo,base=a,tag=b,count=len(candidates))
        if aggregate:
            neighbors=defaultdict(list)
            for _,k,_,_,files in candidates:
                for f in files:neighbors[f].append(k)
            record['有相邻文件的提交数']=sum(bool(x[-1]) for x in candidates)
            record['不同相邻文件数']=len(neighbors)
            record['关联多个相邻文件的提交数']=sum(len(x[-1])>1 for x in candidates)
            record['无相邻文件的提交数']=sum(not x[-1] for x in candidates)
            record['共同变更文件、次数、最近提交']=[[f,len(v),v[0][:10]] for f,v in sorted(neighbors.items(),key=lambda t:(-len(t[1]),t[0]))[:15]]
        else:
            record['提交及共同变更文件（新到旧）']=[[k[:10],files] for _,k,_,_,files in candidates]
        results[path]=record
    if not aggregate and len(json.dumps(results))>15000:
        # Lossless path dictionary keeps repeated Git filenames from crowding out evidence.
        ids={}
        for rec in results.values():
            if isinstance(rec,dict):
                for _,files in rec['提交及共同变更文件（新到旧）']:
                    files[:]=[ids.setdefault(f,len(ids)+1) for f in files]
        return {'文件编号':{v:k for k,v in ids.items()},'结果':results}
    return results

if __name__=='__main__':
    import sys
    collect(Path(sys.argv[1]))

@lru_cache(maxsize=48)
def adjacency(repo,since,through):
    """Project the commit-file bipartite graph onto paths, keeping newest evidence."""
    _,_,ids=interval(repo,since,through)
    result=defaultdict(dict)
    for k in ids:
        paths=snapshot()[repo]['commits'][k][2]
        for a in paths:
            for b in paths:
                if b!=a:result[a].setdefault(b,k[:10])
    return dict(result)

def neighbors(paths,since,through,prefix='',suffix='',repo='',shared=False):
    result={}
    for owner in snapshot():
        if repo and repo.lower()!=owner.lower():continue
        network=adjacency(owner,since,through)
        _,tag,_=interval(owner,since,through)
        for a in paths[:128]:
            if a not in network:continue
            links={key:sha for key,sha in network[a].items() if key.startswith(prefix) and key.endswith(suffix)}
            record=dict(tag=tag)
            if shared:
                candidates=defaultdict(list)
                for b in sorted(links):
                    for c in network[b]:
                        if c!=a and c.startswith(a.split('/')[0]+'/') and c.endswith(suffix):
                            candidates[c].append(b)
                ranked=sorted(candidates.items(),key=lambda pair:(-len(pair[1]),pair[0]))
                record['同目录树内二跳邻居总数']=len(ranked)
                record['邻居、交集大小、首个中间文件、两条边最新提交']=[
                    [c,len(join),join[0],links[join[0]],network[c][join[0]]] for c,join in ranked[:5]]
            else:
                record['同改文件及最近提交']=links
            result.setdefault(owner,{})[a]=record
    return result or '未匹配，请检查路径、日期与仓库。'
