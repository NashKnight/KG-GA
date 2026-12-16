"""Session-local repository focus and narrow public GitHub lookups."""
import json
import re
from urllib.parse import urlencode
from kgga.sources.archaeology import GH, edge, repos, SLUG
from kgga.sources.public_http import get

API='https://api.github.com/'
METRICS=re.compile(r'(?<![a-z])stars?(?![a-z])|星标|(?:多少|几个).{0,8}(?:issues?|工单)|(?:issues?|工单).{0,8}(?:多少|数量|几个)|提过.{1,24}问题',re.I)
FOLLOW=re.compile(r'issues?|github|这个库|该库|这个项目|这个仓库|它的|他的|它有|他有|上一个仓库|上面那个|刚才|提过|开了几个|关了几个|多少个|提交|合并|仓库|版本|修复|发布|源码|讨论|#\d+',re.I)


def focus(db,i):
    # Also recover pre-upgrade sessions where a failed tool call saved only the slug.
    if not db.execute("select 1 from sqlite_master where name='sources'").fetchone():
        return None
    row=db.execute('''select s.id,s.repos,e.body,s.evidence from sources s
                      join events e on e.id=s.id where s.id<? order by s.id desc limit 1''',(i,)).fetchone()
    if not row:return None
    turn,raw,body,evidence=row
    names=repos(body) or json.loads(raw)
    return dict(turn=turn,names=names,explicit=bool(repos(body)),verified=bool(json.loads(evidence)),
                query_name=public_name(body))


def public_name(q):
    # Only a short public repository name, never the complete conversation.
    match=re.search(r'([a-z0-9][a-z0-9_.-]*(?: +[a-z0-9][a-z0-9_.-]*){0,4})\s*的?\s*github\s*仓库',q,re.I)
    if not match:return ''
    if repos(q):return ''
    if not match:
        match=re.search(r'(?:github\s*(?:上(?:的)?|仓库)?|仓库名(?:是|叫)?)\s*[：:]?\s*([a-z0-9][a-z0-9_.-]{1,99})(?![a-z0-9_./-])',q,re.I)
    if match and match[1].lower() in ('issue','issues','pr','stars','star','release','releases','commit','api'):return ''
    return '-'.join(match[1].lower().split())[:100]


def lookup(q,prior):
    names=repos(q)
    slug=public_name(q) if not names else ''
    if not slug and not names:
        from kgga.graph.dual import discover
        names=discover(q)
    if not slug and not names and prior:
        names=prior['names']
    if len(names)>1:
        return [],[], '上次涉及多个仓库，请先确认要查哪一个。'
    repo=names[0] if names else ''
    candidate=False
    if repo and not re.fullmatch(SLUG,repo):return None
    info=get(API+'repos/'+repo) if repo else None
    if (not info and repo and prior and prior['names']==[repo] and not prior['explicit']
            and not prior['verified'] and prior['query_name']==repo.split('/')[1]):
        slug=repo.split('/')[1]
    if slug:
        found=get(API+'search/repositories?'+urlencode(dict(q=slug+' in:name',per_page=5,sort='stars')))
        hits=[x for x in (found or {}).get('items',[]) if x['name'].lower()==slug]
        if hits:
            info=hits[0]
            candidate=True
    if not info:
        return ([repo],[],f'无法通过 GitHub 核实 {repo}。请说明未取到数据，不要编造数量。') if repo else None
    name=info['full_name']
    base=GH+name
    note='GitHub 已返回仓库资料。'
    if prior and not prior['explicit'] and not repos(q):
        note+=' 请写出本次所查仓库的完整名称，不把候选说成用户已确认的仓库。'
    if candidate:
        note=('上次记录的 '+repo+' 未核实。' if repo else '')+'仅按名称选择同名候选，必须标明候选的完整仓库名，不能认定为原仓库。'
    rows=[edge(name,'Star',str(info['stargazers_count']),base+'/stargazers','GitHub API')]
    if re.search(r'issues?|工单|提过|开了几个|关了几个',q,re.I):
        terms=['is:open','is:closed']
        # Only send public technical keywords, never a URL or arbitrary conversation text.
        topics=('订阅链接','订阅地址','自动更新','输入法','内存泄漏','安装失败','启动失败','连接超时','鼠标捕获','折行链接','兼容性','崩溃','乱码','闪退')
        topic=next((t for t in topics if t in q),None)
        if topic:terms.append(topic+' in:title')
        for term in terms:
            params=urlencode(dict(q=f'repo:{name} is:issue '+term,per_page=10))
            data=get(API+'search/issues?'+params)
            if not data or data.get('incomplete_results'):
                note+=' 未取得完整搜索结果 '+term+'，不可推断为零。'
                continue
            if term.startswith('is:'):
                rows.append(edge(name,'未关闭 Issue' if term=='is:open' else '已关闭 Issue',
                                 str(data['total_count']),base+'/issues?'+params,'GitHub API','不含 PR'))
            else:
                for item in data['items']:
                    rows.append(edge(name,'Issue',str(item['number']),item['html_url'],'GitHub API',item['title']))
        note+=' 数量不含 PR。区分未关闭和已关闭。引用相关 Issue 的编号和链接，不要从标题推断故障根因。'
    return [name],rows,note


def question_kind(q,kind):
    if kind=='登记' and re.search(r'多少|几个|有没有|是否|怎么|为什么|哪[个些版]|能否|吗[？?。]?$',q):
        return '提问'
    return kind


def semantic_tags(q,tags,names):
    """Merge repository aliases and reject platform, metric and query words."""
    generic={'github','git','star','stars','issue','issues','pr','pull request','for',
             'repo','repository','仓库','项目','星标','工单','查询','提问','订阅链接'}
    slug=public_name(q)
    aliases={slug,slug.replace('-',' '),*slug.split('-')} if slug else set()
    for name in names:
        short=name.split('/')[-1].lower()
        aliases.update((short,short.replace('-',' ')))
        if METRICS.search(q):aliases.update(short.split('-'))
    explicit=set(re.findall(r'[「“《]([^」”》]+)[」”》]',q))
    result={n.lower():n for n in names}
    for t in tags:
        key=t.strip().lower()
        if not key or key in result:continue
        if t not in explicit:
            if key in generic or key in aliases:continue
            if re.fullmatch('[a-z]+',key) and not re.search('[A-Z]',t):continue
            if METRICS.search(q) and names and t not in q:continue
        result[key]=t
    return sorted(result.values())
