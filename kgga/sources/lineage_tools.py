"""Issue / PR / commit / tag navigation over an offline public snapshot."""
from kgga.sources.release_graph import snapshot,base,json,re
from functools import lru_cache
from kgga.sources.issue_numbers import issue_ids
directory=base
@lru_cache(None)
def records():
    return json.loads((directory/'records.json').read_text())
def raw(args):
    kind=args['kind'];repo=args.get('repo','').lower()
    if kind in ('issue','pr'):
        ids=issue_ids(args.get('ids',[]))
        return [r if ids else (r['repo'],r['num'],r['title']) for r in records()
                if r['kind']==kind and (not repo or r['repo'].lower()==repo)
                and (not ids or str(r['num']) in ids)]
    ids={s.lstrip("#") for s in args.get("ids",[])}
    out={}
    for name,data in snapshot().items():
        if repo and name.lower()!=repo:continue
        if kind=='tags':out[name]=data['tags']
        elif kind=='commit':
            out[name]={k:{'subject':v[1],'files':v[2],'url':f'https://github.com/{name}/commit/{k}'}
                       for k,v in data['commits'].items() if any(k.startswith(s) for s in ids if len(s)>=7)}
        elif kind=='contains':
            out[name]={tag:[k for k in keys if any(k.startswith(s) for s in ids if len(s)>=7)]
                       for tag,keys in data['edges'].items()}
    return out
def walk(args):
    ids=issue_ids(args.get('ids',[]))
    repo=args.get('repo','').lower()
    result=[]
    for r in records():
        if r['kind']!='pr' or (repo and repo!=r['repo'].lower()):continue
        issues=[x for x in records() if x['repo']==r['repo'] and x['kind']=='issue' and x['num'] in r['references']]
        if ids and not any(str(x['num']) in ids for x in [r,*issues]):continue
        k=r['sha'];name=r['repo'];d=snapshot()[name]
        if k not in d['commits']:continue
        if not ids:
            result.append([name,r['num'],r['title'],[(x['num'],x['title']) for x in issues]])
        else:
            result.append(dict(pr=r,issues=issues,files=d['commits'][k][2],commit=f'https://github.com/{name}/commit/{k}',
                               tags=d['tags'],contains=[t for t,v in d['edges'].items() if k in v]))
    return result

def documents(rows):
    """Convert only the requested upstream detail records to live GA evidence."""
    for row in rows:
        pr=row['pr']
        repo,sha=pr['repo'],pr['sha']
        def doc(rel,label,url,text,**extra):
            return dict(a=repo,rel=rel,b=label,url=url,text=text,origin=repo,
                        source='GitHub 快照',**extra)
        for issue in row['issues']:
            yield doc('Issue',str(issue['num']),issue['url'],issue['title']+'\n'+issue['excerpt'])
        yield doc('PR',str(pr['num']),pr['url'],pr['title']+'\n'+pr['excerpt'],
                  sha=sha,references=pr['references'])
        flags=[f'{t} 包含该提交 = {t in row["contains"]}' for t in row['tags']]
        yield doc('提交可达性',sha,row['commit'],sha[:10]+' | '+' | '.join(flags))
        for path in row['files']:
            if not path.endswith('.py'):continue
            yield doc('修改',path,f'https://github.com/{repo}/blob/{sha}/{path}',
                      pr['title'],direct=True)|{'origin':repo+'@'+sha[:10]}
