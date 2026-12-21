import unittest

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.models import (
    Agent,
    AgentNotification,
    Base,
    ClientPropertyRequest,
    Property,
    Referral,
    ReferralReward,
    Subscription,
    User,
)
from app.platform_services import approved_property_count, evaluate_referral_rewards, match_request
from app.schemas import RegisterIn
from pydantic import ValidationError


class PlatformServicesTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(self.engine)
        self.db = Session(self.engine)

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def make_agent(self, name: str) -> Agent:
        user = User(
            full_name=name,
            email=f"{name.lower().replace(' ', '.')}@example.test",
            password_hash="test-hash",
            role="agent",
        )
        self.db.add(user)
        self.db.flush()
        profile = Agent(
            user_id=user.id,
            phone="+234 801 234 5678",
            verification_status="unverified",
            referral_code=f"REF{user.id:08}",
        )
        self.db.add(profile)
        self.db.flush()
        return profile

    def make_property(self, agent: Agent, index: int, status: str = "active") -> Property:
        prop = Property(
            title=f"Distinct home {agent.id}-{index}",
            description="A genuine property listing for a local service test.",
            category="rent",
            property_type="Apartment",
            price=500000 + (index * 1000),
            currency="NGN",
            state="Lagos",
            city="Ikeja",
            area=f"Neighbourhood {agent.id}-{index}",
            bedrooms=2,
            bathrooms=2,
            source_name="Test agency",
            agent_name="Test agent",
            agent_phone=agent.phone,
            owner_agent_id=agent.id,
            status=status,
            listing_fingerprint=f"fingerprint-{agent.id}-{index}",
        )
        self.db.add(prop)
        self.db.flush()
        return prop

    def test_only_agent_signup_is_accepted_and_agent_phone_is_required(self):
        with self.assertRaises(ValidationError):
            RegisterIn(
                full_name="Buyer Account",
                email="buyer@example.com",
                password="LongEnough123",
                account_type="buyer",
            )
        with self.assertRaises(ValidationError):
            RegisterIn(
                full_name="Agent Account",
                email="agent@example.com",
                password="LongEnough123",
            )
        signup = RegisterIn(
            full_name="Agent Account",
            email="agent@example.com",
            password="LongEnough123",
            whatsapp_phone="+234 801 234 5678",
        )
        self.assertEqual(signup.account_type, "agent")

    def test_matches_notify_both_agents_once(self):
        seeker = self.make_agent("Seeker Agent")
        listing = self.make_agent("Listing Agent")
        prop = self.make_property(listing, 1)
        request = ClientPropertyRequest(
            agent_id=seeker.id,
            client_reference="Client A",
            category="rent",
            property_type="Apartment",
            state="Lagos",
            city="Ikeja",
            max_price=600000,
            min_bedrooms=2,
            status="open",
        )
        self.db.add(request)
        self.db.flush()

        self.assertEqual(match_request(self.db, request), 1)
        self.db.commit()
        self.assertEqual(match_request(self.db, request), 0)
        self.assertEqual(self.db.query(AgentNotification).count(), 2)

    def test_five_distinct_approved_properties_qualify_referrals_and_reward_milestones(self):
        referrer = self.make_agent("Referring Agent")
        rewards = []
        for referred_index in range(1, 11):
            referred = self.make_agent(f"Referred Agent {referred_index}")
            self.db.add(Referral(referrer_agent_id=referrer.id, referred_agent_id=referred.id))
            self.db.flush()
            for listing_index in range(1, 6):
                self.make_property(referred, listing_index)
            self.assertEqual(approved_property_count(self.db, referred.id), 5)
            evaluate_referral_rewards(self.db, referred.id)
            self.db.commit()
            rewards = [
                (reward.milestone, reward.plan)
                for reward in self.db.query(ReferralReward)
                .filter(ReferralReward.agent_id == referrer.id)
                .order_by(ReferralReward.milestone)
                .all()
            ]
            if referred_index == 5:
                self.assertEqual(rewards, [(5, "pro")])
            if referred_index == 10:
                self.assertEqual(rewards, [(5, "pro"), (10, "premium")])

        self.assertEqual(
            self.db.query(Subscription).filter(Subscription.agent_id == referrer.id).count(),
            2,
        )
