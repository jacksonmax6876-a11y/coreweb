from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from .config import settings
from .database import get_db
from .models import Agent, User
from .security import ALGORITHM

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if not credentials:
        raise HTTPException(401, "Please sign in to continue")
    try:
        email = jwt.decode(
            credentials.credentials,
            settings.secret_key,
            algorithms=[ALGORITHM],
        ).get("sub")
    except JWTError:
        raise HTTPException(401, "Your session has expired. Please sign in again")
    if not email:
        raise HTTPException(401, "Your session is invalid. Please sign in again")
    user = db.query(User).filter(User.email == email).first()
    if not user:
        raise HTTPException(401, "Your account could not be found")
    return user


def require_agent(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> User:
    if user.role != "agent":
        raise HTTPException(403, "An agent account is required")
    profile = db.query(Agent).filter(Agent.user_id == user.id).first()
    if not profile:
        raise HTTPException(409, "Complete your agent profile before continuing")
    if profile.verification_status == "suspended":
        raise HTTPException(403, "This agent account is suspended. Contact an administrator.")
    return user


def require_agent_ready(
    user: User = Depends(require_agent),
    db: Session = Depends(get_db),
) -> User:
    profile = db.query(Agent).filter(Agent.user_id == user.id).first()
    if not profile or not profile.phone:
        raise HTTPException(409, "Add a WhatsApp number to your agent profile before continuing")
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(403, "Administrator access is required")
    return user
