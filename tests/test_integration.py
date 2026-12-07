"""Integration tests.

Unlike the unit tests in ``test_routes.py`` (which check individual
endpoints in isolation), these tests exercise the application end-to-end:
the HTTP layer, the Flask/SQLAlchemy ORM and the SQLite database working
together, plus the ``seed.py`` seeder that the deployment uses to populate
the menu.

They run with the standard library ``unittest`` runner and are picked up
automatically by ``python -m unittest discover`` (the same command the CI
pipeline runs).
"""

import os
import sys
import json
import unittest

# Make the project root importable when the file is run directly.
sys.path.append(os.path.join(os.path.dirname(os.path.realpath(__file__)), os.pardir))

from app import app, db
from app.models import Menu
from seed import Seeder

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
TEST_DB = os.path.join(BASE_DIR, 'test_integration.db')


class IntegrationTestCase(unittest.TestCase):
    """Shared setup: a throwaway SQLite database and a test client."""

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


class MenuLifecycleTests(IntegrationTestCase):
    """The full request -> database -> response round trip."""

    def test_menu_lifecycle_empty_then_populated(self):
        # 1. With an empty database the endpoint reports "not available".
        response = self.client.get('/menu')
        self.assertEqual(response.status_code, 404)
        body = json.loads(response.data)
        self.assertIn('error', body)

        # 2. Insert a record through the ORM, as the real app would.
        db.session.add(Menu(name='Risotto'))
        db.session.commit()

        # 3. The very next request now serves that record.
        response = self.client.get('/menu')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, 'application/json')
        body = json.loads(response.data)
        self.assertEqual(body['today_special'], 'Risotto')

    def test_data_persists_across_separate_requests(self):
        # Data written during one request is visible to a later request,
        # proving it really went through the database and not just memory.
        db.session.add(Menu(name='Lasagne'))
        db.session.commit()

        first = json.loads(self.client.get('/menu').data)
        second = json.loads(self.client.get('/menu').data)
        self.assertEqual(first['today_special'], 'Lasagne')
        self.assertEqual(second['today_special'], 'Lasagne')

    def test_menu_returns_first_record_when_many_exist(self):
        for name in ('Soup', 'Salad', 'Steak'):
            db.session.add(Menu(name=name))
        db.session.commit()

        body = json.loads(self.client.get('/menu').data)
        # routes.py uses Menu.query.first(), i.e. the earliest inserted row.
        self.assertEqual(body['today_special'], 'Soup')


class SeederIntegrationTests(IntegrationTestCase):
    """The deployment runs ``seed.py`` to populate the staging database."""

    def test_seeder_populates_menu(self):
        Seeder().populate_database()

        response = self.client.get('/menu')
        self.assertEqual(response.status_code, 200)
        body = json.loads(response.data)
        self.assertEqual(body['today_special'], 'Baked potatoes')

    def test_seeder_is_idempotent(self):
        # Running the seeder twice must not create duplicate rows.
        Seeder().populate_database()
        Seeder().populate_database()
        self.assertEqual(Menu.query.count(), 1)


class HttpContractTests(IntegrationTestCase):
    """The HTTP contract other services / the staging smoke test rely on."""

    def test_home_contract(self):
        response = self.client.get('/')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, 'application/json')
        self.assertEqual(json.loads(response.data), {'status': 'ok'})

    def test_home_then_menu_sequence(self):
        self.assertEqual(self.client.get('/').status_code, 200)
        self.assertEqual(self.client.get('/menu').status_code, 404)

    def test_unknown_route_returns_404(self):
        self.assertEqual(self.client.get('/does-not-exist').status_code, 404)

    def test_menu_rejects_post(self):
        # /menu is declared GET-only, so POST must be "method not allowed".
        self.assertEqual(self.client.post('/menu').status_code, 405)

    def test_home_rejects_post(self):
        self.assertEqual(self.client.post('/').status_code, 405)


if __name__ == '__main__':
    unittest.main()
