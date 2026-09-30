from __future__ import annotations

from collections.abc import AsyncIterator
import hmac
from ipaddress import ip_address
import re
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AuthenticationError, AuthorizationError, ConflictError
from app.services.auth import AuthContext, AuthService


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    async with request.app.state.session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


SessionDependency = Annotated[AsyncSession, Depends(get_session)]


def current_network_id(request: Request) -> str | None:
    """The network being measured, or None when there is none to show.

    None covers both "network not recognised" and "recognised but not yet
    confirmed as the user's own" - in either case there is no data to serve.
    """
    return request.app.state.active_network.usable_id


NetworkIdDependency = Annotated[str | None, Depends(current_network_id)]


def require_network_id(request: Request) -> str:
    network_id = current_network_id(request)
    if network_id is None:
        raise ConflictError(
            "no trusted network is active; confirm the current network in Radar first"
        )
    return network_id


RequiredNetworkDependency = Annotated[str, Depends(require_network_id)]


def validate_request_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    if origin is not None and origin not in request.app.state.settings.cors_origins:
        raise AuthorizationError("origin not allowed")


def validate_snapshot_origin(request: Request) -> None:
    """Allow configured UI origins and a valid unpacked Chrome extension collector."""
    origin = request.headers.get("origin")
    if origin is None or origin in request.app.state.settings.cors_origins:
        return
    if re.fullmatch(request.app.state.settings.chrome_extension_origin_regex, origin):
        return
    raise AuthorizationError("origin not allowed")


def require_loopback(request: Request) -> None:
    host = request.client.host if request.client is not None else ""
    try:
        if ip_address(host).is_loopback:
            return
    except ValueError:
        pass
    raise AuthorizationError("initial setup is available only from this computer")


async def require_user(
    request: Request,
    session: SessionDependency,
) -> AuthContext:
    context = await AuthService(session, request.app.state.settings).resolve_session(
        request.cookies.get(request.app.state.settings.auth_cookie_name)
    )
    if context is None:
        raise AuthenticationError("authentication required")
    return context


UserDependency = Annotated[AuthContext, Depends(require_user)]


async def require_admin(context: UserDependency) -> AuthContext:
    if context.user.role != "admin":
        raise AuthorizationError("administrator access required")
    return context


AdminDependency = Annotated[AuthContext, Depends(require_admin)]


async def require_csrf(request: Request, context: UserDependency) -> AuthContext:
    validate_request_origin(request)
    provided = request.headers.get("x-csrf-token", "")
    if not provided or not hmac.compare_digest(provided, context.user_session.csrf_token):
        raise AuthorizationError("invalid CSRF token")
    return context


CsrfDependency = Annotated[AuthContext, Depends(require_csrf)]


async def require_admin_csrf(context: CsrfDependency) -> AuthContext:
    if context.user.role != "admin":
        raise AuthorizationError("administrator access required")
    return context


AdminCsrfDependency = Annotated[AuthContext, Depends(require_admin_csrf)]
