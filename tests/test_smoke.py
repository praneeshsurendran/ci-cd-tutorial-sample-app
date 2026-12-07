"""Smoke tests for a running / deployed instance.

These hit a *live* server over HTTP instead of using Flask's in-process
test client, so they verify that an actual deployment (e.g. the staging
environment from the CD step) is up and serving the expected responses.

Point them at a deployment with an environment variable::

    SMOKE_BASE_URL=https://your-staging-app.example.com python -m unittest tests.test_smoke

When ``SMOKE_BASE_URL`` (or ``BASE_URL``) is not set, the whole module is
skipped, so it stays safe to run in ``python -m unittest discover`` locally
and in CI. In the CD pipeline, set the variable in the "verify deployment"
step so a broken deploy fails the pipeline.

Only the Python standard library is used -- no extra dependencies.
"""

import os
import json
import unittest
from urllib.request import urlopen, Request
from urllib.error import HTTPError, URLError

BASE_URL = (
    os.environ.get('SMOKE_BASE_URL')
    or os.environ.get('BASE_URL')
    or ''
).rstrip('/')

TIMEOUT = float(os.environ.get('SMOKE_TIMEOUT', '10'))


def _get(path):
    """GET BASE_URL + path, returning (status_code, parsed_json_or_none)."""
    request = Request(BASE_URL + path, headers={'Accept': 'application/json'})
    try:
        with urlopen(request, timeout=TIMEOUT) as response:
            raw = response.read()
            status = response.getcode()
    except HTTPError as error:
        # 4xx/5xx still carry a body we want to inspect (e.g. the /menu 404).
        raw = error.read()
        status = error.code
    try:
        parsed = json.loads(raw) if raw else None
    except ValueError:
        parsed = None
    return status, parsed


@unittest.skipUnless(BASE_URL, 'Set SMOKE_BASE_URL to run smoke tests against a deployment')
class SmokeTests(unittest.TestCase):

    def test_home_is_healthy(self):
        status, body = _get('/')
        self.assertEqual(status, 200, 'home endpoint should return 200')
        self.assertIsInstance(body, dict)
        self.assertEqual(body.get('status'), 'ok')

    def test_menu_responds_with_valid_json(self):
        status, body = _get('/menu')
        # A seeded staging deployment returns 200 with today_special;
        # an unseeded one returns 404 with an error message. Both are
        # valid, well-formed responses -- a 500 or unparseable body is not.
        self.assertIn(status, (200, 404))
        self.assertIsInstance(body, dict)
        if status == 200:
            self.assertIn('today_special', body)
        else:
            self.assertIn('error', body)

    def test_unknown_route_is_404(self):
        status, _ = _get('/this-route-does-not-exist')
        self.assertEqual(status, 404)


if __name__ == '__main__':
    if not BASE_URL:
        raise SystemExit(
            'Set SMOKE_BASE_URL (or BASE_URL), e.g.\n'
            '  SMOKE_BASE_URL=https://staging.example.com python tests/test_smoke.py'
        )
    unittest.main()
