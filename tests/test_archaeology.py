import unittest,tempfile
from pathlib import Path
from unittest.mock import patch
from kgga import live
from kgga.sources import archaeology as a

class Cases(unittest.TestCase):
 def test_isolation(self):
  with tempfile.TemporaryDirectory() as tmp,patch.object(live,'folder',Path(tmp)):
   for sid in ['one','two']:
    live.begin(sid,'小鹿 P-83 等签字')
    live.begin(sid,'馆方撤回了 P-83。')
    with patch.object(live,'research',return_value=(['sample/demo'],[a.edge('sample/demo','提交','xyz','https://github.com/sample/demo','test')])):
     live.retrieve(sid,'sample/demo',2)
   live.clear_session('one')
   self.assertFalse(live.snapshot('one')['rows'])
   self.assertEqual(len(live.snapshot('two')['rows']),2)
   self.assertTrue(live.snapshot('two')['rows'][1]['sources'])
   self.assertEqual(live.begin('one','重新开始')[0],1)
 def test_api(self):
  def fixture(url):
   base='https://github.com/a/b'
   if '/releases?' in url:return [{'tag_name':'v1','html_url':base+'/releases/tag/v1','body':'PR #12'}]
   if url.endswith('/pulls/12'):return dict(title='Example',body='Fixes #6',html_url=base+'/pull/12',merged_at='2025',merge_commit_sha='abc123')
   if '/pulls/12/comments?' in url:return [dict(id=11,body='reason',html_url=base+'/pull/12#discussion_r11')]
   if url.endswith('/commits/abc123'):return dict(sha='abc123',commit={'message':'test'},html_url=base+'/commit/abc123',files=[{'filename':'demo.py','patch':'change'}])
  with patch.object(a,'get',side_effect=fixture):
   names,links=a.research('看 https://github.com/a/b/pull/12')
   self.assertEqual(names,['a/b'])
   self.assertTrue({'修改','合入','发布','评审','声明修复'}<={x['rel'] for x in links})
 def test_path_is_not_repo(self):
  self.assertEqual(a.repos('pallets/click src/click/testing.py tests/test_testing.py'),['pallets/click'])
if __name__=='__main__':unittest.main()
