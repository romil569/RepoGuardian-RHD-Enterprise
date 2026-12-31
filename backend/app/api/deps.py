from __future__ import annotations

import re

from fastapi import Depends, Header, HTTPException
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import Repository
from app.db.session import get_db


def repository_or_404(db: Session, repository_id: int) -> Repository:
    repo = db.get(Repository, repository_id)
    if not repo:
        raise HTTPException(status_code=404, detail="Repository not found")
    return repo


def require_repository(repository_id: int, db: Session = Depends(get_db)) -> Repository:
    return repository_or_404(db, repository_id)


def client_id(x_repoguardian_client: str | None = Header(default=None)) -> str | None:
    """A random id the browser makes for itself. It separates visitors; it is not a login."""
    return x_repoguardian_client if x_repoguardian_client and re.fullmatch(r"[A-Za-z0-9-]{16,64}", x_repoguardian_client) else None


def block_in_public_mode() -> None:
    if settings.public_analysis_mode:
        raise HTTPException(status_code=403, detail="This public deployment is read-only")
