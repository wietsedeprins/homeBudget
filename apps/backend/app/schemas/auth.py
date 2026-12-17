from typing import Annotated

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
