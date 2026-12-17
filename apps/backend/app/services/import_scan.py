"""Importdetectie: nieuwe KBC-exports in de importmap automatisch inlezen.

- Enkel ``.csv``/``.txt`` direct in de map (geen submappen, geen verborgen bestanden).
- Een bestand wordt herkend aan zijn SHA-256: wat al eens is ingelezen (gelukt of mislukt)
  wordt niet opnieuw geprobeerd. Een aangepast bestand heeft een andere hash en wordt
  opnieuw ingelezen; dubbele verrichtingen worden dan overgeslagen.
- Bestanden die net gewijzigd zijn (nog aan het kopiëren) wachten tot de volgende scan.
- De map is read-only gemount: bestanden worden nooit verplaatst of verwijderd.
"""

import hashlib
import logging
import time
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.imports import get_adapter
from app.models import Import
from app.services.importer import import_file
from app.services.notifications import notify

logger = logging.getLogger(__name__)

EXTENSIONS = (".csv", ".txt")
SETTLE_SECONDS = 30


@dataclass
class ScanResult:
    imported: list[int] = field(default_factory=list)
    failed: list[int] = field(default_factory=list)
    skipped_known: int = 0
    skipped_other: int = 0

    def message(self) -> str:
        return (
            f"{len(self.imported)} nieuw bestand(en) ingelezen, {len(self.failed)} mislukt, "
            f"{self.skipped_known} al gekend"
        )


def candidate_files(directory: Path, now: float | None = None) -> tuple[list[Path], int]:
    """Bestanden die in aanmerking komen, en het aantal dat (nog) overgeslagen wordt."""
    now = time.time() if now is None else now
    limit = get_settings().financeos_max_upload_bytes
    files: list[Path] = []
    skipped = 0
    if not directory.is_dir():
        return files, skipped
    for path in sorted(directory.iterdir()):
        if path.name.startswith(".") or not path.is_file():
            continue
        if path.suffix.lower() not in EXTENSIONS:
            continue
        stat = path.stat()
        if stat.st_size == 0 or stat.st_size > limit or now - stat.st_mtime < SETTLE_SECONDS:
            skipped += 1
            continue
        files.append(path)
    return files, skipped


def scan_imports(
    session: Session, directory: Path | None = None, now: float | None = None
) -> ScanResult:
    directory = directory or Path(get_settings().financeos_import_dir)
    files, skipped = candidate_files(directory, now)
    result = ScanResult(skipped_other=skipped)
    adapter = get_adapter("kbc_csv")
    for path in files:
        data = path.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        known = session.scalar(select(Import.id).where(Import.file_sha256 == digest).limit(1))
        if known is not None:
            result.skipped_known += 1
            continue
        record = import_file(session, adapter, path.name, data)
        if record.status == "completed":
            result.imported.append(record.id)
            notify(
                session,
                "import_completed",
                "info",
                f"Nieuwe import: {record.rows_imported} verrichting(en)",
                f"{record.filename} automatisch ingelezen: {record.rows_imported} nieuw, "
                f"{record.rows_duplicate} dubbel.",
                link="/import",
                dedup_key=f"import:{record.id}",
            )
        else:
            result.failed.append(record.id)
            notify(
                session,
                "import_failed",
                "error",
                "Automatische import mislukt",
                f"{record.filename} bevat {len(record.errors)} fout(en) en werd niet ingelezen. "
                "Bekijk de details bij Importeren.",
                link="/import",
                dedup_key=f"import:{record.id}",
            )
        session.commit()
    logger.info(
        "Importscan: %d ingelezen, %d mislukt, %d gekend",
        len(result.imported),
        len(result.failed),
        result.skipped_known,
    )
    return result
