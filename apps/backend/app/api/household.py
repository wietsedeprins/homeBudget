"""Gezin: gezinsleden beheren en gezinsanalyses (enkel lezen van bankgegevens)."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.analytics.household import household_categories, household_overview, joint_split
from app.analytics.summaries import parse_month
from app.api.deps import AdminUser
from app.core.identifiers import iban_hmac, is_valid_iban, normalize_iban
from app.core.masking import mask_iban
from app.db.session import get_session
from app.db.tenant import all_accounts
from app.models import Account, AuditLog, HouseholdMember, HouseholdMemberIban
from app.schemas.finance import MonthStr
from app.schemas.household import (
    GroupRef,
    HouseholdCategoriesOut,
    HouseholdOut,
    HouseholdOverviewOut,
    MemberIbanIn,
    MemberIbanOut,
    MemberIn,
    MemberOut,
    MemberUpdate,
    SettingsIn,
    SplitReportOut,
)
from app.services.households import household_settings

router = APIRouter(prefix="/household", tags=["household"])
SessionDep = Annotated[Session, Depends(get_session)]
MonthQuery = Annotated[MonthStr | None, Query(description="Maand als JJJJ-MM")]
MonthsQuery = Annotated[int, Query(ge=1, le=24)]


def _month(value: str | None) -> date | None:
    return parse_month(value) if value else None


def _household(session: Session) -> HouseholdOut:
    settings = household_settings(session)
    members = list(session.scalars(select(HouseholdMember).order_by(HouseholdMember.id)))
    # Enkel ids van zichtbare rekeningen (privé-rekeningen van anderen niet).
    accounts = session.execute(
        select(Account.owner_member_id, Account.id)
        .where(Account.owner_member_id.is_not(None))
        .order_by(Account.id)
    ).all()
    ibans = list(session.scalars(select(HouseholdMemberIban).order_by(HouseholdMemberIban.id)))
    return HouseholdOut(
        split_mode=settings.split_mode,  # type: ignore[arg-type]
        members=[
            MemberOut(
                id=m.id,
                name=m.name,
                split_percent=m.split_percent,
                account_ids=[aid for owner, aid in accounts if owner == m.id],
                ibans=[
                    MemberIbanOut(id=i.id, iban_masked=i.iban_masked)
                    for i in ibans
                    if i.member_id == m.id
                ],
            )
            for m in members
        ],
    )


def _commit_unique(session: Session) -> None:
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Die naam bestaat al.") from exc


@router.get("", response_model=HouseholdOut)
def get_household(session: SessionDep) -> HouseholdOut:
    return _household(session)


@router.patch("/settings", response_model=HouseholdOut)
def update_settings(body: SettingsIn, session: SessionDep, _admin: AdminUser) -> HouseholdOut:
    settings = household_settings(session)
    settings.split_mode = body.split_mode
    session.commit()
    return _household(session)


@router.post("/members", response_model=HouseholdOut, status_code=status.HTTP_201_CREATED)
def create_member(body: MemberIn, session: SessionDep, _admin: AdminUser) -> HouseholdOut:
    session.add(HouseholdMember(name=body.name, split_percent=body.split_percent))
    _commit_unique(session)
    return _household(session)


@router.patch("/members/{member_id}", response_model=HouseholdOut)
def update_member(
    member_id: int, body: MemberUpdate, session: SessionDep, _admin: AdminUser
) -> HouseholdOut:
    member = session.get(HouseholdMember, member_id)
    if member is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Gezinslid niet gevonden.")
    changes = body.model_dump(exclude_unset=True)
    if changes.get("name") is None:
        changes.pop("name", None)
    for key, value in changes.items():
        setattr(member, key, value)
    _commit_unique(session)
    return _household(session)


@router.delete("/members/{member_id}", response_model=HouseholdOut)
def delete_member(member_id: int, session: SessionDep, _admin: AdminUser) -> HouseholdOut:
    """Rekeningen blijven bestaan maar zijn daarna niet meer toegewezen."""
    member = session.get(HouseholdMember, member_id)
    if member is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Gezinslid niet gevonden.")
    session.delete(member)
    session.commit()
    return _household(session)


@router.post("/members/{member_id}/ibans", response_model=HouseholdOut, status_code=201)
def add_member_iban(
    member_id: int, body: MemberIbanIn, session: SessionDep, _admin: AdminUser
) -> HouseholdOut:
    """Het volledige nummer wordt enkel in het geheugen gebruikt: opslag als HMAC + gemaskeerd."""
    if session.get(HouseholdMember, member_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Gezinslid niet gevonden.")
    iban = normalize_iban(body.iban)
    if not is_valid_iban(iban):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Ongeldig rekeningnummer.")
    key = iban_hmac(iban)
    if session.scalar(select(Account.id).where(Account.iban_hmac == key)) is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Deze rekening staat al in FinanceOS; kies het gezinslid bij Rekeningen.",
        )
    session.add(
        HouseholdMemberIban(member_id=member_id, iban_hmac=key, iban_masked=mask_iban(iban))
    )
    session.add(
        AuditLog(action="member_iban_added", entity="household_member", entity_id=member_id)
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Dit rekeningnummer is al aan een gezinslid gekoppeld."
        ) from exc
    return _household(session)


@router.delete("/members/{member_id}/ibans/{iban_id}", response_model=HouseholdOut)
def remove_member_iban(
    member_id: int, iban_id: int, session: SessionDep, _admin: AdminUser
) -> HouseholdOut:
    record = session.get(HouseholdMemberIban, iban_id)
    if record is None or record.member_id != member_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Rekeningnummer niet gevonden.")
    session.delete(record)
    session.commit()
    return _household(session)


@router.get("/overview", response_model=HouseholdOverviewOut)
def overview(session: SessionDep, month: MonthQuery = None) -> HouseholdOverviewOut:
    with all_accounts(session):  # aggregaten per gezinslid, ook van privé-rekeningen
        return HouseholdOverviewOut.model_validate(household_overview(session, _month(month)))


@router.get("/categories", response_model=HouseholdCategoriesOut)
def categories(
    session: SessionDep, month: MonthQuery = None, months: MonthsQuery = 12
) -> HouseholdCategoriesOut:
    with all_accounts(session):
        report = household_categories(session, _month(month), months)
    return HouseholdCategoriesOut(
        months=report.months,
        currency=report.currency,
        groups=[GroupRef(key=k, label=label) for k, label in report.groups],
        categories=report.categories,  # type: ignore[arg-type]
        monthly_totals=report.monthly_totals,
        total=report.total,
    )


@router.get("/split", response_model=SplitReportOut)
def split(
    session: SessionDep, month: MonthQuery = None, months: MonthsQuery = 12
) -> SplitReportOut:
    with all_accounts(session):
        return SplitReportOut.model_validate(joint_split(session, _month(month), months))
