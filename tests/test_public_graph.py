from pathlib import Path
from tempfile import TemporaryDirectory
import json,unittest
from unittest.mock import patch
from kgga.graph import dual, public_graph as pg, timeline
from kgga import live
from kgga.sources.archaeology import edge

REPO='sample/engine'
def item(kind,label,path,text=''):
    return edge(REPO,kind,label,'https://github.com/'+REPO+path,'GitHub API',text)

class DynamicGraph(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder=Path(tmp.name)
        folder=patch.object(live,'folder',self.folder)
        folder.start()
        self.addCleanup(folder.stop)
        self.db=live.database('one').db
        self.addCleanup(self.db.close)
        self.data=[item('项目说明','main',''),item('Issue','Issue #12','/issues/12','first')]

    def test_public_reuse_refresh_and_failure(self):
        def query(q):
            h,_,keys,notes=pg.context(self.folder,self.db,'项目',1,REPO+' '+q,'')
            return [h.docs[k] for k in keys],notes
        with patch.object(pg,'online',return_value=self.data) as get:
            docs,_=query('Issue #12')
            self.assertEqual(docs[0]['text'],'first')
            query('再查 #12')
            self.assertEqual(get.call_count,1)
            get.return_value=[item('Issue','Issue #12','/issues/12','reopened')]
            self.assertEqual(query('刷新 #12')[0][0]['text'],'reopened')
            get.return_value=[item('PR','PR #20','/pull/20','Fixes #12')]
            self.assertEqual(query('#20')[0][0]['rel'],'PR')
            self.assertTrue(any(r=='声明修复' for a,r,b,k in pg.load(self.folder).edges))
            get.return_value=[]
            docs,notes=query('最新 Issue #12')
            self.assertIn('无法确认',notes[0])
            self.assertEqual(docs[0]['text'],'reopened')
        self.assertNotIn(REPO,dual.history().by_repo)
        self.assertEqual(len(pg.load(self.folder).by_repo[REPO]),3)

    def test_name_search(self):
        with patch.object(pg,'search',return_value=[REPO]),patch.object(pg,'online',return_value=self.data):
            h,_,keys,notes=pg.context(self.folder,self.db,'engine',1,'帮忙查 engine 的 GitHub 仓库','')
            self.assertIn('候选',notes[0])
            self.assertEqual(h.docs[keys[0]]['a'],REPO)

    def test_no_private_or_local_content(self):
        self.assertFalse(pg.ingest(self.folder,[REPO],[
            dict(self.data[0],source='本地 Git'),dict(self.data[1],url='https://github.com/other/a/issues/12')]))
        self.assertNotIn(REPO,pg.load(self.folder).by_repo)

    def test_branch_scope(self):
        def row(i,p,q,kind):
            return dict(id=i,project=p,q=q,decision=q,kind=kind)
        seq=[row(12,'甲','设备叫紫罗兰，计划升级','计划'),
             row(17,'乙','设备叫紫罗兰，计划升级','计划'),
             row(26,'甲','紫罗兰撤回升级','撤回')]
        self.assertEqual(timeline.annotate(seq)[-1]['visual']['retires'],[12])
        self.assertEqual(seq[0]['visual']['branches'],['紫罗兰'])

    def test_topic_miss(self):
        pg.ingest(self.folder,[REPO],self.data)
        hit=dict(number=87,title="测试崩溃",html_url='https://github.com/sample/engine/issues/87')
        with patch.object(pg,'get',return_value={'items':[hit]}) as search,patch.object(pg,'online',return_value=self.data):
            h,_,keys,_=pg.context(self.folder,self.db,'甲',1,REPO+' 有人反馈过崩溃的 Issue 吗？','')
            self.assertEqual(h.docs[keys[0]]['b'],'issues/87')
            search.assert_called_once()
        self.assertIn('issues/87',[d['b'] for d in pg.load(self.folder).docs.values()])

    def test_forgotten_decision_status(self):
        for i,phrase,kind in [(1,'设备叫岚山，计划升级','计划'),(2,'岚山撤回升级','撤回')]:
            dual.store(self.db,'甲',i,phrase,kind,phrase,[])
        for i in range(3,23):
            dual.store(self.db,'甲',i,'计划讨论','计划','计划讨论',[])
        facts=timeline.recall(self.db,'甲',23,'岚山怎么定的？',[])
        self.assertEqual(facts[0][-1],'已撤回')
        self.assertEqual([r[0] for r in facts],[1,2])
