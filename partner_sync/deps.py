from __future__ import annotations

import jwt as pyjwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.ext.asyncio import AsyncSession

from .database import get_session
from .models import Partner
from .security import decode_access_token

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/token")


async def get_current_partner(
    token: str = Depends(oauth2_scheme),
    session: AsyncSession = Depends(get_session),
) -> Partner:
    credentials_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = decode_access_token(token)
        partner_id = int(payload["sub"])
    except (pyjwt.PyJWTError, KeyError, ValueError):
        raise credentials_error

    partner = await session.get(Partner, partner_id)
    if partner is None:
        raise credentials_error
    return partner


async def require_internal_ops(partner: Partner = Depends(get_current_partner)) -> Partner:
    if partner.role != "internal_ops":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This endpoint requires an internal_ops account",
        )
    return partner


async def require_partner_role(partner: Partner = Depends(get_current_partner)) -> Partner:
    if partner.role != "partner":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This endpoint requires a partner account",
        )
    return partner
