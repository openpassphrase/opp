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
import subprocess
import sys
import tempfile
import unittest

SNIPPET = ("from opp.flask.json_server import app;"
           "print(int(app.config['EXP_DELTA'].total_seconds()))")
DEFAULT_SECONDS = 300
TWO_YEARS = 2 * 365 * 24 * 60 * 60


class TestExpDeltaConfig(unittest.TestCase):
    """The token lifetime is parsed from the config file when the server
    module is imported, so each case runs in a fresh interpreter."""

    def setUp(self):
        self.test_dir = tempfile.mkdtemp(prefix='opp_')
        self.addCleanup(shutil.rmtree, self.test_dir, True)

    def _exp_delta_for(self, config_body):
        path = os.path.join(self.test_dir, 'opp.cfg')
        with open(path, 'w') as f:
            f.write("[DEFAULT]\n%s\n" % config_body)
        env = dict(os.environ, OPP_TOP_CONFIG=path)
        out = subprocess.check_output([sys.executable, "-I", "-c", SNIPPET],
                                      env=env, cwd=self.test_dir)
        return int(out.decode().strip().splitlines()[-1])

    def test_valid_value(self):
        self.assertEqual(self._exp_delta_for("exp_delta = 60"), 60)

    def test_bounds_are_inclusive(self):
        self.assertEqual(self._exp_delta_for("exp_delta = 1"), 1)
        self.assertEqual(self._exp_delta_for("exp_delta = %d" % TWO_YEARS),
                         TWO_YEARS)

    def test_zero_uses_default(self):
        # A zero lifetime would issue tokens that are already expired
        self.assertEqual(self._exp_delta_for("exp_delta = 0"),
                         DEFAULT_SECONDS)

    def test_not_specified_uses_default(self):
        self.assertEqual(self._exp_delta_for(""), DEFAULT_SECONDS)

    def test_negative_uses_default(self):
        self.assertEqual(self._exp_delta_for("exp_delta = -5"),
                         DEFAULT_SECONDS)

    def test_too_large_uses_default(self):
        self.assertEqual(self._exp_delta_for("exp_delta = %d" %
                                             (TWO_YEARS + 1)),
                         DEFAULT_SECONDS)
        self.assertEqual(self._exp_delta_for("exp_delta = %d" % (2 ** 31 + 1)),
                         DEFAULT_SECONDS)

    def test_not_a_number_uses_default(self):
        self.assertEqual(self._exp_delta_for("exp_delta = soon"),
                         DEFAULT_SECONDS)
