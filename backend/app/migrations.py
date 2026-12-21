from sqlalchemy import Engine, inspect, text


_ADDITIONS = {
    "agents": {
        "referral_code": "VARCHAR(32)",
        "search_access_override": "BOOLEAN NOT NULL DEFAULT FALSE",
        "collaboration_enabled": "BOOLEAN NOT NULL DEFAULT FALSE",
    },
    "properties": {
        "owner_agent_id": "INTEGER REFERENCES agents(id)",
        "featured": "BOOLEAN NOT NULL DEFAULT FALSE",
        "listing_fingerprint": "VARCHAR(64)",
        "image_sha256": "VARCHAR(64)",
    },
}


def migrate_legacy_schema(engine: Engine) -> None:
    inspector = inspect(engine)
    with engine.begin() as connection:
        for table, columns in _ADDITIONS.items():
            if not inspector.has_table(table):
                continue
            existing = {column["name"] for column in inspector.get_columns(table)}
            for name, definition in columns.items():
                if name not in existing:
                    connection.exec_driver_sql(
                        f'ALTER TABLE "{table}" ADD COLUMN "{name}" {definition}'
                    )
        if engine.dialect.name == "sqlite":
            connection.exec_driver_sql(
                "CREATE TRIGGER IF NOT EXISTS trg_users_default_agent "
                "AFTER INSERT ON users WHEN NEW.role = 'buyer' "
                "BEGIN UPDATE users SET role = 'agent' WHERE id = NEW.id; END"
            )
        elif engine.dialect.name == "postgresql":
            connection.exec_driver_sql("ALTER TABLE users ALTER COLUMN role SET DEFAULT 'agent'")

        if inspector.has_table("agents"):
            connection.exec_driver_sql(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_agents_referral_code "
                "ON agents (referral_code)"
            )
            connection.exec_driver_sql(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_properties_listing_fingerprint "
                "ON properties (listing_fingerprint)"
            )
            connection.exec_driver_sql(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_properties_image_sha256 "
                "ON properties (image_sha256)"
            )
            legacy_users = connection.execute(
                text("SELECT id FROM users WHERE role = 'buyer'")
            ).scalars().all()
            for user_id in legacy_users:
                connection.execute(
                    text("UPDATE users SET role = 'agent' WHERE id = :user_id"),
                    {"user_id": user_id},
                )
                profile = connection.execute(
                    text("SELECT id, referral_code FROM agents WHERE user_id = :user_id"),
                    {"user_id": user_id},
                ).first()
                if profile is None:
                    connection.execute(
                        text(
                            "INSERT INTO agents "
                            "(user_id, verification_status, referral_code) "
                            "VALUES (:user_id, 'onboarding_pending', :code)"
                        ),
                        {"user_id": user_id, "code": f"legacy-{user_id}"},
                    )
                elif not profile.referral_code:
                    connection.execute(
                        text(
                            "UPDATE agents SET referral_code = :code, "
                            "verification_status = 'onboarding_pending' WHERE id = :id"
                        ),
                        {"id": profile.id, "code": f"legacy-{user_id}"},
                    )

            existing_profiles = connection.execute(
                text("SELECT id FROM agents WHERE referral_code IS NULL")
            ).scalars().all()
            for agent_id in existing_profiles:
                connection.execute(
                    text("UPDATE agents SET referral_code = :code WHERE id = :id"),
                    {"id": agent_id, "code": f"legacy-{agent_id}"},
                )
