import unittest

from sqlalchemy import create_engine, text

from app.migrations import migrate_legacy_schema


class LegacyMigrationTests(unittest.TestCase):
    def test_buyer_account_is_preserved_as_agent_onboarding(self):
        engine = create_engine("sqlite:///:memory:")
        with engine.begin() as connection:
            connection.exec_driver_sql(
                "CREATE TABLE users (id INTEGER PRIMARY KEY, full_name TEXT, email TEXT, "
                "password_hash TEXT, role TEXT DEFAULT 'buyer', created_at DATETIME)"
            )
            connection.exec_driver_sql(
                "CREATE TABLE agents (id INTEGER PRIMARY KEY, user_id INTEGER UNIQUE, "
                "agency_name TEXT, phone TEXT, verification_status TEXT)"
            )
            connection.exec_driver_sql("CREATE TABLE properties (id INTEGER PRIMARY KEY)")
            connection.exec_driver_sql(
                "INSERT INTO users (id, full_name, email, password_hash, role) "
                "VALUES (1, 'Existing Admin', 'admin@example.test', 'kept-hash', 'admin')"
            )
            connection.exec_driver_sql(
                "INSERT INTO users (id, full_name, email, password_hash, role) "
                "VALUES (2, 'Existing Member', 'member@example.test', 'kept-hash', 'buyer')"
            )

        migrate_legacy_schema(engine)
        with engine.connect() as connection:
            roles = connection.execute(
                text("SELECT id, role, password_hash FROM users ORDER BY id")
            ).all()
            profile = connection.execute(
                text(
                    "SELECT user_id, phone, verification_status, referral_code, "
                    "search_access_override, collaboration_enabled "
                    "FROM agents WHERE user_id = 2"
                )
            ).one()

        self.assertEqual([(row.id, row.role, row.password_hash) for row in roles], [
            (1, "admin", "kept-hash"),
            (2, "agent", "kept-hash"),
        ])
        self.assertIsNone(profile.phone)
        self.assertEqual(profile.verification_status, "onboarding_pending")
        self.assertTrue(profile.referral_code)
        self.assertFalse(profile.search_access_override)
        self.assertFalse(profile.collaboration_enabled)
        engine.dispose()
