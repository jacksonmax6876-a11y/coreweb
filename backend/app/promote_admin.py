import argparse

from .database import SessionLocal
from .models import User


def main():
    parser = argparse.ArgumentParser(description="Promote an existing Propulse account to administrator.")
    parser.add_argument("email", help="Email address used to create the account")
    email = parser.parse_args().email.strip().lower()

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == email).first()
        if not user:
            parser.error(f"No account exists for {email}. Create an account on the website first.")
        user.role = "admin"
        db.commit()
        print(f"Administrator access granted to {user.email}. Sign in again to refresh your session.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
