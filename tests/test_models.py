"""Unit tests for the data model (``app/models.py``).

These exercise the ``Menu`` SQLAlchemy model directly, without going
through the HTTP layer. Discovered automatically by
``python -m unittest discover``.
"""

import os
import sys
import unittest

sys.path.append(os.path.join(os.path.dirname(os.path.realpath(__file__)), os.pardir))

from app import app, db
from app.models import Menu

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
TEST_DB = os.path.join(BASE_DIR, 'test_models.db')


class MenuModelTests(unittest.TestCase):

    def setUp(self):
        app.config['SQLALCHEMY_DATABASE_URI'] = \
            os.environ.get('TEST_DATABASE_URL') or \
            'sqlite:///' + TEST_DB
        app.config['TESTING'] = True
        db.drop_all()
        db.create_all()

    def tearDown(self):
        db.session.remove()
        db.drop_all()

    def test_create_and_query(self):
        db.session.add(Menu(name='Pizza'))
        db.session.commit()

        record = Menu.query.first()
        self.assertIsNotNone(record)
        self.assertEqual(record.name, 'Pizza')
        self.assertIsNotNone(record.id)

    def test_repr(self):
        self.assertEqual(repr(Menu(name='Pasta')), '<Menu Pasta>')

    def test_query_first_is_none_when_empty(self):
        self.assertIsNone(Menu.query.first())

    def test_multiple_records_are_counted(self):
        for name in ('A', 'B', 'C'):
            db.session.add(Menu(name=name))
        db.session.commit()
        self.assertEqual(Menu.query.count(), 3)

    def test_ids_are_unique_and_autoincrement(self):
        first = Menu(name='First')
        second = Menu(name='Second')
        db.session.add_all([first, second])
        db.session.commit()
        self.assertNotEqual(first.id, second.id)

    def test_name_column_is_indexed(self):
        # routes.py queries by the menu; the name column is declared
        # with index=True for lookup performance.
        self.assertTrue(Menu.__table__.columns['name'].index)


if __name__ == '__main__':
    unittest.main()
