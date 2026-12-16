"""Build project relations incrementally, using only facts available at each turn."""
from collections import defaultdict
import re

NAME=r'[一-龥A-Za-z0-9_.-]{1,24}?'
END=r'(?=[，。；、,;\s]|$|分支|跑在|用的是|负责|部署在)'
DECLARATIONS=[
    rf'(?:流水线|分支|机器|设备|节点|环境|服务|实例|主机)(?:名)?叫[“「]?({NAME})[”」]?{END}',
    rf'(?:跑的是|跑在|运行的是|切换到|使用的是)({NAME})(?:分支|上[，。]|设备)',
    rf'(?:管的|一台叫|一条叫|一台名叫)({NAME})(?:是台|也是|是|的|，)',
    rf'(?:^|[，。]|的)([A-Za-z0-9_.-]+)(?:分支|流水线|设备)',
]
CANCEL=re.compile(r'撤回|撤销|取消|撤掉|作废|不追|不用换|回退|回滚|不再升级')
PENDING=re.compile(r'打算|计划|申请|准备|沙箱|试验|试用|调研|等签字|拟定')


def annotate(rows):
    known=defaultdict(set)
    pending=defaultdict(list)
    for row in rows:
        p=row.get('project')
        phrase=row.get('decision')
        if not p or not phrase:continue
        q=row['q']
        names=known[p]
        for pattern in DECLARATIONS:
            names.update(re.findall(pattern,q))
        for m in re.finditer(re.escape(p)+r'(?:这边|管)?的('+NAME+r')(?=跑的是|是台|也是台|也是 |负责|运行的是)',q):
            names.add(m[1])
        # A suggested branch must actually occur in this user's message.
        for name in row.get('subjects',[]):
            if isinstance(name,str) and 0<len(name)<=24 and name in q and name!=p:names.add(name)
        names.discard(p)
        # Keep the subject of the decision, excluding comparison targets in later clauses.
        primary=re.split(r'(?:跟|和).{1,24}(?:一样|相同|一致|同一个)',q)[0]
        relevant=primary if any(n in primary for n in names) else q
        mentions=sorted((n for n in names if n in relevant),key=lambda n:(relevant.index(n),-len(n)))
        branches=[n for n in mentions if not any(n!=m and n in m for m in mentions)] or ['项目']
        clauses=[part.strip() for part in re.split('[，。；！,;]',phrase) if part.strip()]
        label=next((part for part in clauses if PENDING.search(part) or CANCEL.search(part)
                    or re.search('必须|不能|不许|要求|批准|已部署|已发布|已交付|决定',part)),phrase)
        for prefix in [p,*branches]:
            label=re.sub('^'+re.escape(prefix)+r'(?:这边|管)?的?','',label)
        label=label.lstrip(' ，、。') or phrase
        retired=set()
        cancel=row['kind'] in ('撤回','回滚') or CANCEL.search(phrase)
        if cancel and branches==['项目'] and re.search('刚才|之前|那份|这份|上次',phrase):
            candidates={j:b for (proj,b),plans in pending.items() if proj==p for j,_ in plans}
            if len(candidates)==1:branches=list(candidates.values())
        for b in branches:
            plans=pending[p,b]
            if cancel:
                # Ambiguous cancellations stay unlinked rather than invalidating an unrelated plan.
                matches=[j for j,text in plans if any(w in text and w in phrase for w in
                         ('升级','安装','调研','试验','发布','切换','迁移','最新','部署','临时包'))]
                if len(matches)==1 or len(plans)==1:
                    retired.add(matches[0] if matches else plans[0][0])
            elif row['kind']=='计划' or (row['kind']=='约束' and PENDING.search(phrase)):
                plans.append((row['id'],phrase))
            elif row['kind']=='生效':
                plans.clear()
        if retired:
            for (project,_),plans in pending.items():
                if project==p:plans[:]=[v for v in plans if v[0] not in retired]
        row['visual']=dict(branches=branches,label=label[:11],retires=sorted(retired))
    return rows


def relations(db,before=None):
    rows=[dict(project=p,id=i,q=q,kind=k,decision=phrase) for p,i,q,k,phrase in
          db.execute('select project,turn,body,kind,phrase from decisions where turn<? order by turn',(before or 2**62,))]
    if not rows:return {}
    subjects=defaultdict(list)
    for i,name in db.execute('select turn,name from subjects'):subjects[i].append(name)
    for r in rows:r['subjects']=subjects[r['id']]
    return {r['id']:r['visual'] for r in annotate(rows)}

def recall(db,project,before,q,base,limit=14):
    """Prefer matching device/branch facts and carry withdrawal status across pruning."""
    visual=relations(db,before)
    retired={j for v in visual.values() for j in v['retires']}
    rows=list(db.execute('select turn,kind,body from decisions where project=? and turn<? order by turn',
                         (project,before)))
    branches={b for i,_,_ in rows for b in visual[i]['branches'] if b!='项目' and b in q}
    related=[r for r in rows if branches.intersection(visual[r[0]]['branches'])]
    preferred=related[-limit:]+list(reversed(base))
    ids=list(dict.fromkeys(r[0] for r in preferred))[:limit]
    return [list(r)+['已撤回' if r[0] in retired else '历史记录'] for r in rows if r[0] in ids]
