import json,threading,unittest,tempfile
from pathlib import Path
from unittest.mock import patch
import requests
from kgga import live

class Service(unittest.TestCase):
    def test_api(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(live,'folder',Path(tmp)),live.ThreadingHTTPServer(('127.0.0.1',0),live.Api) as server:
            thread=threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            url='http://127.0.0.1:'+str(server.server_port)
            try:
                self.assertEqual(requests.get(url+'/demo.html',timeout=5).status_code,200)
                def post(**payload):
                    return requests.post(url+'/api/live',headers={'X-GA':'live'},json={'sid':'a'*32,**payload},timeout=5).json()
                live.begin('a'*32,'「样例」的分支已部署。')
                self.assertEqual(post()['rows'][0]['id'],1)
                self.assertEqual(post(action='clear')['rows'],[])
                self.assertEqual(post()['rows'],[])
            finally:
                server.shutdown()
                thread.join()
