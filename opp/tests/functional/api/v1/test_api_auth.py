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
import time

import jwt

from opp.flask.json_server import app

from . import BackendApiTest

JSON = {'Content-Type': "application/json"}
TWO_YEARS = 2 * 365 * 24 * 60 * 60


class TestCase(BackendApiTest):

    """These tests exercise authentication and JWT validation.
    Note: All tests share the same DB, so please beware of
    unintended interaction when adding new tests"""

    def _auth(self, data, headers=None, code=200):
        if headers is None:
            headers = JSON
        if not isinstance(data, str):
            data = json.dumps(data)
        resp = self.client.post('/v1/auth', headers=headers, data=data)
        self.assertEqual(resp.status_code, code)
        return json.loads(resp.data.decode())

    def _decode(self, token):
        return jwt.decode(token, app.config['SECRET_KEY'],
                          algorithms=[app.config['JWT_ALGORITHM']],
                          options={'verify_iat': False})

    # -- /v1/auth request validation ----------------------------------------

    def test_auth_success_returns_token(self):
        data = self._auth({'username': "u", 'password': "p"})
        self.assertIn('access_token', data)
        self.assertEqual(self._decode(data['access_token'])['identity'], 1)

    def test_auth_empty_content_type(self):
        data = self._auth({'username': "u", 'password': "p"},
                          headers={'Content-Type': ""}, code=400)
        self.assertEqual(data['error'], "Bad Request")
        self.assertEqual(data['description'], "Missing Content-Type")

    def test_auth_wrong_content_type(self):
        data = self._auth({'username': "u", 'password': "p"},
                          headers={'Content-Type': "text/plain"}, code=400)
        self.assertEqual(data['error'], "Bad Request")
        self.assertEqual(data['description'], "Invalid Content-Type")

    def test_auth_missing_credentials(self):
        for body in ({'username': "u"},
                     {'password': "p"},
                     {'username': "", 'password': "p"},
                     {'username': "u", 'password': ""}):
            data = self._auth(body, code=401)
            self.assertEqual(data['error'], "Bad Request", body)
            self.assertEqual(data['description'], "Invalid credentials", body)

    def test_auth_wrong_credentials(self):
        for body in ({'username': "u", 'password': "wrong"},
                     {'username': "nobody", 'password': "p"}):
            data = self._auth(body, code=401)
            self.assertEqual(data['error'], "Bad Request", body)
            self.assertEqual(data['description'], "Invalid credentials", body)

    # -- Token expiry (exp_delta) -------------------------------------------

    def _token_lifetime(self, **extra):
        body = dict({'username': "u", 'password': "p"}, **extra)
        payload = self._decode(self._auth(body)['access_token'])
        return int((payload['exp'] - payload['iat']))

    def test_auth_exp_delta_respected(self):
        self.assertEqual(self._token_lifetime(exp_delta=60), 60)

    def test_auth_exp_delta_default(self):
        default = int(app.config['EXP_DELTA'].total_seconds())
        self.assertEqual(self._token_lifetime(), default)

    def test_auth_exp_delta_bounds_are_inclusive(self):
        self.assertEqual(self._token_lifetime(exp_delta=1), 1)
        self.assertEqual(self._token_lifetime(exp_delta=TWO_YEARS), TWO_YEARS)

    def test_auth_exp_delta_invalid_falls_back_to_default(self):
        default = int(app.config['EXP_DELTA'].total_seconds())
        # Negative, too large, and not a number. (0 is treated as "not
        # specified" and also gets the default.)
        for value in (-100, 0, TWO_YEARS + 1, 2 ** 31 + 1, "soon"):
            self.assertEqual(self._token_lifetime(exp_delta=value), default,
                             "exp_delta: %r" % (value,))

    # -- Protected endpoint token validation --------------------------------

    def _get_with_jwt(self, token=None, code=401):
        headers = dict(JSON, **{'x-opp-phrase': "123456"})
        if token is not None:
            headers['x-opp-jwt'] = token
        resp = self.client.get('/v1/categories', headers=headers)
        self.assertEqual(resp.status_code, code)
        return json.loads(resp.data.decode())

    def test_protected_endpoint_without_token(self):
        data = self._get_with_jwt()
        self.assertEqual(data['status_code'], 401)
        self.assertEqual(data['error'], "Authorization Required")
        self.assertEqual(data['description'],
                         "Request does not contain an access token")

    def test_protected_endpoint_token_with_spaces(self):
        data = self._get_with_jwt("part1 part2")
        self.assertEqual(data['error'], "Invalid JWT header")
        self.assertEqual(data['description'], "Token contains spaces")

    def test_protected_endpoint_garbage_token(self):
        data = self._get_with_jwt("not-a-jwt")
        self.assertEqual(data['error'], "Invalid token")

    def test_protected_endpoint_token_signed_with_wrong_key(self):
        payload = self._decode(self.jwt)
        forged = jwt.encode(payload, "some other secret", algorithm="HS256")
        data = self._get_with_jwt(forged)
        self.assertEqual(data['error'], "Invalid token")

    def test_protected_endpoint_expired_token(self):
        payload = self._decode(self.jwt)
        now = int(time.time())
        payload.update({'iat': now - 1000, 'nbf': now - 1000,
                        'exp': now - 500})
        expired = jwt.encode(payload, app.config['SECRET_KEY'],
                             algorithm="HS256")
        data = self._get_with_jwt(expired)
        self.assertEqual(data['error'], "Invalid token")
        self.assertIn("expired", data['description'].lower())

    def test_protected_endpoint_token_for_deleted_user(self):
        creds = {"username": "short_lived", "password": "pw",
                 "phrase": "123456"}
        resp = self.client.put('/v1/user', headers=JSON,
                               data=json.dumps(creds))
        self.assertEqual(resp.status_code, 200)
        token = self._auth({'username': "short_lived",
                            'password': "pw"})['access_token']

        # Works while the user exists
        self._get_with_jwt(token, code=200)

        # Delete the user; the still-unexpired token must now be rejected
        resp = self.client.delete(
            '/v1/user', headers=JSON,
            data=json.dumps({"username": "short_lived", "password": "pw"}))
        self.assertEqual(resp.status_code, 200)
        data = self._get_with_jwt(token)
        self.assertEqual(data['error'], "Invalid JWT")
        self.assertEqual(data['description'], "User does not exist")
