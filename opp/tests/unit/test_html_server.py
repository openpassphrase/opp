# Copyright 2017 OpenPassPhrase
# All Rights Reserved.
#
# Licensed under the Apache License, Version 2.0 (the "License"); you may
# not use this file except in compliance with the License. You may obtain
# a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS, WITHOUT
# WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied. See the
# License for the specific language governing permissions and limitations
# under the License.

import gzip
import os
import shutil
import tempfile
import unittest

import mock

from opp.flask import html_server


class TestHtmlServer(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.static = tempfile.mkdtemp(prefix='opp_static_')
        with open(os.path.join(cls.static, 'index.html'), 'w') as f:
            f.write("INDEX")
        with open(os.path.join(cls.static, 'plain.js'), 'w') as f:
            f.write("PLAIN")
        # A file that also has a pre-compressed variant on disk
        with open(os.path.join(cls.static, 'packed.js'), 'w') as f:
            f.write("PACKED-UNCOMPRESSED")
        with gzip.open(os.path.join(cls.static, 'packed.js.gz'), 'wb') as f:
            f.write(b"PACKED")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.static, ignore_errors=True)

    def setUp(self):
        patcher = mock.patch.object(html_server, 'CONF',
                                    {'static_folder': self.static})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.client = html_server.app.test_client()

    def test_index(self):
        resp = self.client.get('/')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data, b"INDEX")

    def test_existing_file_is_served(self):
        resp = self.client.get('/plain.js')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data, b"PLAIN")
        self.assertNotIn('Content-Encoding', resp.headers)

    def test_precompressed_file_is_served_gzipped(self):
        resp = self.client.get('/packed.js')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.headers['Content-Encoding'], "gzip")
        self.assertEqual(gzip.decompress(resp.data), b"PACKED")

    def test_unknown_path_falls_back_to_index(self):
        # Client-side routes of the single page app must serve index.html
        resp = self.client.get('/some/client/route')
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.data, b"INDEX")

    def test_path_traversal_does_not_escape_static_folder(self):
        outside = os.path.join(os.path.dirname(self.static), 'secret.txt')
        with open(outside, 'w') as f:
            f.write("SECRET")
        self.addCleanup(os.remove, outside)
        resp = self.client.get('/../secret.txt')
        self.assertNotIn(b"SECRET", resp.data)
        resp = self.client.get('/%2e%2e/secret.txt')
        self.assertNotIn(b"SECRET", resp.data)

    def test_security_headers(self):
        resp = self.client.get('/')
        self.assertEqual(resp.headers['X-Frame-Options'], "SAMEORIGIN")
        self.assertEqual(resp.headers['X-Content-Type-Options'], "nosniff")
        self.assertIn("default-src 'self'",
                      resp.headers['Content-Security-Policy'])
