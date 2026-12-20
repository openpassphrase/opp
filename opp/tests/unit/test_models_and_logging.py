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

import logging
import os
import shutil
import tempfile
import unittest

import mock

from opp.common import aescipher, utils
from opp.db import models


class TestCategoryExtract(unittest.TestCase):

    def setUp(self):
        self.cipher = aescipher.AESCipher("secret passphrase")
        self.category = models.Category(
            id=1, name=self.cipher.encrypt("cat"), sort_id=3)
        self.category.items = [
            models.Item(id=10, name=self.cipher.encrypt("i1"),
                        url=self.cipher.encrypt("u1"),
                        account=self.cipher.encrypt("a1"),
                        username=self.cipher.encrypt("n1"),
                        password=self.cipher.encrypt("p1"),
                        blob=self.cipher.encrypt("b1"), category_id=1),
            models.Item(id=11, name=self.cipher.encrypt("i2"),
                        url=self.cipher.encrypt(""),
                        account=self.cipher.encrypt(""),
                        username=self.cipher.encrypt(""),
                        password=self.cipher.encrypt(""),
                        blob=self.cipher.encrypt(""), category_id=1)]

    def test_extract_without_items(self):
        result = self.category.extract(self.cipher)
        self.assertEqual(result, {'id': 1, 'name': "cat", 'sort_id': 3})

    def test_extract_with_items(self):
        result = self.category.extract(self.cipher, with_items=True)
        self.assertEqual(result['name'], "cat")
        self.assertEqual([i['id'] for i in result['items']], [10, 11])
        self.assertEqual([i['name'] for i in result['items']], ["i1", "i2"])
        self.assertEqual(result['items'][0]['password'], "p1")
        # Items nested in a category must not repeat the category
        self.assertNotIn('category', result['items'][0])

    def test_extract_with_items_but_no_items(self):
        self.category.items = []
        result = self.category.extract(self.cipher, with_items=True)
        self.assertEqual(result['items'], [])


class TestGetLogger(unittest.TestCase):

    def setUp(self):
        self.test_dir = tempfile.mkdtemp(prefix='opp_')
        self.log_path = os.path.join(self.test_dir, 'test.log')
        self.name = 'opp.test.getlogger.%s' % id(self)
        self.addCleanup(shutil.rmtree, self.test_dir, True)

    def _cleanup_logger(self, logger):
        for handler in list(logger.handlers):
            handler.close()
            logger.removeHandler(handler)

    def test_attaches_file_handler_when_root_has_none(self):
        config = {'log_level': logging.WARNING,
                  'log_filename': self.log_path}
        # Under pytest the root logger already has handlers, which makes
        # getLogger() skip its own setup, so present it as unconfigured.
        with mock.patch.object(logging.root, 'handlers', []):
            logger = utils.getLogger(self.name, config)
        self.addCleanup(self._cleanup_logger, logger)

        self.assertEqual(logger.level, logging.WARNING)
        self.assertEqual(len(logger.handlers), 1)
        handler = logger.handlers[0]
        self.assertIsInstance(handler, logging.FileHandler)
        self.assertEqual(handler.baseFilename, self.log_path)

        logger.warning("hello from the test")
        handler.flush()
        with open(self.log_path) as f:
            self.assertIn("hello from the test", f.read())

    def test_leaves_logger_alone_when_root_is_configured(self):
        config = {'log_level': logging.WARNING,
                  'log_filename': self.log_path}
        with mock.patch.object(logging.root, 'handlers', [mock.Mock()]):
            logger = utils.getLogger(self.name, config)
        self.assertEqual(logger.handlers, [])
        self.assertFalse(os.path.exists(self.log_path))
