"""Gegevensbeheer: enkel de lokale database, nooit iets bij de bank.

Wissen van een rekening of van alle gegevens vraagt het wachtwoord opnieuw; een import
ongedaan maken niet (die kan je opnieuw importeren). Deze acties zijn voor beheerders van het
gezin; "alles wissen" en een import ongedaan maken gelden voor het hele gezin, ook voor
privé-rekeningen. Een export bevat enkel wat de gebruiker mag zien.
"""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.api.deps import AdminUser
from app.api.scope import OptionalScopeDep
from app.core.passwords import verify_password
from app.db.session import get_session
from app.db.tenant import all_accounts
from app.models import AuditLog, User
from app.schemas.data_admin import DeleteResultOut, PasswordConfirm, WipeIn
from app.services.data_admin import delete_account, export_csv, undo_import, wipe_bank_data

router = APIRouter(prefix="/data", tags=["data"])
SessionDep = Annotated[Session, Depends(get_session)]


def _check_password(session: Session, user: User, password: str, action: str) -> None:
    if not verify_password(password, user.password_hash):
        session.add(AuditLog(action="confirm_failed", entity="system", details={"action": action}))
        session.commit()
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Wachtwoord klopt niet.")


@router.post("/imports/{import_id}/undo", response_model=DeleteResultOut)
def undo(import_id: int, session: SessionDep, _admin: AdminUser) -> DeleteResultOut:
    with all_accounts(session):
        result = undo_import(session, import_id)
    if result is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Import niet gevonden.")
    return DeleteResultOut(**vars(result))


@router.post("/accounts/{account_id}/delete", response_model=DeleteResultOut)
def remove_account(
    account_id: int, body: PasswordConfirm, session: SessionDep, user: AdminUser
) -> DeleteResultOut:
    _check_password(session, user, body.password, "account_delete")
    result = delete_account(session, account_id)
    if result is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Rekening niet gevonden.")
    return DeleteResultOut(**vars(result))


@router.post("/wipe", response_model=DeleteResultOut)
def wipe(body: WipeIn, session: SessionDep, user: AdminUser) -> DeleteResultOut:
    _check_password(session, user, body.password, "wipe")
    with all_accounts(session):
        return DeleteResultOut(**vars(wipe_bank_data(session)))


@router.get("/export/transactions", response_class=Response)
def export_transactions(
    session: SessionDep,
    scope: OptionalScopeDep,
    date_from: Annotated[date | None, Query()] = None,
    date_to: Annotated[date | None, Query()] = None,
) -> Response:
    content, _count = export_csv(session, scope, date_from, date_to)
    return Response(
        content=content.encode("utf-8"),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": 'attachment; filename="financeos-verrichtingen.csv"',
            "Cache-Control": "no-store",
        },
    )
