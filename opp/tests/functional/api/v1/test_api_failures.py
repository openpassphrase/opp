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

import json

import mock

from opp.api.v1 import items as items_api
from opp.db import api as db_api, models

from . import BackendApiTest


def _boom(*args, **kwargs):
    raise Exception("simulated database failure")


def _bad_decrypt(*args, **kwargs):
    raise UnicodeDecodeError("utf-8", b"", 0, 1, "simulated bad data")


class TestCase(BackendApiTest):

    """These tests exercise error handling in the API handlers by simulating
    failures in the layers beneath them.
    Note: All tests share the same DB, so please beware of
    unintended interaction when adding new tests"""

    def setUp(self):
        self.hdrs = {'x-opp-phrase': "123456",
                     'x-opp-jwt': self.jwt,
                     'Content-Type': "application/json"}

    def _create_category(self, name="cat"):
        data = self._put('/v1/categories', {'category_names': [name]})
        return data['categories'][0]['id']

    def _delete_all(self, path, key):
        data = self._get(path)
        ids = [x['id'] for x in data[key]]
        if ids:
            self._delete(path, {'ids': ids, 'cascade': True})

    def tearDown(self):
        self.hdrs = {'x-opp-phrase': "123456",
                     'x-opp-jwt': self.jwt,
                     'Content-Type': "application/json"}
        self._delete_all('/v1/items', 'items')
        self._delete_all('/v1/categories', 'categories')

    # -- Rollback of partially applied requests -----------------------------

    def test_failed_request_does_not_persist_partial_writes(self):
        path = '/v1/categories'

        # Perform the real insert and then fail: the handler turns this into
        # a 400, and the already-flushed row must not survive.
        orig = db_api.category_create

        def create_then_fail(session, categories):
            orig(session, categories)
            raise Exception("failure after the insert")

        with mock.patch('opp.api.v1.categories.api.category_create',
                        side_effect=create_then_fail):
            data = self._put(path, {'category_names': ["partial"]}, 400)
        self.assertEqual(data['error'],
                         "Unable to add new categories to the database!")
        self.assertEqual(self._get(path)['categories'], [])

    def test_unexpected_exception_does_not_persist_partial_writes(self):
        path = '/v1/categories'

        # The insert succeeds, then building the response blows up outside
        # of any handler error translation, giving an unhandled 500. Nothing
        # may have been committed.
        with mock.patch.object(models.Category, 'extract',
                               side_effect=RuntimeError("unexpected")):
            resp = self.client.put(path, headers=self.hdrs,
                                   data=json.dumps({'category_names': ["x"]}))
        self.assertEqual(resp.status_code, 500)
        self.assertEqual(self._get(path)['categories'], [])

    # -- Database failures --------------------------------------------------

    def test_categories_database_failures(self):
        path = '/v1/categories'
        cat_id = self._create_category()

        with mock.patch('opp.api.v1.categories.api.category_getall',
                        side_effect=_boom):
            data = self._get(path, 400)
        self.assertEqual(data['error'],
                         "Unable to fetch categories from the database!")

        with mock.patch('opp.api.v1.categories.api.category_create',
                        side_effect=_boom):
            data = self._put(path, {'category_names': ["x"]}, 400)
        self.assertEqual(data['error'],
                         "Unable to add new categories to the database!")

        with mock.patch('opp.api.v1.categories.api.category_update',
                        side_effect=_boom):
            data = self._post(path, {'categories': [{'id': cat_id,
                                                     'name': "new"}]}, 400)
        self.assertEqual(data['error'],
                         "Unable to update categories in the database!")

        with mock.patch('opp.api.v1.categories.api.category_delete_by_id',
                        side_effect=_boom):
            data = self._delete(path, {'ids': [cat_id], 'cascade': True}, 400)
        self.assertEqual(data['error'],
                         "Unable to delete categories from the database!")

        # The category survived all of the failed requests untouched
        data = self._get(path)
        self.assertEqual([c['name'] for c in data['categories']], ["cat"])

    def test_items_database_failures(self):
        path = '/v1/items'
        data = self._put(path, {'items': [{"name": "i1"}]})
        item_id = data['items'][0]['id']

        with mock.patch('opp.api.v1.items.api.item_getall',
                        side_effect=_boom):
            data = self._get(path, 400)
        self.assertEqual(data['error'],
                         "Unable to fetch items from the database!")

        with mock.patch('opp.api.v1.items.api.item_create',
                        side_effect=_boom):
            data = self._put(path, {'items': [{"name": "x"}]}, 400)
        self.assertEqual(data['error'],
                         "Unable to add new items to the database!")

        with mock.patch('opp.api.v1.items.api.item_update',
                        side_effect=_boom):
            data = self._post(path, {'items': [{'id': item_id,
                                                'name': "new"}]}, 400)
        self.assertEqual(data['error'],
                         "Unable to update items in the database!")

        with mock.patch('opp.api.v1.items.api.item_delete_by_id',
                        side_effect=_boom):
            data = self._delete(path, {'ids': [item_id]}, 400)
        self.assertEqual(data['error'],
                         "Unable to delete items from the database!")

        data = self._get(path)
        self.assertEqual([i['name'] for i in data['items']], ["i1"])

    def test_fetch_all_database_failure(self):
        with mock.patch('opp.api.v1.fetch_all.api.category_getall',
                        side_effect=_boom):
            data = self._get('/v1/fetchall', 400)
        self.assertEqual(data['error'], "Unable to fetch from the database!")

    # -- Undecryptable data -------------------------------------------------

    def test_undecryptable_data(self):
        self._create_category()
        self._put('/v1/items', {'items': [{"name": "i1"}]})

        with mock.patch.object(models.Category, 'extract',
                               side_effect=_bad_decrypt):
            data = self._get('/v1/categories', 400)
            self.assertEqual(data['error'], "Unable to decrypt data!")
            data = self._get('/v1/fetchall', 400)
            self.assertEqual(data['error'], "Unable to decrypt data!")

        with mock.patch.object(models.Item, 'extract',
                               side_effect=_bad_decrypt):
            data = self._get('/v1/items', 400)
            self.assertEqual(data['error'], "Unable to decrypt data!")

    # -- Item field handling ------------------------------------------------

    def test_items_null_field_stored_as_empty(self):
        path = '/v1/items'
        data = self._put(path, {'items': [{"name": "i1", "url": None}]})
        self.assertEqual(data['items'][0]['url'], "")

    # -- Password generation ------------------------------------------------

    def _put_auto(self, genopts, code=400):
        return self._put('/v1/items', {'items': [{"name": "i1"}],
                                       'auto_pass': True,
                                       'genopts': genopts}, code)

    def test_auto_password_invalid_options(self):
        invalid = [{'min_length': 4},
                   {'min_length': 16},
                   {'max_length': 4},
                   {'max_length': 21},
                   {'min_length': 10, 'max_length': 8},
                   {'numChars': 7},
                   {'numChars': 101}]
        for genopts in invalid:
            data = self._put_auto(genopts)
            self.assertEqual(data['error'],
                             "Invalid password generation options!",
                             "genopts: %s" % genopts)
            self.assertTrue(data['description'])
        # Nothing should have been created by any of the rejected requests
        self.assertEqual(self._get('/v1/items')['items'], [])

    def test_auto_password_valid_numchars_boundaries(self):
        for num_chars in (8, 100):
            data = self._put_auto({'numChars': num_chars}, 200)
            self.assertEqual(len(data['items'][0]['password']), num_chars)

    def test_auto_password_wordlist_failure(self):
        with mock.patch.object(items_api.xp, 'generate_wordlist',
                               side_effect=_boom):
            data = self._put_auto({}, 500)
        self.assertEqual(data['error'],
                         "Exception during wordlist generation!")

    def test_auto_password_generation_failure(self):
        with mock.patch.object(items_api.xp, 'generate_xkcdpassword',
                               side_effect=_boom):
            data = self._put_auto({}, 500)
        self.assertEqual(data['error'],
                         "Exception during password generation!")

    def test_auto_password_cannot_satisfy_constraints(self):
        # Every generated candidate is rejected, so generation gives up
        with mock.patch.object(items_api.ResponseHandler, '_validate_pwd',
                               return_value=False):
            data = self._put_auto({}, 500)
        self.assertEqual(data['error'],
                         "Exception during password generation!")

    # -- User endpoint ------------------------------------------------------

    def _user_creds(self, name):
        return {"username": name, "password": "pw_" + name}

    def test_user_database_failures(self):
        path = '/v1/user'
        self.hdrs = {'Content-Type': "application/json"}

        # PUT: creating the user fails
        data = dict(self._user_creds("fail_put"), phrase="123456")
        with mock.patch('opp.api.v1.user.api.user_create',
                        side_effect=_boom):
            resp = self._put(path, data, 400)
        self.assertEqual(resp['error'], "Unable to add user: 'fail_put'")

        # POST and DELETE need an existing user
        data = dict(self._user_creds("fail_user"), phrase="123456")
        self._put(path, data)

        data = dict(self._user_creds("fail_user"), new_username="",
                    new_password="new_pw")
        with mock.patch('opp.api.v1.user.api.user_update',
                        side_effect=_boom):
            resp = self._post(path, data, 400)
        self.assertEqual(resp['error'], "Unable to update user: 'fail_user'")

        with mock.patch('opp.api.v1.user.api.user_delete',
                        side_effect=_boom):
            resp = self._delete(path, self._user_creds("fail_user"), 400)
        self.assertEqual(resp['error'], "Unable to delete user: 'fail_user'")

        # The failed update/delete changed nothing: old password still works
        resp = self._delete(path, self._user_creds("fail_user"))
        self.assertEqual(resp['result'], "success")

    def test_user_not_found_after_write(self):
        path = '/v1/user'
        self.hdrs = {'Content-Type': "application/json"}

        # PUT: user lookup after the insert finds nothing
        data = dict(self._user_creds("ghost"), phrase="123456")
        with mock.patch('opp.api.v1.user.api.user_get_by_username',
                        return_value=None), \
                mock.patch('opp.api.v1.user.api.user_create'):
            resp = self._put(path, data, 400)
        self.assertEqual(resp['error'], "Unable to add user: 'ghost'")

        # POST: user lookup after the update finds nothing
        self._put(path, data)
        orig = db_api.user_get_by_username
        calls = []

        def vanishing_user(session, username):
            calls.append(username)
            return orig(session, username) if len(calls) == 1 else None

        update = dict(self._user_creds("ghost"), new_username="",
                      new_password="new_pw")
        with mock.patch('opp.api.v1.user.api.user_get_by_username',
                        side_effect=vanishing_user):
            resp = self._post(path, update, 400)
        self.assertEqual(resp['error'], "Unable to update user: 'ghost'")

        # Clean up (the failed update was rolled back, so old pw applies)
        resp = self._delete(path, self._user_creds("ghost"))
        self.assertEqual(resp['result'], "success")

    def test_user_still_present_after_delete(self):
        path = '/v1/user'
        self.hdrs = {'Content-Type': "application/json"}
        data = dict(self._user_creds("sticky"), phrase="123456")
        self._put(path, data)

        orig = db_api.user_get_by_username
        calls = []

        def lingering_user(session, username):
            # Real lookup first, then pretend the delete had no effect
            calls.append(username)
            return orig(session, username) if len(calls) == 1 else object()

        with mock.patch('opp.api.v1.user.api.user_get_by_username',
                        side_effect=lingering_user):
            resp = self._delete(path, self._user_creds("sticky"), 400)
        self.assertEqual(resp['error'], "Unable to delete user: 'sticky'")

        # The failed request was rolled back, so the user is still usable
        resp = self._delete(path, self._user_creds("sticky"))
        self.assertEqual(resp['result'], "success")
