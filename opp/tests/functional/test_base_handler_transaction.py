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

from sqlalchemy import create_engine

from opp.api.v1 import base_handler as bh
from opp.common import opp_config
from opp.db import api, models


class FakeRequest(object):
    def __init__(self, method):
        self.method = method
        self.headers = {}


class FailAfterWriteHandler(bh.BaseResponseHandler):
    """Handler that writes a category (flushed to the DB inside the open
    transaction) and then either fails or succeeds, depending on `fail_with`.
    """
    fail_with = None

    def _do_put(self, phrase):
        category = models.Category(name="rollback-test", user=self.user)
        api.category_create(self.session, [category])
        if self.fail_with:
            raise self.fail_with
        return {'result': "success"}


class TestTransactionHandling(unittest.TestCase):
    """respond() must commit on success and roll back on any failure.

    These tests call the handler directly rather than through the Flask test
    client: the Flask teardown calls session.remove(), which would also roll
    back uncommitted work and so hide a missing rollback in respond().
    """

    @classmethod
    def setUpClass(cls):
        cls.test_dir = tempfile.mkdtemp(prefix='opp_')
        cls.conf_filepath = os.path.join(cls.test_dir, 'opp.cfg')
        db_filepath = os.path.join(cls.test_dir, 'test.sqlite')
        with open(cls.conf_filepath, 'w') as conf_file:
            conf_file.write("[DEFAULT]\ndb_connect = sqlite:///%s" %
                            db_filepath)
        cls.conf = opp_config.OppConfig(cls.conf_filepath)
        engine = create_engine("sqlite:///%s" % db_filepath)
        models.Base.metadata.create_all(engine)
        engine.dispose()

        s = api.get_scoped_session(cls.conf)
        with s.begin():
            api.user_create(s, models.User(username="u", password="p",
                                           phrase_check="c"))
        s.remove()

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.test_dir, ignore_errors=True)

    def setUp(self):
        FailAfterWriteHandler.fail_with = None
        self.session = api.get_scoped_session(self.conf)
        self.user = api.user_get_by_username(self.session, "u")
        # Delete anything left over so each test starts from a clean slate
        self.session.commit()
        with self.session.begin():
            self.session.query(models.Category).delete()
        self.addCleanup(self.session.remove)

    def _category_count(self):
        """Count committed categories using an independent session."""
        other = api.get_scoped_session(self.conf)
        try:
            return other.query(models.Category).count()
        finally:
            other.remove()

    def _handler(self, method="PUT"):
        return FailAfterWriteHandler(FakeRequest(method), self.user,
                                     self.session)

    def test_success_commits(self):
        response = self._handler().respond(require_phrase=False)
        self.assertEqual(response, {'result': "success"})
        self.assertFalse(self.session().in_transaction())
        self.assertEqual(self._category_count(), 1)

    def test_success_commits_when_transaction_already_begun(self):
        # In a real request the JWT identity lookup uses the session before
        # the handler runs, which autobegins a transaction. respond() must
        # cope with that (session.begin() would raise here).
        api.user_get_by_username(self.session, "u")
        self.assertTrue(self.session().in_transaction())
        self._handler().respond(require_phrase=False)
        self.assertFalse(self.session().in_transaction())
        self.assertEqual(self._category_count(), 1)

    def test_opp_error_rolls_back(self):
        FailAfterWriteHandler.fail_with = bh.OppError("handled failure")
        with self.assertRaises(bh.OppError):
            self._handler().respond(require_phrase=False)
        self.assertFalse(self.session().in_transaction())
        self.assertEqual(self._category_count(), 0)

    def test_unexpected_exception_rolls_back(self):
        FailAfterWriteHandler.fail_with = RuntimeError("unexpected failure")
        with self.assertRaises(RuntimeError):
            self._handler().respond(require_phrase=False)
        self.assertFalse(self.session().in_transaction())
        self.assertEqual(self._category_count(), 0)

    def test_rollback_discards_pending_objects_in_session(self):
        FailAfterWriteHandler.fail_with = RuntimeError("unexpected failure")
        with self.assertRaises(RuntimeError):
            self._handler().respond(require_phrase=False)
        # The failed write must not be visible to later work on the same
        # session either.
        self.assertEqual(self.session.query(models.Category).count(), 0)

    def test_unsupported_method_rolls_back_and_raises(self):
        with self.assertRaises(bh.OppError) as ctx:
            self._handler("PATCH").respond(require_phrase=False)
        self.assertEqual(ctx.exception.error, "Method not supported!")
        self.assertFalse(self.session().in_transaction())

    def test_session_usable_after_failure(self):
        FailAfterWriteHandler.fail_with = RuntimeError("unexpected failure")
        with self.assertRaises(RuntimeError):
            self._handler().respond(require_phrase=False)
        # A subsequent request on the same session should work normally
        FailAfterWriteHandler.fail_with = None
        self._handler().respond(require_phrase=False)
        self.assertEqual(self._category_count(), 1)
