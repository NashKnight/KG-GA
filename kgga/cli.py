"""Terminal interface to the same graph memory and GA runner as kgga.live."""
import argparse
import contextlib
import io
import json
import re

HELP = '/graph [实体] 查看关联原话  /history 查看问答  /sources 查看仓库证据  /clear 清空本会话  /use 名称 切换会话  /exit 退出'


def replay():
    from benchmark.apps import OUTPUT
    trials = json.loads(OUTPUT.read_text())['rows']
    for i, row in enumerate(trials['graph']):
        print(i+1, row['q'])
        for mode, answers in trials.items():
            print(mode, answers[i]['a'] or '未交付')


def session(name):
    if not re.fullmatch(r'[\w-]{1,48}', name):
        raise ValueError('会话名限 1–48 个汉字、字母、数字、下划线或连字符')
    return 'cli-' + name


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--session', default='demo')
    parser.add_argument('--replay', action='store_true', help='离线回看 GitHub 考古对话')
    args = parser.parse_args()
    if args.replay:
        return replay()
    from kgga import live
    try:
        sid = session(args.session)
    except ValueError as err:
        parser.error(str(err))
    print('KG-GA · 终端会话', sid[4:], '｜ 消息将发送给当前 GA 配置的模型')
    print(HELP)
    while True:
        q = input('\n你 > ').strip()
        if not q:
            continue
        cmd, _, arg = q.partition(' ')
        if cmd in ('/exit','/quit'):
            break
        if cmd == '/clear':
            if input('删除本会话的问答、记忆与仓库证据？输入 YES 确认 > ').strip()=='YES':
                live.clear_session(sid)
                print('当前会话已清空。')
            continue
        if cmd == '/sources':
            last=next((r for r in reversed(live.snapshot(sid)['rows']) if r['repos']),None)
            if not last or not last['sources']:print('暂无可用仓库证据。')
            else:
                for j,x in enumerate(last['sources'],1):
                    print(j,x['a'],x['rel'],x['b'],x.get('source','公开快照'),x['url'])
            continue
        if cmd == '/use':
            try:
                sid = session(arg.strip())
                print('当前会话', sid[4:])
            except ValueError as err:
                print(err)
            continue
        if cmd in ('/history','/graph'):
            rows = live.snapshot(sid)['rows']
            matches = [r for r in rows if (cmd=='/history' or r['decision'] or r['keys']) and (not arg or arg.strip() in r['tags'] or arg.strip()==r['project'])]
            if not matches:
                print('没有匹配记录。')
            for row in matches:
                print(f"#{row['id']} {row['kind']} · {row['q']}")
                print('  关联', '、'.join(row['tags']) or '暂无')
                if row['prev']:
                    print('  更新自', row['prev'])
                if cmd == '/history':
                    print('  GA >', row['a'] or '无回复')
            continue
        if cmd.startswith('/'):
            print(HELP)
            continue
        if len(q) > 1800:
            print('请将消息控制在 1800 字以内。')
            continue
        job = live.begin(sid,q)
        print(f"已写入 #{job[0]} · GA 正在处理…",flush=True)
        with contextlib.redirect_stdout(io.StringIO()):
            live.generate_reply(sid,q,job)
        row = live.snapshot(sid)['rows'][-1]
        for call in row['calls']:print('  ·',call)
        print('GA >',row['a'] or '未收到回复。请检查 GA_HOME 的模型配置与网络，或用 --replay 离线演示。')
        if row['repos']:
            print('仓库证据',len(row['sources']),'条，输入 /sources 查看。')
            if not any(x.get('source','公开快照')=='GitHub API' for x in row['sources']):print('未取得 GitHub API 数据，以下仅依据可用记录。')
        print('图谱 >',row['kind'],'·','、'.join(row['tags']) or '暂无实体')
        for old in row['prev']:
            print(f"变更 > #{old} → #{row['id']}")


if __name__ == '__main__':
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print()
