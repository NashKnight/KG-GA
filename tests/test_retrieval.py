from io import BytesIO
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from requests import Response
from urllib3.response import HTTPResponse

from kgga.sources import lineage_tools, public_http
from kgga.sources.issue_numbers import numbers


def response(status, body=b'', location=None):
    result = Response()
    result.status_code = status
    result.raw = HTTPResponse(body=BytesIO(body), preload_content=False)
    if location:
        result.headers['Location'] = location
    return result


class Retrieval(unittest.TestCase):
    def test_issue_references(self):
        for topic in ['12', 12, '# 12', '＃12', '编号12', 'PR #12', 'Issue 12',
                      'https://github.com/a/b/issues/12', 'a/b/pull/12']:
            self.assertEqual(numbers(topic), ['12'], topic)
        for topic in ['12、13', '12, #13', 'Issue 12，PR 13', '查 #12 和 #13']:
            self.assertEqual(numbers(topic), ['12', '13'], topic)
        self.assertEqual(numbers('第8轮，2025年发布 v1.2.3，查 Issue 12，2024年'), ['12'])

    def test_archive_formats(self):
        for tool in (lineage_tools.raw, lineage_tools.walk):
            def lookup(ids):
                return tool(dict(repo='pallets/jinja', kind='issue', ids=ids))
            expected = lookup(['1956'])
            self.assertTrue(expected)
            for ids in [[1956], [' 1956 '], ['Issue 1956'], ['＃1956'], '#1956']:
                self.assertEqual(lookup(ids), expected)
            with self.assertRaises(ValueError):
                lookup(['invalid'])

    def test_redirects(self):
        url = 'https://api.github.com/repos/old/name'
        with TemporaryDirectory() as tmp, patch.object(public_http, 'root', Path(tmp)):
            with patch.object(public_http.requests, 'get', side_effect=[
                response(301, location='/repositories/123'),
                response(200, b'{"full_name":"new/name"}')
            ]) as get:
                self.assertEqual(public_http.get(url)['full_name'], 'new/name')
                self.assertEqual(get.call_args.args[0], 'https://api.github.com/repositories/123')
            for target in ['https://example.org/', 'http://api.github.com/', '//api.github.com:8080/']:
                with patch.object(public_http.requests, 'get', return_value=response(302, location=target)) as get:
                    self.assertIsNone(public_http.get(url))
                    get.assert_called_once()
            with patch.object(public_http.requests, 'get', side_effect=lambda *a, **kw: response(307, location=url)) as get:
                self.assertIsNone(public_http.get(url))
                self.assertEqual(get.call_count, 5)
