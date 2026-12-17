"""Fouten loggen zonder gegevens.

Foutboodschappen van de database of parser kunnen waarden bevatten (bv. ``DETAIL: Key
(...)=(...)`` bij PostgreSQL). Daarom loggen we enkel het fouttype en waar het gebeurde
(bestand, regel, functie): genoeg om te debuggen, zonder transactie- of rekeninggegevens.
"""

import traceback
from pathlib import Path

MAX_FRAMES = 8


def describe(exc: BaseException) -> str:
    frames = traceback.extract_tb(exc.__traceback__)[-MAX_FRAMES:]
    where = " <- ".join(f"{Path(f.filename).name}:{f.lineno} {f.name}" for f in reversed(frames))
    return f"{type(exc).__name__}" + (f" @ {where}" if where else "")
