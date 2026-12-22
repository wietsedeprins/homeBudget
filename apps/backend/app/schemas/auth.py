from typing import Annotated, Literal

from pydantic import BaseModel, StringConstraints

Username = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=50, pattern=r"^\S+$")
]


class Credentials(BaseModel):
    username: Username
    password: Annotated[str, StringConstraints(min_length=1, max_length=200)]


class AuthStatus(BaseModel):
    setup_required: bool
    authenticated: bool
    username: str | None = None
    # Sprint 11: gezin en rol van de aangemelde gebruiker.
    user_id: int | None = None
    household_name: str | None = None
    role: Literal["admin", "member"] | None = None
    member_id: int | None = None


InviteToken = Annotated[str, StringConstraints(min_length=10, max_length=100)]


class InvitationInfo(BaseModel):
    household_name: str
    role: Literal["admin", "member"]


class AcceptInvitation(Credentials):
    token: InviteToken
