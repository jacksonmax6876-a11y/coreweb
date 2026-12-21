import unittest
from pathlib import Path
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth import get_current_user
from app.database import get_db
from app.main import UPLOAD_DIR, app
from app.models import Agent, Base, User


class PlatformApiTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        self.Session = sessionmaker(bind=self.engine, autoflush=False, autocommit=False)
        Base.metadata.create_all(self.engine)
        self.actor = None
        self.receipts_dir = Path(__file__).resolve().parents[1] / "private_receipts"
        self.receipts_dir.mkdir(parents=True, exist_ok=True)
        self.old_uploads = {path.name for path in UPLOAD_DIR.iterdir()}
        self.old_receipts = {path.name for path in self.receipts_dir.iterdir()}
        app.dependency_overrides[get_db] = self.override_db
        app.dependency_overrides[get_current_user] = lambda: self.actor
        self.client = TestClient(app)
        self.admin_id = self.create_user("Administrator", "admin@example.com", "admin")
        self.agent_a_id = self.create_agent("Agent Alpha", "alpha@example.com")
        self.agent_b_id = self.create_agent("Agent Beta", "beta@example.com")

    def tearDown(self):
        app.dependency_overrides.clear()
        for directory, previous in ((UPLOAD_DIR, self.old_uploads), (self.receipts_dir, self.old_receipts)):
            for path in directory.iterdir():
                if path.name not in previous and path.is_file():
                    path.unlink()
        self.engine.dispose()

    def override_db(self):
        with self.Session() as db:
            yield db

    def create_user(self, name: str, email: str, role: str) -> int:
        with self.Session() as db:
            user = User(full_name=name, email=email, password_hash="test-hash", role=role)
            db.add(user)
            db.commit()
            return user.id

    def create_agent(self, name: str, email: str) -> int:
        with self.Session() as db:
            user = User(full_name=name, email=email, password_hash="test-hash", role="agent")
            db.add(user)
            db.flush()
            agent = Agent(
                user_id=user.id,
                phone="+234 801 234 5678",
                agency_name="Test agency",
                verification_status="verified",
                referral_code=f"CODE{user.id:08}",
            )
            db.add(agent)
            db.commit()
            return user.id

    def act_as(self, user_id: int) -> None:
        with self.Session() as db:
            self.actor = db.get(User, user_id)

    def add_listing(self, owner_id: int, index: int) -> int:
        self.act_as(owner_id)
        image_bytes = b"\x89PNG\r\n\x1a\n" + bytes([owner_id, index])
        upload = self.client.post(
            "/api/uploads/image",
            files={"image": (f"listing-{owner_id}-{index}.png", image_bytes, "image/png")},
        )
        self.assertEqual(upload.status_code, 200, upload.text)
        body = {
            "title": f"Distinct Ikeja home {owner_id}-{index}",
            "description": "A test property description with enough detail.",
            "category": "rent",
            "property_type": "Apartment",
            "price": 1_000_000 + (index * 100_000),
            "state": "Lagos",
            "city": "Ikeja",
            "area": f"Area {owner_id}-{index}",
            "bedrooms": 2,
            "bathrooms": 2,
            "image_url": upload.json()["image_url"],
            "agent_name": "Test",
            "agency_name": "Test agency",
            "agent_phone": "+234 801 234 5678",
        }
        response = self.client.post("/api/properties", json=body)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()["id"]

    def approve(self, property_id: int) -> None:
        self.act_as(self.admin_id)
        response = self.client.patch(
            f"/api/admin/properties/{property_id}/status",
            json={"status": "active"},
        )
        self.assertEqual(response.status_code, 200, response.text)

    def test_admin_can_grant_and_revoke_search_before_five_approved_properties(self):
        with self.Session() as db:
            profile_id = db.query(Agent.id).filter(Agent.user_id == self.agent_a_id).scalar()

        self.act_as(self.agent_a_id)
        self.assertEqual(self.client.get("/api/agent/property-search").status_code, 403)

        self.act_as(self.admin_id)
        granted = self.client.patch(
            f"/api/admin/agents/{profile_id}/search-access",
            json={"enabled": True},
        )
        self.assertEqual(granted.status_code, 200, granted.text)
        self.assertTrue(granted.json()["search_unlocked"])

        self.act_as(self.agent_a_id)
        dashboard = self.client.get("/api/agent/dashboard").json()
        self.assertTrue(dashboard["search_access_override"])
        self.assertTrue(dashboard["search_unlocked"])
        self.assertEqual(dashboard["approved_properties"], 0)
        self.assertEqual(self.client.get("/api/agent/property-search").status_code, 200)

        request = self.client.post(
            "/api/agent/requests",
            json={
                "client_reference": "Early-access client",
                "category": "rent",
                "state": "Lagos",
                "city": "Ikeja",
                "max_price": 2_500_000,
                "min_bedrooms": 2,
            },
        )
        self.assertEqual(request.status_code, 201, request.text)

        with self.Session() as db:
            profile = db.get(Agent, profile_id)
            profile.phone = None
            db.commit()
        self.assertEqual(self.client.get("/api/agent/property-search").status_code, 409)

        with self.Session() as db:
            profile = db.get(Agent, profile_id)
            profile.phone = "+234 801 234 5678"
            db.commit()
        self.assertEqual(self.client.get("/api/agent/property-search").status_code, 200)

        self.act_as(self.admin_id)
        revoked = self.client.patch(
            f"/api/admin/agents/{profile_id}/search-access",
            json={"enabled": False},
        )
        self.assertEqual(revoked.status_code, 200, revoked.text)
        self.assertFalse(revoked.json()["search_unlocked"])
        self.act_as(self.agent_a_id)
        self.assertEqual(self.client.get("/api/agent/property-search").status_code, 403)

    def test_pwa_public_key_endpoint_returns_configured_key(self):
        response = self.client.get("/api/pwa/public-key")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIsInstance(response.json().get("public_key"), str)

    def test_approval_unlocks_search_matching_collaboration_and_paid_plan(self):
        self.act_as(self.agent_a_id)
        locked = self.client.get("/api/agent/property-search")
        self.assertEqual(locked.status_code, 403)

        listing_ids = []
        for owner_id in (self.agent_a_id, self.agent_b_id):
            for index in range(1, 6):
                property_id = self.add_listing(owner_id, index)
                listing_ids.append(property_id)
                self.approve(property_id)

        self.act_as(self.agent_a_id)
        request = self.client.post(
            "/api/agent/requests",
            json={
                "client_reference": "Client A",
                "category": "rent",
                "property_type": "Apartment",
                "state": "Lagos",
                "city": "Ikeja",
                "max_price": 2_500_000,
                "min_bedrooms": 2,
            },
        )
        self.assertEqual(request.status_code, 201, request.text)
        self.assertEqual(request.json()["new_matches"], 5)
        self.assertEqual(self.client.get("/api/agent/collaborations").json(), [])
        self.assertEqual(self.client.get("/api/agent/property-search").status_code, 200)
        agent_summary = self.client.get("/api/agent/dashboard").json()
        self.assertTrue(agent_summary["search_unlocked"])
        self.assertFalse(agent_summary["agent"]["collaboration_enabled"])
        self.assertEqual(
            self.client.get(f"/api/properties/{listing_ids[0]}").json()["agent_phone"],
            "+234 801 234 5678",
        )
        matches = self.client.get("/api/agent/matches").json()
        self.assertEqual(len(matches), 5)

        collaboration_payload = {
            "match_id": matches[0]["id"],
            "commission_type": "percent",
            "commission_value": 5,
            "terms": "Commission after transaction completion.",
        }
        self.assertFalse(matches[0]["property"]["collaboration_available"])
        blocked = self.client.post("/api/agent/collaborations", json=collaboration_payload)
        self.assertEqual(blocked.status_code, 409)

        enabled = self.client.patch(
            "/api/agent/profile/collaboration",
            json={"enabled": True},
        )
        self.assertEqual(enabled.status_code, 200, enabled.text)
        self.assertTrue(enabled.json()["collaboration_enabled"])
        self.assertEqual(
            self.client.post("/api/agent/collaborations", json=collaboration_payload).status_code,
            409,
        )
        self.act_as(self.agent_b_id)
        enabled = self.client.patch(
            "/api/agent/profile/collaboration",
            json={"enabled": True},
        )
        self.assertEqual(enabled.status_code, 200, enabled.text)
        self.act_as(self.agent_a_id)
        self.assertTrue(self.client.get("/api/agent/matches").json()[0]["property"]["collaboration_available"])

        collaboration = self.client.post(
            "/api/agent/collaborations",
            json=collaboration_payload,
        )
        self.assertEqual(collaboration.status_code, 201, collaboration.text)
        self.act_as(self.agent_b_id)
        disabled = self.client.patch(
            "/api/agent/profile/collaboration",
            json={"enabled": False},
        )
        self.assertEqual(disabled.status_code, 200, disabled.text)
        self.assertEqual(self.client.get("/api/agent/property-search").status_code, 200)
        self.assertEqual(
            self.client.post(
                f"/api/agent/collaborations/{collaboration.json()['id']}/respond",
                json={"accept": True},
            ).status_code,
            409,
        )
        enabled = self.client.patch(
            "/api/agent/profile/collaboration",
            json={"enabled": True},
        )
        self.assertEqual(enabled.status_code, 200, enabled.text)
        response = self.client.post(
            f"/api/agent/collaborations/{collaboration.json()['id']}/respond",
            json={"accept": True},
        )
        self.assertEqual(response.status_code, 200, response.text)
        collaboration_list = self.client.get("/api/agent/collaborations").json()
        connection_id = collaboration_list[0]["connection"]["id"]

        self.act_as(self.agent_a_id)
        self.assertEqual(
            self.client.post(f"/api/agent/connections/{connection_id}/confirm").json()["status"],
            "pending",
        )
        self.act_as(self.agent_b_id)
        self.assertEqual(
            self.client.post(f"/api/agent/connections/{connection_id}/confirm").json()["status"],
            "successful",
        )

        self.act_as(self.agent_a_id)
        second_request = self.client.post(
            "/api/agent/collaborations",
            json={**collaboration_payload, "match_id": matches[1]["id"]},
        )
        self.assertEqual(second_request.status_code, 201, second_request.text)
        self.act_as(self.agent_b_id)
        self.client.patch("/api/agent/profile/collaboration", json={"enabled": False})
        declined = self.client.post(
            f"/api/agent/collaborations/{second_request.json()['id']}/respond",
            json={"accept": False},
        )
        self.assertEqual(declined.status_code, 200, declined.text)
        self.assertEqual(declined.json()["status"], "declined")

        self.act_as(self.agent_a_id)
        agent_summary = self.client.get("/api/agent/dashboard").json()
        self.assertEqual(agent_summary["successful_connections"], 1)
        self.assertEqual(agent_summary["free_connections_remaining"], 0)

        payment = self.client.post(
            "/api/agent/payments",
            data={"plan": "premium", "payment_reference": "PP-TEST-100"},
            files={"receipt": ("receipt.pdf", b"%PDF-1.4 isolated test receipt", "application/pdf")},
        )
        self.assertEqual(payment.status_code, 201, payment.text)
        self.act_as(self.admin_id)
        review = self.client.post(
            f"/api/admin/payments/{payment.json()['id']}/review",
            json={"approved": True, "admin_note": "Verified in isolated test"},
        )
        self.assertEqual(review.status_code, 200, review.text)
        self.act_as(self.agent_a_id)
        self.assertEqual(
            self.client.get("/api/agent/dashboard").json()["active_subscription"]["plan"],
            "premium",
        )
        featured = self.client.post(
            f"/api/agent/properties/{listing_ids[0]}/featured",
            json={"featured": True},
        )
        self.assertEqual(featured.status_code, 200, featured.text)
        self.act_as(self.admin_id)
        analytics = self.client.get("/api/admin/analytics")
        self.assertEqual(analytics.status_code, 200, analytics.text)
        self.assertEqual(analytics.json()["successful_connections"], 1)
        self.assertEqual(self.client.get("/api/admin/referrals").status_code, 200)


if __name__ == "__main__":
    unittest.main()
