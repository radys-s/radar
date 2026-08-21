from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models import AccessInvite, AccessRequest, User, UserSession


class AuthRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def user_count(self) -> int:
        count = await self.session.scalar(select(func.count(User.id)))
        return int(count or 0)

    async def admin_count(self) -> int:
        count = await self.session.scalar(
            select(func.count(User.id)).where(User.role == "admin", User.is_active.is_(True))
        )
        return int(count or 0)

    async def get_user_by_username(self, normalized_username: str) -> User | None:
        return await self.session.scalar(
            select(User).where(User.normalized_username == normalized_username)
        )

    async def create_user(
        self,
        *,
        username: str,
        display_name: str,
        password_hash: str,
        role: str,
    ) -> User:
        user = User(
            username=username,
            normalized_username=username.casefold(),
            display_name=display_name,
            password_hash=password_hash,
            role=role,
            is_active=True,
        )
        self.session.add(user)
        await self.session.flush()
        return user

    async def create_session(
        self,
        *,
        user_id: str,
        token_hash: str,
        csrf_token: str,
        expires_at,
    ) -> UserSession:
        user_session = UserSession(
            user_id=user_id,
            token_hash=token_hash,
            csrf_token=csrf_token,
            expires_at=expires_at,
        )
        self.session.add(user_session)
        await self.session.flush()
        return user_session

    async def get_session(self, token_hash: str) -> UserSession | None:
        return await self.session.scalar(
            select(UserSession)
            .options(selectinload(UserSession.user))
            .where(UserSession.token_hash == token_hash)
        )

    async def delete_session(self, user_session: UserSession) -> None:
        await self.session.delete(user_session)
        await self.session.flush()


class AccessRequestRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(self, *, name: str, reason: str, public_code_hash: str) -> AccessRequest:
        access_request = AccessRequest(
            name=name,
            reason=reason,
            public_code_hash=public_code_hash,
            status="pending",
        )
        self.session.add(access_request)
        await self.session.flush()
        return access_request

    async def get(self, request_id: str) -> AccessRequest | None:
        return await self.session.scalar(
            select(AccessRequest)
            .options(selectinload(AccessRequest.invite))
            .where(AccessRequest.id == request_id)
        )

    async def get_by_public_code_hash(self, code_hash: str) -> AccessRequest | None:
        return await self.session.scalar(
            select(AccessRequest)
            .options(selectinload(AccessRequest.invite))
            .where(AccessRequest.public_code_hash == code_hash)
        )

    async def list(self, status: str | None = None) -> list[AccessRequest]:
        statement = select(AccessRequest).order_by(AccessRequest.created_at.desc())
        if status is not None:
            statement = statement.where(AccessRequest.status == status)
        result = await self.session.scalars(statement)
        return list(result)

    async def create_invite(
        self,
        *,
        access_request_id: str,
        token_hash: str,
        expires_at,
        created_by_user_id: str,
    ) -> AccessInvite:
        invite = AccessInvite(
            access_request_id=access_request_id,
            token_hash=token_hash,
            role="viewer",
            expires_at=expires_at,
            created_by_user_id=created_by_user_id,
        )
        self.session.add(invite)
        await self.session.flush()
        return invite

    async def get_invite_by_token_hash(self, token_hash: str) -> AccessInvite | None:
        return await self.session.scalar(
            select(AccessInvite)
            .options(selectinload(AccessInvite.access_request))
            .where(AccessInvite.token_hash == token_hash)
        )
