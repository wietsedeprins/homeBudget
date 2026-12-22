"""Verwerking na een import: categoriseren en terugkerende betalingen herkennen."""

import logging
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.analytics.categorization import categorize
from app.analytics.recurring import detect_recurring
from app.db.tenant import household_wide

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ProcessingResult:
    categorized_changed: int
    recurring_found: int


@household_wide
def process_all(session: Session) -> ProcessingResult:
    """Herbereken categorieën (niet-handmatige) en terugkerende reeksen, en commit.

    Volledig herberekenen houdt het resultaat deterministisch: na een nieuwe import kunnen
    bv. interne overschrijvingen naar een pas toegevoegde rekening herkend worden.
    """
    cat = categorize(session)
    recurring = detect_recurring(session)
    session.commit()
    logger.info(
        "Verwerking: %d categorie(ën) gewijzigd, %d terugkerende reeks(en)",
        cat.changed,
        len(recurring),
    )
    return ProcessingResult(cat.changed, len(recurring))
