"""Conceptual schemas for private project memory and public repository history."""
from html import escape

BLUE, GREEN = '#2d6097', '#17664d'
X = (115, 355, 600, 840, 1085)


def diagram(name, title, caption, bands, rows, arrows):
    tip = name + '-tip'
    svg = [f'<article class="card schema-card" id="{name}"><h4>{title}</h4>'
           f'<p class="small">{caption}</p><div class="diagram">'
           f'<svg viewBox="0 0 1200 {bands[-1][0]+bands[-1][1]+10}" role="img" aria-label="{title}" style="min-width:920px;margin:0">'
           f'<defs><marker id="{tip}" markerWidth="7" markerHeight="7" refX="6" refY="3" orient="auto">'
           '<path d="M0 0L6 3L0 6Z" fill="#567c77"/></marker></defs>']
    for y, h, bg, label in bands:
        svg.append(f'<rect x="10" y="{y}" width="1180" height="{h}" rx="15" fill="{bg}"/>'
                   f'<text x="34" y="{y+30}" style="text-anchor:start;fill:#33544e;font-size:16px">{label}</text>')

    nodes = {key:(x,y,label,sub,color) for y,color,row in rows
             for x,(key,label,sub) in zip(X,row)}
    for a,b,label in arrows:
        x,y = nodes[a][:2]
        u,v = nodes[b][:2]
        dx,dy = u-x,v-y
        scale = 1/max(abs(dx)/73,abs(dy)/30)
        path = f'M{x+dx*scale:g} {y+dy*scale:g}L{u-dx*scale:g} {v-dy*scale:g}'
        tx = (x+u)/2 + (38 if not dx else 0)
        ty = (y+v)/2 + (5 if not dx else -18 if dy else -9)
        if (a,b)==('query','repo'):
            # Route the link through the gap between columns, clear of the band heading.
            path=f'M{x+73} {y} H249 Q259 {y} 259 {y+10} V{v-55} Q259 {v-45} 249 {v-45} H{u+10} Q{u} {v-45} {u} {v-35} V{v-30}'
            tx,ty=291,274
        svg.append(f'<path d="{path}" fill="none" stroke="#567c77" stroke-width="1.8" marker-end="url(#{tip})"/>'
                   f'<text x="{tx}" y="{ty}" style="font-size:14px;fill:#395c55;paint-order:stroke;stroke:white;stroke-width:4;stroke-linejoin:round">{label}</text>')
    for x,y,label,sub,color in nodes.values():
        svg.append(f'<g><rect x="{x-72}" y="{y-29}" width="144" height="58" rx="11" fill="white" stroke="{color}" stroke-width="1.4"/>'
                   f'<text x="{x}" y="{y-3}" style="font-size:16px;fill:{color}">{escape(label)}</text>'
                   f'<text x="{x}" y="{y+17}" style="font-size:12px;fill:#526560;font-weight:400">{escape(sub)}</text></g>')
    return ''.join(svg)+'</svg></div></article>'


def render():
    return diagram('knowledge-schema','项目记录与 GitHub 证据',
        '蓝色表示项目节点，绿色表示仓库节点。检索和引用关系按项目、轮次、仓库名和资料 ID 连接两类节点。',
        [(10,246,'#edf4ff','01　项目节点 · 会话内保存'),
         (282,391,'#eaf6ef','02　仓库节点 · 公开资料共享')],
        [(86,BLUE,[
            ('session','会话','独立的本地记忆'),('project','项目','会话 · 项目名'),
            ('message','用户消息','轮次 · 完整原话'),('fact','项目事实','需求 · 决定 · 撤回'),
            ('branch','设备或分支','项目名 · 分支名')]),
         (206,BLUE,[
            ('query','检索记录','项目 · 轮次'),('answer','GA 回答','轮次 · 引用编号'),
            ('cite','引用记录','轮次 · 资料 ID')]),
         (384,GREEN,[
            ('repo','GitHub 仓库','所有者 / 仓库名'),('issue','Issue','仓库 · 编号'),
            ('pr','Pull Request','仓库 · 编号'),('commit','合入提交','仓库 · 提交哈希'),
            ('file','代码文件','源码或测试路径')]),
         (504,GREEN,[
            ('tag','Git 标签','仓库 · 版本'),('comment','开发讨论','评论 ID · 链接'),
            ('review','代码评审','评审人 · 意见'),('release','发布版本','标签 · 公告'),
            ('test','回归测试','测试路径')]),
         (624,GREEN,[
            ('manifest','依赖清单','版本 · 文件路径'),('package','依赖包','包名 · 版本范围'),
            ('upstream','上游仓库','所有者 / 仓库名'),('metadata','包元数据','注册表 · 包版本')])],
        [('session','project','包含'),('project','message','包含'),('message','fact','抽取'),
         ('fact','branch','归属'),('project','query','发起检索'),('message','answer','对应'),
         ('answer','cite','记录'),('query','repo','查阅'),('cite','pr','引用'),
         ('repo','issue','收录'),('pr','issue','关联'),('pr','commit','合入'),
         ('commit','file','修改'),('repo','tag','有标签'),('issue','comment','收到评论'),
         ('pr','review','收到评审'),('release','commit','包含'),('commit','test','修改'),
         ('tag','manifest','包含'),('manifest','package','声明依赖'),
         ('package','upstream','对应'),('metadata','upstream','来自')])
