"""App development conversations, grouped into five checkpoints per app."""
from pathlib import Path
import os
from .. import WORK
ROOT=Path(__file__).parent
LIMIT=int(os.environ.get('KGGA_TOOL_BUDGET','10'))
if LIMIT not in (5,10):
    raise ValueError('KGGA_TOOL_BUDGET must be 5 or 10')
MEMORY=WORK/'independent'
CACHE=MEMORY
OUTPUT=ROOT/'results.json'
if LIMIT!=10:
    CACHE=WORK/f'independent-{LIMIT}'
    OUTPUT=ROOT/'results-5.json'
NAMES=('直播课堂','记账 App','文档站')
def instruction(limit):
    return f"""请先用开发者能直接理解的中文简短回答，提出具体回归步骤。再附 GitHub 依据，每个问题一行，同一仓库的不同改动也请分行，用竖线分隔：
仓库全名|最相关的原始 Issue 编号|对应 PR 编号|合入提交前十位|改动源码路径|同次改动的测试路径|首个包含该提交的稳定标签|该服务现用标签|是否已含该提交
标签按 Git 原名，按我给的截止日期取版本号最高的稳定版。不要把试验环境和生产混在一起，给出可点开的 GitHub 链接。查不到就写未知。最多执行 {limit} 次工具。"""
INSTRUCTION=instruction(LIMIT)
TURNS=(13,27,40,54,81)
def story(app):
    sections=(ROOT/'story.txt').read_text().strip().split('\n\n')
    assert len(sections)==3*len(TURNS)
    rows=[]
    for phase,end in enumerate(TURNS):
        lines=sections[app*len(TURNS)+phase].splitlines()
        title=lines.pop(-2)
        for q in lines:
            rows.append(dict(id=len(rows)+1,project=NAMES[app],q=q))
        assert len(rows)==end
        rows[-1].update(index=phase*3+app,title=title)
    return rows
