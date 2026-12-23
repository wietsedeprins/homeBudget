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
    # Sprint 12.
    registration_open: bool = False
    email: str | None = None
    email_verified: bool = False
    two_factor_enabled: bool = False
    # Beheerder in de publieke modus zonder tweestapsverificatie: beheeracties geblokkeerd.
    two_factor_setup_required: bool = False
    # Wachtwoord klopt, tweede stap nodig: ``challenge`` meesturen naar /auth/login/totp.
    two_factor_pending: bool = False
    challenge: str | None = None
    read_only: bool = False


InviteToken = Annotated[str, StringConstraints(min_length=10, max_length=100)]


Email = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=254)]
Token = Annotated[str, StringConstraints(min_length=10, max_length=100)]
Password = Annotated[str, StringConstraints(min_length=1, max_length=200)]


class Registration(BaseModel):
    household_name: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)
    ]
    username: Username
    email: Email
    password: Password
    accept_terms: bool


class EmailIn(BaseModel):
    email: Email


class TokenIn(BaseModel):
    token: Token


class ResetPassword(BaseModel):
    token: Token
    password: Password


class TotpLogin(BaseModel):
    challenge: Token
    code: Annotated[str, StringConstraints(strip_whitespace=True, min_length=6, max_length=20)]


class Message(BaseModel):
    message: str


class InvitationInfo(BaseModel):
    household_name: str
    role: Literal["admin", "member"]


class AcceptInvitation(Credentials):
    token: InviteToken
