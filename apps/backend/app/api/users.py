"""Gebruikers van het gezin en uitnodigingen (Sprint 11).

Iedereen in het gezin ziet wie er lid is; enkel beheerders nodigen uit, wijzigen rollen en
verwijderen gebruikers.
"""

from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import AdminUser, CurrentUser
from app.db.session import get_session
from app.services.households import (
    INVITE_DAYS,
    HouseholdError,
    create_invitation,
    list_invitations,
    list_users,
    remove_user,
    revoke_invitation,
    update_user,
)

router = APIRouter(prefix="/users", tags=["users"])
SessionDep = Annotated[Session, Depends(get_session)]
Role = Literal["admin", "member"]


class UserOut(BaseModel):
    id: int
    username: str
    role: Role
    member_id: int | None
    is_me: bool
    last_login_at: datetime | None


class UserPatch(BaseModel):
    role: Role | None = None
    # Weglaten = ongewijzigd; null = loskoppelen.
    member_id: int | None = None
    unlink_member: bool = False


class InvitationOut(BaseModel):
    id: int
    role: Role
    created_at: datetime
    expires_at: datetime


class InvitationCreate(BaseModel):
    role: Role = "member"


class InvitationCreated(InvitationOut):
    # Enkel nu getoond; de frontend maakt er een link /uitnodiging?token=… van.
    token: str
    valid_days: int


def _error(exc: HouseholdError) -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc))


@router.get("", response_model=list[UserOut])
def users(session: SessionDep, me: CurrentUser) -> list[UserOut]:
    return [
        UserOut(
            id=u.id,
            username=u.username,
            role=u.role,  # type: ignore[arg-type]
            member_id=u.member_id,
            is_me=u.id == me.id,
            last_login_at=u.last_login_at,
        )
        for u in list_users(session, me.household_id)
    ]


@router.patch("/{user_id}", response_model=UserOut)
def patch_user(user_id: int, body: UserPatch, session: SessionDep, admin: AdminUser) -> UserOut:
    member: int | None | bool = False
    if body.unlink_member:
        member = None
    elif body.member_id is not None:
        member = body.member_id
    try:
        user = update_user(session, admin, user_id, role=body.role, member_id=member)
    except HouseholdError as exc:
        raise _error(exc) from exc
    session.commit()
    return UserOut(
        id=user.id,
        username=user.username,
        role=user.role,  # type: ignore[arg-type]
        member_id=user.member_id,
        is_me=user.id == admin.id,
        last_login_at=user.last_login_at,
    )


@router.delete("/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(user_id: int, session: SessionDep, admin: AdminUser) -> Response:
    try:
        remove_user(session, admin, user_id)
    except HouseholdError as exc:
        raise _error(exc) from exc
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/invitations", response_model=list[InvitationOut])
def invitations(session: SessionDep, admin: AdminUser) -> list[InvitationOut]:
    return [
        InvitationOut(
            id=i.id,
            role=i.role,  # type: ignore[arg-type]
            created_at=i.created_at,
            expires_at=i.expires_at,
        )
        for i in list_invitations(session, admin.household_id)
    ]


@router.post("/invitations", response_model=InvitationCreated, status_code=status.HTTP_201_CREATED)
def invite(body: InvitationCreate, session: SessionDep, admin: AdminUser) -> InvitationCreated:
    try:
        token = create_invitation(session, admin, body.role)
    except HouseholdError as exc:
        raise _error(exc) from exc
    session.commit()
    created = list_invitations(session, admin.household_id)[-1]
    return InvitationCreated(
        id=created.id,
        role=created.role,  # type: ignore[arg-type]
        created_at=created.created_at,
        expires_at=created.expires_at,
        token=token,
        valid_days=INVITE_DAYS,
    )


@router.delete("/invitations/{invitation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_invitation(invitation_id: int, session: SessionDep, admin: AdminUser) -> Response:
    try:
        revoke_invitation(session, admin.household_id, invitation_id)
    except HouseholdError as exc:
        raise _error(exc) from exc
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
