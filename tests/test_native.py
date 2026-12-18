"""Run the real GA queue, dispatch and persistence with a scripted model."""
from pathlib import Path
from types import SimpleNamespace as Obj
from unittest.mock import patch
import json,tempfile,unittest
from kgga import live
from kgga.agent import native
from kgga.graph import public_graph
from kgga.sources.archaeology import edge

class Native(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home=Path(tmp.name)
        folder=patch.object(live,'folder',self.home)
        folder.start()
        self.addCleanup(folder.stop)
        self.seen=[]
        def configure(agent):
            backend=Obj(history=[])
            def chat(messages,tools):
                self.seen.append((list(backend.history),messages,{t['function']['name'] for t in tools}))
                backend.history.append(live.message('user',messages[-1]['content']))
                step=self.steps.pop(0)
                calls=[]
                if isinstance(step,tuple):
                    name,args=step
                    calls=[Obj(id='1',function=Obj(name=name,arguments=json.dumps(args)))]
                text='<summary>摘要</summary>' if calls else step
                backend.history.append(live.message('assistant',text))
                if False:yield
                return Obj(content=text,tool_calls=calls)
            agent.llmclient=Obj(backend=backend,chat=chat)
        config=patch.object(live.agentmain.GenericAgent,'load_llm_sessions',configure)
        config.start()
        self.addCleanup(config.stop)

    def send(self,q,*steps,sid='demo'):
        self.steps=list(steps)+['回答[1]']
        live.generate_reply(sid,q,live.begin(sid,q))
        row=live.snapshot(sid)['rows'][-1]
        self.assertIsNone(row['error'])
        self.assertFalse(self.steps)
        return row

    def test_gate_and_restore(self):
        q='今天天气怎么样？'
        row=self.send(q)
        self.assertFalse(row['calls'] or row['decision'] or row['tags'])
        self.assertIn('query_project',self.seen[0][2])
        self.send('/session.model=ignored',('update_working_checkpoint',dict(key_info='记住毛球')))
        self.assertEqual(self.seen[1][0][0],live.message('user',q))
        self.send('再聊聊')
        db=live.database('demo').db
        state=json.loads(db.execute('select state from ga_session').fetchone()[0])
        self.assertIn('记住毛球',state['working']['key_info'])
        for table in ('decisions','bridges','citations','subjects','project_facts'):
            self.assertFalse(db.execute('select * from '+table).fetchall())
        live.clear_session('demo')
        self.assertFalse((self.home/'demo.ga').exists())
        self.assertIsNone(db.execute('select * from ga_session').fetchone())
        db.close()

    def test_turn_schema(self):
        for offline in (True, False):
            spec = native.remember_schema(offline)['function']['parameters']['properties']['facts']['items']
            self.assertEqual('turn' in spec['properties'], offline)
            self.assertEqual('turn' in spec['required'], offline)
            self.assertEqual('withdraw_id' in spec['properties'], not offline)

    def test_live_turn_is_owned_by_session(self):
        for _ in range(7):
            live.begin('demo', '历史消息')
        fact = dict(project='秋叶', kind='计划')
        row = self.send('周日开会，周一送审', ('remember_project', dict(facts=[
            dict(fact, turn=2, quote='周日开会'),
            dict(fact, quote='周一送审'),
            dict(fact, turn=3, quote='历史消息'),
        ])))
        self.assertEqual(row['id'], 8)
        self.assertEqual([x['quote'] for x in row['facts']], ['周日开会', '周一送审'])
        self.assertFalse(any(r['facts'] for r in live.snapshot('demo')['rows'][:-1]))

    def test_renamed_repository(self):
        def fetch(url):
            if url.endswith('/repos/old/name'):
                return dict(full_name='New/Name')
            if url.endswith('/issues/12'):
                return dict(number=12, title='example', html_url='https://github.com/New/Name/issues/12')
        with patch('kgga.sources.archaeology.get', side_effect=fetch):
            row = self.send('查编号12', ('refresh_repository', dict(
                repo='https://github.com/old/name', topic='编号12', mode='issues')))
        self.assertEqual(row['repos'], ['new/name'])
        self.assertEqual(row['sources'][0]['b'], 'issues/12')
        row = self.send('复查', ('query_repository', dict(repos=['new/name'], topic=12)))
        self.assertEqual(row['sources'][0]['b'], 'issues/12')

    def test_project_only(self):
        def fact(k,s,i):
            return dict(project='秋叶',turn=i,kind=k,quote=s)
        row=self.send('秋叶预算两千，计划周日开会。',('remember_project',dict(facts=[
            fact('约束','预算两千',1),fact('计划','计划周日开会',1),fact('生效','已经开会',1)])))
        self.assertEqual(len(row['facts']),2)
        row=self.send('秋叶取消周日会议',('query_project',dict(project='秋叶')),
                      ('remember_project',dict(facts=[dict(fact('撤回','取消周日会议',2),withdraw_id=2)])))
        self.assertEqual(row['refs'],[1])
        self.assertEqual(row['prev'],[1])
        facts=live.snapshot('demo')['rows'][0]['facts']
        self.assertEqual([f['retired_by'] for f in facts],[None,2])
        self.assertFalse((self.home/'public-graph.sqlite').exists())
        self.assertFalse(self.send('秋叶怎么定的？',('query_project',dict(project='秋叶')),sid='other')['refs'])

    def test_timeline(self):
        for i,(p,q) in enumerate([('西湖','西湖计划送审'),('南山','南山仍待确认'),('西湖','西湖撤回')],1):
            self.send(q,('remember_project',dict(facts=[dict(project=p,turn=i,kind='计划',quote=q)])))
        def recall(**params):
            return self.send('查当时的安排',('query_timeline',params))['refs']
        self.assertEqual(recall(projects=['西湖'],through=2),[1])
        self.assertEqual(recall(after=1,through=3),[2,3])
        self.assertEqual(recall(after=3),[])
        self.assertEqual(recall(offset=1),[2,3])
        self.assertEqual(recall(projects=['不存在']),[])

    def test_repository(self):
        repo='sample/engine'
        q='飞鸟的设备叫月桂，计划升级。'
        self.send(q,('remember_project',dict(facts=[dict(project='飞鸟',turn=1,kind='计划',quote=q,subjects=['月桂','不存在'])])))
        with patch.object(public_graph,'online',return_value=[edge(repo,'Issue','Issue #12','https://github.com/'+repo+'/issues/12','GitHub API','first')]) as api:
            self.send('查仓库',('query_repository',dict(repos=[repo])))
            api.assert_not_called()
            self.send('更新',('refresh_repository',dict(repo=repo,project='飞鸟',mode='history',topic='#12')))
            row=self.send('复查',('query_repository',dict(project='飞鸟',topic='#12')))
            api.assert_called_once()
        self.assertEqual(row['repos'],[repo])
        self.assertEqual(row['cited'],row['keys'])
        row=self.send('飞鸟的月桂取消升级。',('remember_project',dict(facts=[
            dict(project='飞鸟',turn=5,kind='撤回',quote='月桂取消升级',subjects=['月桂'])])))
        self.assertEqual(row['visual']['branches'],['月桂'])
        self.assertEqual(row['prev'],[1])
        live.clear_session('demo')
        self.assertIn(repo,public_graph.load(self.home).by_repo)

    def test_workspace(self):
        self.send('测试',('file_write',dict(path='../memory/global_mem.txt',content='独立记忆')),
                  ('file_write',dict(path='../memory/global_mem.txt',content='{{file:other:1:2}}')),
                  ('file_write',dict(path='../../outside.txt',content='x')),
                  ('code_run',dict(script='')))
        self.assertEqual((self.home/'demo.ga/memory/global_mem.txt').read_text(),'独立记忆')
        self.assertFalse((self.home/'outside.txt').exists())
        self.assertNotIn('code_run',self.seen[0][2])

    def test_native_control(self):
        db=live.database('control').db
        self.addCleanup(db.close)
        self.steps=[('file_read',dict(path='../memory/archive.txt')), '完成']
        h=native.run(live.agentmain.GenericAgent(),db,1,self.home,self.home/'control.ga','整理',False,True)
        self.assertEqual(h.calls,['file_read'])
        self.assertEqual(self.seen[0][2],{'file_read','file_write','file_patch','update_working_checkpoint','start_long_term_update'})
        self.assertNotIn('query_project',self.seen[0][1][0]['content'])
        self.steps=['完成']
        native.run(live.agentmain.GenericAgent(),db,1,self.home,self.home/'graph.ga','整理',True,True)
        self.assertEqual(self.seen[-1][2]-self.seen[0][2],{'query_project','remember_project','query_repository','query_timeline'})
        self.assertIn('query_project',self.seen[-1][1][0]['content'])

    def test_separate_project_and_public_history(self):
        q='春游项目预算三千'
        self.send(q,('remember_project',dict(facts=[dict(project='春游',turn=1,kind='约束',quote=q)])))
        self.send('查 Click',('query_repository',dict(repos=['pallets/click'])))
        db=live.database('demo').db
        self.addCleanup(db.close)
        self.assertFalse(db.execute('select * from bridges').fetchall())
        self.send('春游需要这个工具',('query_repository',dict(project='春游',repos=['pallets/click'])))
        self.assertTrue(db.execute("select * from bridges where project='春游' and turn=3").fetchall())
        self.assertTrue(db.execute("select * from citations where project='春游' and turn=3").fetchall())

    def test_upstream_project_bridge(self):
        row=self.send('直播课堂异步流关闭',('walk_history',dict(project='直播课堂',repo='pallets/jinja',ids=['1960'])))
        self.assertIn('pallets/jinja',row['repos'])
        self.assertTrue(any(x['b']=='1956' for x in row['sources']))
        self.assertTrue(any(x['b']=='tests/test_async.py' for x in row['sources']))
        db=live.database('demo').db
        self.addCleanup(db.close)
        self.assertTrue(db.execute("select 1 from bridges where project='直播课堂' and repo='pallets/jinja'").fetchone())
        self.assertTrue(any(e[1]=='包含' and '3.1.5' in e[0] for e in live.snapshot('demo')['edges']))
        self.assertFalse(live.snapshot('another')['edges'])

    def test_shared_read_budget(self):
        db=live.database('limited').db
        self.addCleanup(db.close)
        for graph in (False,True):
            agent=live.agentmain.GenericAgent()
            agent.read_budget=4
            self.steps=[('file_read',dict(path='../memory/archive.txt')) for _ in range(4)]
            if graph:
                self.steps[1]=('query_project',{})
                self.steps[3]=('query_repository',{})
            self.steps.extend([('file_read',dict(path='../memory/archive.txt')),'完成'])
            h=native.run(agent,db,1,self.home,self.home/str(graph),'整理',graph,True)
            self.assertEqual((h.reads,h.denied),(4,1))
