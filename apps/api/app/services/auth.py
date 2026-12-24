import hashlib
import secrets
from datetime import timedelta

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import TooManyRequestsError, UnauthorizedError
from app.core.passwords import password_matches
from app.core.rate_limit import RateLimiter
from app.models import LoginSession, User
from app.models.base import utc_now

SESSION_DAYS = 7
login_limiter = RateLimiter(limit=5, window_seconds=60)  # per email


class AuthService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def login(self, email: str, password: str) -> tuple[User, str]:
        """The user and a new session token for the cookie."""
        email = email.strip().lower()
        if login_limiter.acquire(email) > 0:
            raise TooManyRequestsError("Too many attempts. Wait a minute")
        user = await self.session.scalar(select(User).where(User.email == email))
        if not password_matches(password, user.password_hash if user is not None else None):
            raise UnauthorizedError("Wrong email or password")
        assert user is not None

        await self.session.execute(delete(LoginSession).where(LoginSession.expires_at < utc_now()))
        token = secrets.token_urlsafe(32)
        self.session.add(
            LoginSession(
                token_hash=self._hash(token),
                org_id=user.org_id,
                user_id=user.id,
                expires_at=utc_now() + timedelta(days=SESSION_DAYS),
            )
        )
        await self.session.commit()
        return user, token

    async def user_of(self, token: str) -> User:
        user = await self.session.scalar(
            select(User)
            .join(LoginSession, LoginSession.user_id == User.id)
            .where(
                LoginSession.token_hash == self._hash(token), LoginSession.expires_at > utc_now()
            )
        )
        if user is None:
            raise UnauthorizedError("Please log in")
        return user

    async def logout(self, token: str) -> None:
        await self.session.execute(
            delete(LoginSession).where(LoginSession.token_hash == self._hash(token))
        )
        await self.session.commit()

    @staticmethod
    def _hash(token: str) -> str:
        return hashlib.sha256(token.encode()).hexdigest()
