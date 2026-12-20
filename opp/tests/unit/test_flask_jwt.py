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

import unittest
import warnings

from flask import Flask

from opp.flask import flask_jwt


class TestJWTError(unittest.TestCase):

    def test_defaults(self):
        err = flask_jwt.JWTError("Some error", "Some description")
        self.assertEqual(err.status_code, 401)
        self.assertIsNone(err.headers)

    def test_str_and_repr(self):
        err = flask_jwt.JWTError("Some error", "Some description", 400,
                                 {'X-Test': "1"})
        self.assertEqual(str(err), "Some error. Some description")
        self.assertEqual(repr(err), "JWTError: Some error")
        self.assertEqual(err.status_code, 400)
        self.assertEqual(err.headers, {'X-Test': "1"})


class TestJWTCallbackRegistration(unittest.TestCase):
    """The JWT helper exposes decorators for swapping out each stage of
    authentication. Each one must register the callback and return it
    unchanged so that it remains usable as a normal function."""

    def setUp(self):
        self.jwt = flask_jwt.JWT(Flask(__name__),
                                 authentication_handler=lambda u, p: None,
                                 identity_handler=lambda payload: None)

    def _check(self, decorator, attribute):
        def callback(*args, **kwargs):
            return "called"
        self.assertIs(decorator(callback), callback)
        self.assertIs(getattr(self.jwt, attribute), callback)

    def test_authentication_handler(self):
        self._check(self.jwt.authentication_handler,
                    'authentication_callback')

    def test_auth_response_handler(self):
        self._check(self.jwt.auth_response_handler,
                    'auth_response_callback')

    def test_request_handler(self):
        self._check(self.jwt.request_handler, 'request_callback')

    def test_jwt_encode_handler(self):
        self._check(self.jwt.jwt_encode_handler, 'jwt_encode_callback')

    def test_jwt_decode_handler(self):
        self._check(self.jwt.jwt_decode_handler, 'jwt_decode_callback')

    def test_auth_request_handler_is_deprecated(self):
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            self._check(self.jwt.auth_request_handler,
                        'auth_request_callback')
        self.assertTrue(any("deprecated" in str(w.message)
                            for w in caught))

    def test_identity_handler_wraps_callback(self):
        seen = []

        @self.jwt.identity_handler
        def identity(payload):
            seen.append(payload)
            return "user"

        self.assertEqual(identity({'identity': 1}), "user")
        self.assertEqual(self.jwt.identity_callback({'identity': 2}), "user")
        self.assertEqual(seen, [{'identity': 1}, {'identity': 2}])

    def test_jwt_error_handler_wraps_callback(self):
        @self.jwt.jwt_error_handler
        def on_error(error):
            return "handled %s" % error.error

        err = flask_jwt.JWTError("oops", "details")
        self.assertEqual(self.jwt.jwt_error_callback(err), "handled oops")
        self.assertEqual(self.jwt._jwt_error_callback(err), "handled oops")

    def test_jwt_payload_handler_wraps_callback(self):
        @self.jwt.jwt_payload_handler
        def payload(identity):
            return {'identity': identity}

        self.assertEqual(self.jwt.jwt_payload_callback("x"),
                         {'identity': "x"})

    def test_jwt_headers_handler_wraps_callback(self):
        @self.jwt.jwt_headers_handler
        def headers(identity):
            return {'kid': identity}

        self.assertEqual(self.jwt.jwt_headers_callback("x"), {'kid': "x"})
