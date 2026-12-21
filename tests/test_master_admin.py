"""User 01 is the master administrator with all rights."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import create_app  # noqa: E402
from app.extensions import db  # noqa: E402
from app.models import User  # noqa: E402
import manage  # noqa: E402


class MasterAdminTest(unittest.TestCase):
    def setUp(self):
        fd, self.path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        self.app = create_app({"SQLALCHEMY_DATABASE_URI": "sqlite:///" + self.path,
                               "TESTING": True})
        with self.app.app_context():
            db.create_all()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.engine.dispose()
        os.unlink(self.path)

    def test_seed_creates_user_01_with_all_rights(self):
        pw = manage.ensure_master_admin(self.app)
        self.assertTrue(pw)
        with self.app.app_context():
            u = User.query.filter_by(user_code="01").one()
            self.assertEqual(u.level, "1")
            self.assertTrue(u.check_password(pw))
            self.assertTrue(u.has_right("10003", "delete"))

    def test_seed_is_repeatable_and_keeps_password(self):
        pw = manage.ensure_master_admin(self.app)
        self.assertIsNone(manage.ensure_master_admin(self.app))
        with self.app.app_context():
            self.assertTrue(User.query.filter_by(user_code="01").one().check_password(pw))

    def test_seed_restores_demoted_user(self):
        manage.ensure_master_admin(self.app)
        with self.app.app_context():
            u = User.query.filter_by(user_code="01").one()
            u.level, u.is_active = "0", False
            db.session.commit()
        manage.ensure_master_admin(self.app)
        with self.app.app_context():
            u = User.query.filter_by(user_code="01").one()
            self.assertEqual((u.level, u.is_active), ("1", True))


if __name__ == "__main__":
    unittest.main()
