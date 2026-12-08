"""Authentication service: registration, login, and rotating refresh tokens."""

from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import ConflictError, UnauthorizedError
from app.core.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)
from app.db.base import new_uuid, utc_now
from app.db.models import User
from app.repositories.user_repo import UserRepository
from app.repositories.workspace_repo import WorkspaceRepository
from app.schemas.auth import TokenPairResponse, UserResponse


def _to_user_response(user: User) -> UserResponse:
    return UserResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        is_active=user.is_active,
        is_superuser=user.is_superuser,
        created_at=user.created_at,
    )


class AuthService:
    """Handles user registration, authentication, and refresh token rotation."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.user_repo = UserRepository(session)
        self.workspace_repo = WorkspaceRepository(session)
        self.settings = get_settings()

    async def register(self, *, email: str, full_name: str, password: str) -> TokenPairResponse:
        existing = await self.user_repo.get_by_email(email)
        if existing is not None:
            raise ConflictError("An account with this email already exists.", code="email_exists")

        user = await self.user_repo.create_user(
            email=email,
            full_name=full_name,
            password_hash=hash_password(password),
        )
        default_slug = f"personal-{user.id[:8]}"
        await self.workspace_repo.create_workspace(
            name="Personal Workspace",
            slug=default_slug,
            owner_id=user.id,
        )
        pair = await self._issue_token_pair(user, family_id=new_uuid())
        await self.session.commit()
        return pair

    async def login(self, *, email: str, password: str) -> TokenPairResponse:
        user = await self.user_repo.get_by_email(email)
        if user is None or not verify_password(password, user.password_hash):
            raise UnauthorizedError("Invalid email or password.", code="invalid_credentials")
        if not user.is_active:
            raise UnauthorizedError("User account is disabled.", code="inactive_user")

        pair = await self._issue_token_pair(user, family_id=new_uuid())
        await self.session.commit()
        return pair

    async def refresh(self, *, raw_refresh_token: str) -> TokenPairResponse:
        token_hash = hash_refresh_token(raw_refresh_token)
        stored = await self.user_repo.get_refresh_token_by_hash(token_hash)
        if stored is None:
            raise UnauthorizedError("Invalid refresh token.", code="invalid_refresh_token")

        if stored.revoked_at is not None:
            # Reuse detected: revoke entire token family
            await self.user_repo.revoke_token_family(stored.family_id)
            await self.session.commit()
            raise UnauthorizedError(
                "Refresh token reuse detected. Please log in again.",
                code="refresh_token_reused",
            )

        expires_at = stored.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=UTC)
        if expires_at <= datetime.now(UTC):
            raise UnauthorizedError("Refresh token has expired.", code="refresh_token_expired")

        user = await self.user_repo.get_by_id(stored.user_id)
        if user is None or not user.is_active:
            raise UnauthorizedError("User account unavailable.", code="invalid_user")

        raw_new, new_hash = generate_refresh_token()
        new_expires = utc_now() + timedelta(days=self.settings.refresh_token_expire_days)
        new_record = await self.user_repo.create_refresh_token(
            user_id=user.id,
            token_hash=new_hash,
            family_id=stored.family_id,
            expires_at=new_expires,
        )
        stored.revoked_at = utc_now()
        stored.replaced_by_id = new_record.id
        await self.session.flush()

        access_token, expires_in = create_access_token(
            user_id=user.id,
            email=user.email,
            is_superuser=user.is_superuser,
            settings=self.settings,
        )
        await self.session.commit()
        return TokenPairResponse(
            access_token=access_token,
            refresh_token=raw_new,
            expires_in=expires_in,
            user=_to_user_response(user),
        )

    async def logout(self, *, raw_refresh_token: str) -> None:
        token_hash = hash_refresh_token(raw_refresh_token)
        stored = await self.user_repo.get_refresh_token_by_hash(token_hash)
        if stored is not None:
            await self.user_repo.revoke_token_family(stored.family_id)
            await self.session.commit()

    async def _issue_token_pair(self, user: User, *, family_id: str) -> TokenPairResponse:
        access_token, expires_in = create_access_token(
            user_id=user.id,
            email=user.email,
            is_superuser=user.is_superuser,
            settings=self.settings,
        )
        raw_refresh, refresh_hash = generate_refresh_token()
        expires_at = utc_now() + timedelta(days=self.settings.refresh_token_expire_days)
        await self.user_repo.create_refresh_token(
            user_id=user.id,
            token_hash=refresh_hash,
            family_id=family_id,
            expires_at=expires_at,
        )
        return TokenPairResponse(
            access_token=access_token,
            refresh_token=raw_refresh,
            expires_in=expires_in,
            user=_to_user_response(user),
        )
