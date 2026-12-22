"""Declaratieve basis voor alle SQLAlchemy-modellen.

Geldbedragen: gebruik altijd ``Money`` (NUMERIC(14, 2)), nooit Float.
"""

from decimal import Decimal
from typing import Annotated

from sqlalchemy import ForeignKey, MetaData, Numeric, text
from sqlalchemy.orm import DeclarativeBase, Mapped, declared_attr, mapped_column

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

Money = Annotated[Decimal, mapped_column(Numeric(14, 2))]


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


class TenantMixin:
    """Gegevens van één gezin. ``household_id`` vult de database zelf in uit de sessie
    (``SET app.household_id``, zie ``app/db/tenant.py``); Row Level Security laat enkel rijen
    van dat gezin zien."""

    @declared_attr
    def household_id(cls) -> Mapped[int]:  # noqa: N805
        return mapped_column(
            ForeignKey("households.id", ondelete="CASCADE"),
            index=True,
            server_default=text("app_current_household()"),
        )
