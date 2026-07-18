from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..database import get_session
from ..deps import get_current_partner
from ..models import Partner
from ..schemas import PartnerOut, PartnerRegister, TokenOut
from ..security import create_access_token, hash_password, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=PartnerOut, status_code=status.HTTP_201_CREATED)
async def register(payload: PartnerRegister, session: AsyncSession = Depends(get_session)) -> Partner:
    existing = await session.scalar(select(Partner).where(Partner.email == payload.email))
    if existing:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Email already registered")

    partner = Partner(
        email=payload.email,
        hashed_password=hash_password(payload.password),
        company_name=payload.company_name,
        role="partner",
    )
    session.add(partner)
    await session.commit()
    await session.refresh(partner)
    return partner


@router.post("/token", response_model=TokenOut)
async def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    session: AsyncSession = Depends(get_session),
) -> TokenOut:
    partner = await session.scalar(select(Partner).where(Partner.email == form_data.username))
    if partner is None or not verify_password(form_data.password, partner.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    token = create_access_token(subject=str(partner.id), role=partner.role)
    return TokenOut(access_token=token)


@router.get("/me", response_model=PartnerOut)
async def me(partner: Partner = Depends(get_current_partner)) -> Partner:
    return partner
