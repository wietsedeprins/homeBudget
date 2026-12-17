"""Bestandsimport. Dit wijzigt enkel de lokale database, nooit iets bij de bank."""

from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.identifiers import MissingSecretKeyError
from app.db.session import get_session
from app.imports import get_adapter
from app.models import Import
from app.schemas.banking import ImportOut
from app.services.importer import import_file

router = APIRouter(prefix="/imports", tags=["imports"])

ALLOWED_EXTENSIONS = (".csv", ".txt")
SessionDep = Annotated[Session, Depends(get_session)]


@router.post("", response_model=ImportOut, status_code=status.HTTP_201_CREATED)
async def upload_import(
    session: SessionDep,
    file: Annotated[UploadFile, File(description="CSV-export uit KBC Touch")],
    provider: Annotated[str, Form()] = "kbc_csv",
) -> Import:
    try:
        adapter = get_adapter(provider)
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc

    if not (file.filename or "").lower().endswith(ALLOWED_EXTENSIONS):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Enkel .csv-bestanden zijn toegelaten")

    limit = get_settings().financeos_max_upload_bytes
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(
            status.HTTP_413_CONTENT_TOO_LARGE, f"Bestand groter dan {limit // 1024 // 1024} MB"
        )

    try:
        return import_file(session, adapter, file.filename, data)
    except MissingSecretKeyError as exc:
        session.rollback()
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "FINANCEOS_SECRET_KEY ontbreekt in de configuratie; import niet mogelijk",
        ) from exc


@router.get("", response_model=list[ImportOut])
def list_imports(session: SessionDep, limit: int = 50) -> list[Import]:
    limit = max(1, min(limit, 200))
    return list(session.scalars(select(Import).order_by(Import.id.desc()).limit(limit)))


@router.get("/{import_id}", response_model=ImportOut)
def get_import(import_id: int, session: SessionDep) -> Import:
    record = session.get(Import, import_id)
    if record is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Import niet gevonden")
    return record
