"""Keeps private repositories out of every read while the public mode is on.

One filter on the session covers all routes, including ones added later. Without it,
a database that was filled during private use would be readable by every visitor.
"""

from __future__ import annotations

from functools import lru_cache

from sqlalchemy import event, or_, select
from sqlalchemy.orm import Session, with_loader_criteria

from app.core.config import settings
from app.db.session import Base

INCLUDE_PRIVATE = {"include_private": True}


@lru_cache
def _criteria() -> tuple[object, ...]:
    from app.db.models import AuditLogEvent, Repository

    repositories = Repository.__table__
    public = select(repositories.c.id).where(repositories.c.is_private.isnot(True))
    rules: list[object] = [with_loader_criteria(Repository, Repository.is_private.isnot(True), include_aliases=True)]
    for mapper in Base.registry.mappers:
        column = getattr(mapper.class_, "repository_id", None)
        if column is None or mapper.class_ is Repository:
            continue
        visible = column.in_(public)
        # An audit event without a repository can still name one that was removed.
        rule = visible if mapper.class_ is AuditLogEvent else or_(column.is_(None), visible)
        rules.append(with_loader_criteria(mapper.class_, rule, include_aliases=True))
    return tuple(rules)


@event.listens_for(Session, "do_orm_execute")
def _hide_private_repositories(state) -> None:  # noqa: ANN001
    if settings.public_analysis_mode and state.is_select and not state.is_column_load and not state.execution_options.get("include_private"):
        state.statement = state.statement.options(*_criteria())
