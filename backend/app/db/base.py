"""Declarative model base.

Phase 0 intentionally declares no business tables: the relational schema is
defined by DOC-06 and will be created by Migration 001 in a later task. Alembic's
`target_metadata` points here so that autogeneration works once models exist.

The naming convention is fixed now because index and constraint names become
part of the migration history; changing it later would force a rewrite.
"""

from __future__ import annotations

from sqlalchemy import MetaData
from sqlalchemy.orm import DeclarativeBase

NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_name)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Shared declarative base for all Synaptix ORM models."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)
