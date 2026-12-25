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

import os
import shutil
import tempfile
import unittest

from opp.common import opp_config
from opp.db import api, models
from opp.common import utils


class TestScopedSession(unittest.TestCase):

    def setUp(self):
        self.test_dir = tempfile.mkdtemp(prefix='opp_')
        self.addCleanup(shutil.rmtree, self.test_dir, True)

    def _conf(self, db_connect):
        path = os.path.join(self.test_dir, 'opp.cfg')
        with open(path, 'w') as f:
            f.write("[DEFAULT]\ndb_connect = %s" % db_connect)
        return opp_config.OppConfig(path)

    def test_unknown_database_dialect_exits_with_error(self):
        conf = self._conf("nosuchdialect://host/db")
        with self.assertRaises(SystemExit) as ctx:
            api.get_scoped_session(conf)
        self.assertIn("nosuchdialect", str(ctx.exception))

    def test_valid_connection_gives_session(self):
        conf = self._conf("sqlite:///%s" % os.path.join(self.test_dir, 'a.db'))
        session = api.get_scoped_session(conf)
        self.addCleanup(session.remove)
        self.assertIsNotNone(session)


class TestNoneArguments(unittest.TestCase):
    """The query helpers tolerate missing arguments by returning nothing
    instead of raising."""

    def test_user_getters_return_none_without_arguments(self):
        self.assertIsNone(api.user_get_by_id(None, 1))
        self.assertIsNone(api.user_get_by_id(object(), None))
        self.assertIsNone(api.user_get_by_username(None, "u"))
        self.assertIsNone(api.user_get_by_username(object(), None))


class TestOrphanItems(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.test_dir = tempfile.mkdtemp(prefix='opp_')
        cls.conf_filepath = os.path.join(cls.test_dir, 'opp.cfg')
        cls.db_filepath = os.path.join(cls.test_dir, 'test.sqlite')
        with open(cls.conf_filepath, 'w') as conf_file:
            conf_file.write("[DEFAULT]\ndb_connect = sqlite:///%s" %
                            cls.db_filepath)
        utils.execute("opp-db --config_file %s init" % cls.conf_filepath)
        for name in ("u", "other"):
            utils.execute("opp-db --config_file %s add-user -u%s -pp "
                          "--phrase=123456" % (cls.conf_filepath, name))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.test_dir, ignore_errors=True)

    def setUp(self):
        conf = opp_config.OppConfig(self.conf_filepath)
        self.s = api.get_scoped_session(conf)
        self.addCleanup(self.s.remove)
        self.u = api.user_get_by_username(self.s, "u")
        self.other = api.user_get_by_username(self.s, "other")
        self.s.commit()

    def test_orphan_items_excludes_categorised_and_other_users_items(self):
        with self.s.begin():
            category = models.Category(name="cat", user=self.u)
            api.category_create(self.s, [category])
            api.item_create(self.s, [
                models.Item(name="orphan1", user=self.u),
                models.Item(name="orphan2", user=self.u),
                models.Item(name="filed", category_id=category.id,
                            user=self.u),
                models.Item(name="theirs", user=self.other)])

        with self.s.begin():
            orphans = api.item_getall_orphan(self.s, self.u)
            self.assertEqual(sorted(i.name for i in orphans),
                             ["orphan1", "orphan2"])
            theirs = api.item_getall_orphan(self.s, self.other)
            self.assertEqual([i.name for i in theirs], ["theirs"])

        # Cleanup so other tests in this class start empty
        with self.s.begin():
            api.item_delete_all(self.s, self.u)
            api.item_delete_all(self.s, self.other)
            api.category_delete_all(self.s, self.u, True)

    def test_orphan_items_empty_without_arguments(self):
        self.assertIsNone(api.item_getall_orphan(None, self.u))
        self.assertIsNone(api.item_getall_orphan(self.s, None))
