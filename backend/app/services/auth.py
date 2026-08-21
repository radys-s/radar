from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.errors import (
    AuthenticationError,
    ConflictError,
    NotFoundError,
)
from app.core.security import (
    hash_bearer_token,
    hash_password,
    new_bearer_token,
    new_csrf_token,
    verify_password,
)
from app.core.time import ensure_utc, utc_now
from app.db.models import AccessRequest, User, UserSession
from app.repositories.auth import AccessRequestRepository, AuthRepository
from app.schemas.auth import (
    AccessRequestAdminRead,
    AccessRequestCreate,
    AccessRequestCreated,
    AccessRequestDecision,
    AccessRequestList,
    AccessRequestStatusRead,
    AuthResponse,
    InviteAcceptInput,
    LoginInput,
    BootstrapAdminInput,
    UserRead,
)

DUMMY_PASSWORD_HASH = hash_password(new_bearer_token())


@dataclass(frozen=True, slots=True)
class AuthContext:
    user: User
    user_session: UserSession


@dataclass(frozen=True, slots=True)
class IssuedAuthentication:
    response: AuthResponse
    session_token: str


class AuthService:
    def __init__(self, session: AsyncSession, settings: Settings) -> None:
        self.session = session
        self.settings = settings
        self.auth = AuthRepository(session)
        self.requests = AccessRequestRepository(session)

    async def bootstrap_required(self) -> bool:
        return await self.auth.user_count() == 0

    async def bootstrap_admin(self, payload: BootstrapAdminInput) -> IssuedAuthentication:
        if await self.auth.user_count() != 0:
            raise ConflictError("initial administrator setup is already complete")
        username = payload.username.strip().lower()
        try:
            user = await self.auth.create_user(
                username=username,
                display_name=payload.display_name.strip(),
                password_hash=hash_password(payload.password),
                role="admin",
            )
            issued = await self._issue(user)
            await self.session.commit()
            return issued
        except IntegrityError as error:
            await self.session.rollback()
            raise ConflictError("initial administrator setup is already complete") from error

    async def login(self, payload: LoginInput) -> IssuedAuthentication:
        user = await self.auth.get_user_by_username(payload.username.strip().casefold())
        password_hash = user.password_hash if user is not None else DUMMY_PASSWORD_HASH
        password_matches = verify_password(payload.password, password_hash)
        if user is None or not user.is_active or not password_matches:
            raise AuthenticationError("invalid username or password")
        user.last_login_at = utc_now()
        issued = await self._issue(user)
        await self.session.commit()
        return issued

    async def resolve_session(self, session_token: str | None) -> AuthContext | None:
        if not session_token:
            return None
        user_session = await self.auth.get_session(hash_bearer_token(session_token))
        if user_session is None:
            return None
        now = utc_now()
        if ensure_utc(user_session.expires_at) <= now or not user_session.user.is_active:
            await self.auth.delete_session(user_session)
            return None
        user_session.last_seen_at = now
        return AuthContext(user=user_session.user, user_session=user_session)

    async def logout(self, context: AuthContext) -> None:
        await self.auth.delete_session(context.user_session)
        await self.session.commit()

    async def create_access_request(
        self,
        payload: AccessRequestCreate,
    ) -> AccessRequestCreated:
        status_code = new_bearer_token()
        access_request = await self.requests.create(
            name=payload.name,
            reason=payload.reason,
            public_code_hash=hash_bearer_token(status_code),
        )
        await self.session.commit()
        return AccessRequestCreated(
            request_id=access_request.id,
            status_code=status_code,
            status_path=f"/api/v1/access-requests/status/{status_code}",
            created_at=access_request.created_at,
        )

    async def access_request_status(self, status_code: str) -> AccessRequestStatusRead:
        access_request = await self.requests.get_by_public_code_hash(
            hash_bearer_token(status_code)
        )
        if access_request is None:
            raise NotFoundError("access request not found")
        invite = access_request.invite
        invite_available = (
            access_request.status == "approved"
            and invite is not None
            and invite.used_at is None
            and invite.revoked_at is None
            and ensure_utc(invite.expires_at) > utc_now()
        )
        return AccessRequestStatusRead(
            request_id=access_request.id,
            name=access_request.name,
            status=access_request.status,
            created_at=access_request.created_at,
            decided_at=access_request.decided_at,
            invite_token=status_code if invite_available else None,
            invite_expires_at=invite.expires_at if invite is not None else None,
        )

    async def list_access_requests(self, status_filter: str | None) -> AccessRequestList:
        return AccessRequestList(
            items=[
                self._admin_read(item)
                for item in await self.requests.list(status_filter)
            ]
        )

    async def approve_access_request(
        self,
        request_id: str,
        admin_user_id: str,
    ) -> AccessRequestDecision:
        access_request = await self._pending_request(request_id)
        now = utc_now()
        await self.requests.create_invite(
            access_request_id=access_request.id,
            token_hash=access_request.public_code_hash,
            expires_at=now + timedelta(hours=self.settings.auth_invite_hours),
            created_by_user_id=admin_user_id,
        )
        access_request.status = "approved"
        access_request.decided_at = now
        access_request.decided_by_user_id = admin_user_id
        await self.session.commit()
        return AccessRequestDecision(request=self._admin_read(access_request))

    async def reject_access_request(
        self,
        request_id: str,
        admin_user_id: str,
    ) -> AccessRequestDecision:
        access_request = await self._pending_request(request_id)
        access_request.status = "rejected"
        access_request.decided_at = utc_now()
        access_request.decided_by_user_id = admin_user_id
        await self.session.commit()
        return AccessRequestDecision(request=self._admin_read(access_request))

    async def accept_invite(self, payload: InviteAcceptInput) -> IssuedAuthentication:
        token_hash = hash_bearer_token(payload.token)
        invite = await self.requests.get_invite_by_token_hash(token_hash)
        now = utc_now()
        if (
            invite is None
            or invite.access_request.status != "approved"
            or invite.used_at is not None
            or invite.revoked_at is not None
            or ensure_utc(invite.expires_at) <= now
        ):
            raise NotFoundError("invite is invalid or expired")
        username = payload.username.strip().lower()
        if await self.auth.get_user_by_username(username.casefold()) is not None:
            raise ConflictError("username is already in use")
        try:
            user = await self.auth.create_user(
                username=username,
                display_name=invite.access_request.name,
                password_hash=hash_password(payload.password),
                role=invite.role,
            )
            invite.used_at = now
            invite.access_request.status = "claimed"
            invite.access_request.claimed_at = now
            issued = await self._issue(user)
            await self.session.commit()
            return issued
        except IntegrityError as error:
            await self.session.rollback()
            raise ConflictError("username is already in use") from error

    async def _issue(self, user: User) -> IssuedAuthentication:
        session_token = new_bearer_token()
        csrf_token = new_csrf_token()
        await self.auth.create_session(
            user_id=user.id,
            token_hash=hash_bearer_token(session_token),
            csrf_token=csrf_token,
            expires_at=utc_now() + timedelta(hours=self.settings.auth_session_hours),
        )
        return IssuedAuthentication(
            response=AuthResponse(user=UserRead.model_validate(user), csrf_token=csrf_token),
            session_token=session_token,
        )

    async def _pending_request(self, request_id: str) -> AccessRequest:
        access_request = await self.requests.get(request_id)
        if access_request is None:
            raise NotFoundError("access request not found")
        if access_request.status != "pending":
            raise ConflictError("access request is already resolved")
        return access_request

    @staticmethod
    def _admin_read(access_request: AccessRequest) -> AccessRequestAdminRead:
        return AccessRequestAdminRead.model_validate(access_request)
