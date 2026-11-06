"""HTTP boundaries and generated SQL for the live database explorer."""
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from dashboard.auth_server import COOKIE, Server, create_session
from dashboard.database_browser import BrowserServer, RELATIONS, expression


class BrowserBoundaries(unittest.TestCase):
    def setUp(self):
        self.server = BrowserServer(('127.0.0.1', 0), 'postgresql://unused')
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.url = 'http://127.0.0.1:' + str(self.server.server_port)

    def tearDown(self):
        self.server.shutdown(); self.server.server_close(); self.thread.join()

    def status(self, path, method='GET'):
        try:
            with urlopen(Request(self.url + path, method=method)) as response:
                return response.status, response.read()
        except HTTPError as error: return error.code, error.read()

    def test_unlisted_relations_and_arbitrary_query_options_never_connect(self):
        with patch('dashboard.database_browser.psycopg.connect') as connect:
            for path in ('/table?name=pg_authid', '/weather?sql=SELECT', '/table?name=traffic_observations%3BDROP%20TABLE%20x',
                         '/table?name=traffic_observations&limit=999', '/schema?sql=SELECT', '/osm?sql=SELECT',
                         '/table?name=traffic_observations&name=pg_authid', '/table'):
                self.assertEqual(self.status(path)[0], 400, path)
            self.assertEqual(self.status('/table?name=traffic_observations','POST')[0],501)
            connect.assert_not_called()

    def test_connection_failure_does_not_expose_connection_details(self):
        with patch('dashboard.database_browser.psycopg.connect', side_effect=RuntimeError('secret-dsn')):
            status, body=self.status('/schema')
            self.assertEqual(status,503)
            self.assertEqual(json.loads(body),{'error':'database_unavailable'})
            self.assertNotIn(b'secret',body)

    def test_bounded_sensitive_and_spatial_expressions(self):
        config=expression({'name':'provider_config','type':'jsonb'}).as_string()
        self.assertIn('Cấu hình nguồn được ẩn',config)
        self.assertNotIn('to_jsonb',config)
        payload=expression({'name':'raw_payload','type':'jsonb'}).as_string()
        self.assertIn("'truncated',true",payload)
        self.assertIn('1000',payload)
        geometry=expression({'name':'geometry','type':'geometry(LineString,4326)'}).as_string()
        self.assertIn('ST_Envelope',geometry)
        self.assertIn('ST_SRID',geometry)
        self.assertEqual(len(RELATIONS),25)


class AuthenticatedBrowser(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        root=Path(self.tmp.name);(root/'index.html').write_text('dashboard')
        self.config={'username':'test','session_key':'11'*32}
        self.server=Server(('127.0.0.1',0),self.config,root,root/'snapshot.json',root)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.url='http://127.0.0.1:'+str(self.server.server_port)

    def tearDown(self):
        self.server.shutdown();self.server.server_close();self.thread.join();self.tmp.cleanup()

    def test_schema_requires_existing_login_and_proxies_fixed_path(self):
        with patch('dashboard.auth_server.urlopen') as upstream:
            for path in ('/api/database/schema','/api/database/table?name=traffic_observations','/api/osm','/api/weather'):
                with self.assertRaises(HTTPError) as error:urlopen(self.url+path)
                self.assertEqual(error.exception.code,401)
            upstream.assert_not_called()
            upstream.return_value.__enter__.return_value.read.return_value=b'{"relations":[]}'
            request=Request(self.url+'/api/database/schema',headers={'Cookie':COOKIE+'='+create_session(self.config,60)})
            with patch.dict(os.environ,{'DATABASE_BROWSER_URL':'http://dashboard_sync:8081'}):
                with urlopen(request) as response:
                    self.assertEqual(response.status,200)
                    self.assertIn('no-store',response.headers['Cache-Control'])
            upstream.assert_called_once_with('http://dashboard_sync:8081/schema',timeout=18)


if __name__=='__main__':unittest.main()
