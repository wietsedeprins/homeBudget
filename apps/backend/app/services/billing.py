"""Abonnementen (Sprint 12): plannen, proefperiode, limieten, Mollie en alleen-lezen.

Regels:
- Met ``FINANCEOS_BILLING=false`` (standaard) gelden geen limieten en geen betalingen.
- Het gezin van de uitbater (``FINANCEOS_OPERATOR_HOUSEHOLD``) en gezinnen zonder abonnement
  (aangemaakt via de CLI) betalen niet.
- Een nieuw gezin via registratie krijgt een proefperiode (``FINANCEOS_TRIAL_DAYS``).
- Na de proef of de betaalde periode volgt een respijt (``FINANCEOS_GRACE_DAYS``); daarna is het
  gezin **alleen-lezen**: lezen, exporteren en wissen blijft kunnen, nooit automatisch wissen.
- Bedragen exact (``Decimal``); FinanceOS bewaart geen betaalgegevens.
"""

import logging
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analytics.summaries import add_months
from app.core.config import get_settings
from app.core.safe_logging import describe
from app.db.session import household_session
from app.db.tenant import set_household
from app.models import Account, BillingEvent, Household, Invitation, Plan, Subscription, User
from app.services.mollie import MollieError, get_mollie

logger = logging.getLogger(__name__)
WEBHOOK_PATH = "/api/backend/billing/webhook/mollie"


class BillingError(ValueError):
    """Veilige Nederlandse boodschap."""


@dataclass(frozen=True)
class BillingState:
    enabled: bool  # gelden abonnementen voor dit gezin?
    plan: Plan | None
    status: str  # free | trialing | active | past_due | canceled | expired
    read_only: bool
    trial_ends_at: datetime | None
    current_period_end: datetime | None
    access_until: datetime | None  # einde van de periode + respijt


def _now(now: datetime | None) -> datetime:
    return now or datetime.now(UTC)


def subscription_for(session: Session, household_id: int) -> Subscription | None:
    return session.scalar(select(Subscription).where(Subscription.household_id == household_id))


def public_plans(session: Session) -> list[Plan]:
    return list(
        session.scalars(select(Plan).where(Plan.is_public.is_(True)).order_by(Plan.sort_order))
    )


def _managed(session: Session, household_id: int) -> Subscription | None:
    """Abonnement als dat voor dit gezin geldt, anders None (gratis/beheerd)."""
    settings = get_settings()
    if not settings.financeos_billing or household_id == settings.financeos_operator_household:
        return None
    return subscription_for(session, household_id)


def billing_state(session: Session, household_id: int, now: datetime | None = None) -> BillingState:
    sub = _managed(session, household_id)
    if sub is None:
        return BillingState(False, None, "free", False, None, None, None)
    now = _now(now)
    grace = timedelta(days=get_settings().financeos_grace_days)
    plan = session.get(Plan, sub.plan_code)
    if sub.status == "trialing":
        end = sub.trial_ends_at
    elif sub.status in ("active", "past_due", "canceled"):
        end = sub.current_period_end
    else:
        end = None
    access_until = end + grace if end is not None else None
    expired = access_until is None or now >= access_until
    status = "expired" if expired else sub.status
    if not expired and end is not None and now >= end and status in ("trialing", "active"):
        status = "past_due"  # periode voorbij, in respijt
    return BillingState(
        True, plan, status, expired, sub.trial_ends_at, sub.current_period_end, access_until
    )


def start_trial(session: Session, household_id: int, now: datetime | None = None) -> None:
    """Proefperiode voor een nieuw (geregistreerd) gezin; sessie staat op dat gezin. Commit niet."""
    if not get_settings().financeos_billing or subscription_for(session, household_id):
        return
    session.add(
        Subscription(
            household_id=household_id,
            plan_code="trial",
            status="trialing",
            trial_ends_at=_now(now) + timedelta(days=get_settings().financeos_trial_days),
        )
    )
    session.flush()


# --- Limieten ------------------------------------------------------------------------------


def _limits(session: Session, household_id: int) -> Plan | None:
    state = billing_state(session, household_id)
    return state.plan if state.enabled else None


def user_limit_error(session: Session, household_id: int, pending_invitations: bool) -> str | None:
    plan = _limits(session, household_id)
    if plan is None:
        return None
    users = (
        session.scalar(
            select(func.count()).select_from(User).where(User.household_id == household_id)
        )
        or 0
    )
    if pending_invitations:
        users += (
            session.scalar(
                select(func.count())
                .select_from(Invitation)
                .where(
                    Invitation.household_id == household_id,
                    Invitation.accepted_at.is_(None),
                    Invitation.expires_at > datetime.now(UTC),
                )
            )
            or 0
        )
    if users >= plan.max_users:
        return f"Je plan {plan.name} laat maximaal {plan.max_users} gebruikers toe."
    return None


def account_limit_error(session: Session, household_id: int, iban_hmacs: set[str]) -> str | None:
    """Fout als een import het maximum aantal rekeningen van het plan zou overschrijden."""
    plan = _limits(session, household_id)
    if plan is None or plan.max_accounts is None:
        return None
    existing = set(session.scalars(select(Account.iban_hmac)))  # RLS: enkel dit gezin
    total = len(existing | iban_hmacs)
    if total > plan.max_accounts and iban_hmacs - existing:
        return (
            f"Je plan {plan.name} laat maximaal {plan.max_accounts} rekeningen toe; "
            "kies een groter plan bij Abonnement."
        )
    return None


# --- Mollie --------------------------------------------------------------------------------


def _webhook_url() -> str:
    return get_settings().public_base_url + WEBHOOK_PATH


def _period_end(start: datetime) -> datetime:
    """Zelfde dag volgende maand (begrensd op het einde van de maand)."""
    first = add_months(date(start.year, start.month, 1), 1)
    following = add_months(first, 1)
    day = min(start.day, (following - timedelta(days=1)).day)
    return datetime.combine(date(first.year, first.month, day), time(), UTC)


def start_checkout(session: Session, household_id: int, admin: User, plan_code: str) -> str:
    """Eerste betaling bij Mollie starten (of het bedrag van een lopend abonnement wijzigen).

    Geeft de afreken-URL van Mollie terug (leeg bij een planwijziging zonder betaling).
    Commit niet.
    """
    sub = _managed(session, household_id)
    if sub is None:
        raise BillingError("Voor dit gezin zijn geen abonnementen nodig.")
    plan = session.get(Plan, plan_code)
    if plan is None or not plan.is_public:
        raise BillingError("Onbekend plan.")
    household = session.get(Household, household_id)
    mollie = get_mollie()
    try:
        if sub.mollie_subscription_id and sub.status == "active":
            if plan.max_accounts is not None:
                count = session.scalar(select(func.count()).select_from(Account)) or 0
                if count > plan.max_accounts:
                    raise BillingError(
                        f"Je hebt {count} rekeningen; {plan.name} laat er {plan.max_accounts} toe."
                    )
            mollie.update_subscription(
                sub.mollie_customer_id or "",
                sub.mollie_subscription_id,
                plan.price_month,
                plan.currency,
                f"FinanceOS {plan.name}",
            )
            sub.plan_code = plan.code
            return ""
        if not sub.mollie_customer_id:
            customer = mollie.create_customer(household.name if household else "Gezin", admin.email)
            sub.mollie_customer_id = customer["id"]
        payment = mollie.create_first_payment(
            sub.mollie_customer_id,
            plan.price_month,
            plan.currency,
            f"FinanceOS {plan.name} – eerste maand",
            get_settings().public_base_url + "/abonnement?betaling=klaar",
            _webhook_url(),
            {"household_id": household_id, "plan": plan.code},
        )
    except MollieError as exc:
        logger.warning("Mollie: afrekenen starten mislukt: %s", describe(exc))
        raise BillingError("De betaaldienst is niet bereikbaar. Probeer later opnieuw.") from exc
    sub.pending_plan_code = plan.code
    return payment["_links"]["checkout"]["href"]


def cancel(session: Session, household_id: int) -> None:
    """Opzeggen: geen nieuwe betalingen; toegang tot het einde van de periode (+ respijt)."""
    sub = _managed(session, household_id)
    if sub is None or sub.status not in ("active", "past_due"):
        raise BillingError("Er is geen lopend abonnement.")
    if sub.mollie_subscription_id and sub.mollie_customer_id:
        try:
            get_mollie().cancel_subscription(sub.mollie_customer_id, sub.mollie_subscription_id)
        except MollieError as exc:
            logger.warning("Mollie: opzeggen mislukt: %s", describe(exc))
            raise BillingError(
                "De betaaldienst is niet bereikbaar. Probeer later opnieuw."
            ) from exc
    sub.status = "canceled"
    sub.mollie_subscription_id = None


def _notify(household_id: int, key: str, title: str, body: str, severity: str = "info") -> None:
    from app.services.notifications import notify

    with household_session(household_id) as s:
        notify(s, "billing", severity, title, body, link="/abonnement", dedup_key=key)
        s.commit()


def handle_webhook(session: Session, payment_id: str, now: datetime | None = None) -> None:
    """Betaling opnieuw opvragen bij Mollie en het abonnement bijwerken (idempotent). Commit."""
    if not payment_id.startswith("tr_") or len(payment_id) > 40:
        return
    try:
        payment: dict[str, Any] = get_mollie().get_payment(payment_id)
    except MollieError as exc:
        logger.warning("Mollie: betaling opvragen mislukt: %s", describe(exc))
        raise
    metadata = payment.get("metadata") or {}
    customer = payment.get("customerId")
    try:
        household_id = int(metadata.get("household_id"))
    except (TypeError, ValueError):
        return
    set_household(session, household_id)  # RLS: enkel dat gezin
    sub = session.scalar(
        select(Subscription)
        .where(
            Subscription.household_id == household_id, Subscription.mollie_customer_id == customer
        )
        .with_for_update()
    )
    if sub is None:
        return
    status = str(payment.get("status", ""))
    recurring = bool(payment.get("subscriptionId"))
    kind = "recurring" if recurring else str(payment.get("sequenceType") or "oneoff")
    seen = session.scalar(
        select(BillingEvent.id).where(
            BillingEvent.provider_ref == payment_id, BillingEvent.status == status
        )
    )
    if seen is not None:
        return
    amount = payment.get("amount") or {}
    try:
        value = Decimal(str(amount.get("value", "0")))
    except InvalidOperation:
        value = Decimal("0")
    session.add(
        BillingEvent(
            household_id=household_id,
            provider_ref=payment_id,
            kind=kind[:20],
            status=status[:20],
            amount=value,
            currency=str(amount.get("currency", "EUR"))[:3],
        )
    )
    now = _now(now)
    if status == "paid" and recurring:
        start = max(now, sub.current_period_end or now)
        sub.current_period_end = _period_end(start)
        sub.status = "active"
        session.commit()
        _notify(
            household_id,
            f"billing:paid:{payment_id}",
            "Betaling ontvangen",
            "Bedankt! Je abonnement loopt verder.",
        )
        return
    if status == "paid" and kind == "first":
        plan = session.get(Plan, sub.pending_plan_code or str(metadata.get("plan", "")))
        if plan is None:
            session.commit()
            return
        sub.plan_code = plan.code
        sub.pending_plan_code = None
        sub.status = "active"
        sub.current_period_end = _period_end(now)
        try:
            created = get_mollie().create_subscription(
                customer,
                plan.price_month,
                plan.currency,
                f"FinanceOS {plan.name}",
                sub.current_period_end.date().isoformat(),
                _webhook_url(),
                {"household_id": household_id, "plan": plan.code},
            )
            sub.mollie_subscription_id = created["id"]
        except MollieError as exc:
            # De eerste maand is betaald; het terugkerende deel kan later opnieuw gestart worden.
            logger.warning("Mollie: abonnement aanmaken mislukt: %s", describe(exc))
        session.commit()
        _notify(
            household_id,
            f"billing:paid:{payment_id}",
            f"Abonnement {plan.name} actief",
            "Bedankt voor je betaling.",
        )
        return
    if status in ("failed", "expired", "canceled") and recurring:
        sub.status = "past_due"
        session.commit()
        _notify(
            household_id,
            f"billing:failed:{payment_id}",
            "Betaling mislukt",
            "De maandelijkse betaling is niet gelukt. Controleer je betaalgegevens bij "
            "Abonnement; je gegevens blijven bewaard.",
            "warning",
        )
        return
    session.commit()


def check_trial_ending(session: Session, household_id: int, now: datetime | None = None) -> int:
    """Melding 3 dagen voor het einde van de proef of de betaalde periode (dagelijkse controle)."""
    state = billing_state(session, household_id, now)
    if not state.enabled or state.status not in ("trialing", "past_due", "canceled"):
        return 0
    end = state.trial_ends_at if state.status == "trialing" else state.access_until
    if end is None or end - _now(now) > timedelta(days=3):
        return 0
    from app.services.notifications import notify

    created = notify(
        session,
        "billing",
        "warning",
        "Je proefperiode loopt af" if state.status == "trialing" else "Je abonnement loopt af",
        f"Op {end:%d/%m/%Y} wordt je gezin alleen-lezen. Kies een plan bij Abonnement.",
        link="/abonnement",
        dedup_key=f"billing:ending:{end:%Y-%m-%d}",
    )
    return 1 if created else 0
