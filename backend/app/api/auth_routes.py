from __future__ import annotations

import asyncio
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Path, Query, Request, Response, status

from app.api.dependencies import (
    AdminCsrfDependency,
    AdminDependency,
    CsrfDependency,
    SessionDependency,
    UserDependency,
    require_loopback,
    validate_request_origin,
)
from app.schemas.auth import (
    AccessRequestCreate,
    AccessRequestCreated,
    AccessRequestDecision,
    AccessRequestList,
    AccessRequestStatusRead,
    AuthResponse,
    BootstrapAdminInput,
    BootstrapStatusRead,
    InviteAcceptInput,
    LoginInput,
    UserRead,
)
from app.services.auth import AuthService, IssuedAuthentication

router = APIRouter(prefix="/api/v1")


def _client_key(request: Request, scope: str) -> str:
    host = request.client.host if request.client is not None else "unknown"
    return f"{scope}:{host}"


async def _rate_limit(
    request: Request,
    scope: str,
    *,
    limit: int,
    window_seconds: int,
) -> None:
    await request.app.state.rate_limiter.check(
        _client_key(request, scope),
        limit=limit,
        window_seconds=window_seconds,
    )


def _set_session_cookie(
    response: Response,
    request: Request,
    authentication: IssuedAuthentication,
) -> None:
    settings = request.app.state.settings
    response.set_cookie(
        key=settings.auth_cookie_name,
        value=authentication.session_token,
        max_age=settings.auth_session_hours * 60 * 60,
        httponly=True,
        secure=settings.auth_cookie_secure,
        samesite="strict",
        path="/api/v1",
    )


@router.get("/auth/bootstrap/status", response_model=BootstrapStatusRead)
async def bootstrap_status(
    request: Request,
    session: SessionDependency,
) -> BootstrapStatusRead:
    require_loopback(request)
    return BootstrapStatusRead(
        bootstrap_required=await AuthService(
            session,
            request.app.state.settings,
        ).bootstrap_required()
    )


@router.post(
    "/auth/bootstrap",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
)
async def bootstrap_admin(
    payload: BootstrapAdminInput,
    request: Request,
    response: Response,
    session: SessionDependency,
) -> AuthResponse:
    require_loopback(request)
    validate_request_origin(request)
    await _rate_limit(request, "bootstrap", limit=5, window_seconds=600)
    lock: asyncio.Lock = request.app.state.bootstrap_lock
    async with lock:
        authentication = await AuthService(
            session,
            request.app.state.settings,
        ).bootstrap_admin(payload)
    _set_session_cookie(response, request, authentication)
    return authentication.response


@router.post("/auth/login", response_model=AuthResponse)
async def login(
    payload: LoginInput,
    request: Request,
    response: Response,
    session: SessionDependency,
) -> AuthResponse:
    validate_request_origin(request)
    await _rate_limit(request, "login", limit=10, window_seconds=600)
    authentication = await AuthService(session, request.app.state.settings).login(payload)
    _set_session_cookie(response, request, authentication)
    return authentication.response


@router.get("/auth/me", response_model=AuthResponse)
async def me(context: UserDependency) -> AuthResponse:
    return AuthResponse(
        user=UserRead.model_validate(context.user),
        csrf_token=context.user_session.csrf_token,
    )


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    request: Request,
    session: SessionDependency,
    context: CsrfDependency,
) -> Response:
    await AuthService(session, request.app.state.settings).logout(context)
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    response.delete_cookie(
        request.app.state.settings.auth_cookie_name,
        path="/api/v1",
        secure=request.app.state.settings.auth_cookie_secure,
        httponly=True,
        samesite="strict",
    )
    return response


@router.post(
    "/access-requests",
    response_model=AccessRequestCreated,
    status_code=status.HTTP_201_CREATED,
)
async def create_access_request(
    payload: AccessRequestCreate,
    request: Request,
    session: SessionDependency,
) -> AccessRequestCreated:
    validate_request_origin(request)
    await _rate_limit(request, "access-request", limit=5, window_seconds=600)
    return await AuthService(session, request.app.state.settings).create_access_request(payload)


@router.get(
    "/access-requests/status/{status_code}",
    response_model=AccessRequestStatusRead,
)
async def access_request_status(
    status_code: Annotated[str, Path(min_length=32, max_length=128)],
    request: Request,
    session: SessionDependency,
) -> AccessRequestStatusRead:
    await _rate_limit(request, "access-status", limit=60, window_seconds=60)
    return await AuthService(session, request.app.state.settings).access_request_status(
        status_code
    )


@router.get("/admin/access-requests", response_model=AccessRequestList)
async def list_access_requests(
    request: Request,
    session: SessionDependency,
    _admin: AdminDependency,
    status_filter: Annotated[
        Literal["pending", "approved", "rejected", "claimed"] | None,
        Query(),
    ] = None,
) -> AccessRequestList:
    return await AuthService(session, request.app.state.settings).list_access_requests(
        status_filter
    )


@router.post(
    "/admin/access-requests/{request_id}/approve",
    response_model=AccessRequestDecision,
)
async def approve_access_request(
    request_id: UUID,
    request: Request,
    session: SessionDependency,
    admin: AdminCsrfDependency,
) -> AccessRequestDecision:
    return await AuthService(session, request.app.state.settings).approve_access_request(
        str(request_id),
        admin.user.id,
    )


@router.post(
    "/admin/access-requests/{request_id}/reject",
    response_model=AccessRequestDecision,
)
async def reject_access_request(
    request_id: UUID,
    request: Request,
    session: SessionDependency,
    admin: AdminCsrfDependency,
) -> AccessRequestDecision:
    return await AuthService(session, request.app.state.settings).reject_access_request(
        str(request_id),
        admin.user.id,
    )


@router.post("/auth/invites/accept", response_model=AuthResponse)
async def accept_invite(
    payload: InviteAcceptInput,
    request: Request,
    response: Response,
    session: SessionDependency,
) -> AuthResponse:
    validate_request_origin(request)
    await _rate_limit(request, "invite", limit=10, window_seconds=600)
    authentication = await AuthService(session, request.app.state.settings).accept_invite(payload)
    _set_session_cookie(response, request, authentication)
    return authentication.response
