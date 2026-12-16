import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from kgga import live
from kgga.graph import repo_context as rc

class Followup(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder=patch.object(live,'folder',Path(tmp.name))
        folder.start()
        self.addCleanup(folder.stop)
        self.q='你看一下 clash for linux 的 github 仓库，他有多少 star 了'
        self.next='你看看他有多少 issue 了现在，然后有没有跟他提过 订阅链接失效的问题'

    def test_old_session(self):
        live.begin('a',self.q)
        g=live.database('a')
        live.save_sources(g.db,1,['wanhebin/clash-for-linux'],[])
        g.db.close()
        # An intervening misclassified message must not erase the repository.
        live.begin('a','你好呀')
        g=live.database('a')
        prior=rc.focus(g.db,3)
        g.db.close()
        self.assertEqual(prior['turn'],1)
        self.assertEqual(prior['query_name'],'clash-for-linux')
        repo=dict(name='clash-for-linux',full_name='example/clash-for-linux',stargazers_count=42)
        with patch.object(rc,'get',side_effect=[None,dict(items=[repo]),dict(total_count=2),dict(total_count=4),dict(items=[])]) as get:
            names,items,note=rc.lookup(self.next,prior)
            self.assertEqual(names,[repo['full_name']])
            self.assertIn('候选',note)
            self.assertEqual([x['b'] for x in items],['42','2','4'])
            self.assertTrue(all('is%3Aissue' in call.args[0] for call in get.call_args_list[2:]))
        g=live.database('b')
        self.assertIsNone(rc.focus(g.db,3))
        g.db.close()
        live.clear_session('a')
        g=live.database('a')
        self.assertIsNone(rc.focus(g.db,3))
        g.db.close()

    def test_explicit_override(self):
        with patch.object(rc,'get',return_value=None) as get:
            names,items,note=rc.lookup('example/another 多少 star',dict(names=['sample/old']))
            get.assert_called_once_with('https://api.github.com/repos/example/another')
            self.assertEqual(names,['example/another'])
            self.assertFalse(items)

    def test_single_repository_node(self):
        i,*_=live.begin('a',self.q)
        db=live.database('a').db
        self.assertEqual(db.execute('select entity from links').fetchall(),[])
        name='wnlen/clash-for-linux'
        live.save_sources(db,i,[name],[])
        with db:
            db.execute("update events set kind='登记' where id=1")
            db.executemany('insert into links values(?,1)',[(x,) for x in ['clash','for','linux','github','star','Clash for Linux']])
        db.close()
        row=live.snapshot('a')['rows'][0]
        self.assertEqual(row['tags'],[name])
        self.assertEqual(row['kind'],'提问')
        self.assertEqual(rc.semantic_tags('「星港」Flask v1.2.3',['星港','Flask','v1.2.3'],[]),['Flask','v1.2.3','星港'])
