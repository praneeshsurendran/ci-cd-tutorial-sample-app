"""Acceptance tests.

Where unit tests check a single piece and integration tests check the
pieces working together, these acceptance tests describe the app from the
*end user's* point of view: concrete scenarios written as
Given / When / Then, each mapping to a user story the app must satisfy.

They are black-box -- they only look at what a real client would see (HTTP
status + JSON body) and never reach into internal implementation details.
They run through Flask's test client, so they need no running server. CD
runs them with::

    python -m unittest discover -s tests -p 'test_acceptance.py' -v
"""

import os
import sys
import json
import unittest

sys.path.append(os.path.join(os.path.dirname(os.path.realpath(__file__)), os.pardir))

from app import app, db
from app.models import Menu
from seed import Seeder

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
TEST_DB = os.path.join(BASE_DIR, 'test_acceptance.db')


class AcceptanceTestCase(unittest.TestCase):

    def setUp(self):
        app.config['SQLALCHEMY_DATABASE_URI'] = \
            os.environ.get('TEST_DATABASE_URL') or \
            'sqlite:///' + TEST_DB
        app.config['TESTING'] = True
        self.client = app.test_client()
        db.drop_all()
        db.create_all()

    def tearDown(self):
        db.session.remove()
        db.drop_all()

    # --- small helpers that read like the language of the scenarios -------

    def _given_todays_special_is(self, name):
        db.session.add(Menu(name=name))
        db.session.commit()

    def _when_a_customer_checks(self, path):
        response = self.client.get(path)
        try:
            body = json.loads(response.data)
        except ValueError:
            body = None
        return response, body


class CustomerViewsMenu(AcceptanceTestCase):
    """User story: As a customer, I want to see today's special so that I
    know what is being served today."""

    def test_customer_sees_todays_special(self):
        # Given the kitchen has set today's special to "Grilled salmon"
        self._given_todays_special_is('Grilled salmon')

        # When a customer checks the menu
        response, body = self._when_a_customer_checks('/menu')

        # Then they are shown that special, with a success response
        self.assertEqual(response.status_code, 200)
        self.assertEqual(body['today_special'], 'Grilled salmon')

    def test_customer_is_told_when_nothing_is_served(self):
        # Given the kitchen has not set a special (empty menu)
        # When a customer checks the menu
        response, body = self._when_a_customer_checks('/menu')

        # Then they get a clear "not available" message instead of an error
        self.assertEqual(response.status_code, 404)
        self.assertEqual(
            body['error'],
            'Sorry, the service is not available today.'
        )


class MonitoringChecksHealth(AcceptanceTestCase):
    """User story: As an operator / monitoring system, I want a health
    endpoint so that I can confirm the service is up."""

    def test_health_endpoint_reports_ok(self):
        # When the health endpoint is checked
        response, body = self._when_a_customer_checks('/')

        # Then it confirms the service is healthy
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, 'application/json')
        self.assertEqual(body['status'], 'Good')


class DeployedAppServesSeededMenu(AcceptanceTestCase):
    """User story: As a customer visiting the freshly deployed staging site,
    I want to see the default special, so the deployment proves it works
    end to end (health check + seeded data + menu)."""

    def test_full_customer_journey_after_deployment(self):
        # Given the deployment has run its seeder (as the real deploy does)
        Seeder().populate_database()

        # When the monitoring check and then a customer both hit the app
        health, health_body = self._when_a_customer_checks('/')
        menu, menu_body = self._when_a_customer_checks('/menu')

        # Then the service is healthy and serves the seeded default special
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health_body['status'], 'Good')
        self.assertEqual(menu.status_code, 200)
        self.assertEqual(menu_body['today_special'], 'Baked potatoes')


if __name__ == '__main__':
    unittest.main()
