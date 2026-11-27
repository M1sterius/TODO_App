from datetime import UTC, datetime
import os
from pathlib import Path

from sqlalchemy import DateTime, Enum, String, Text, create_engine
from sqlalchemy.engine import Engine, URL
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import TypeDecorator

from .priority import Priority


class UTCDateTime(TypeDecorator[datetime]):
    """Store UTC in SQLite, which has no native timezone-aware datetime."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: object) -> datetime | None:
        return value.astimezone(UTC).replace(tzinfo=None) if value is not None else None

    def process_result_value(self, value: datetime | None, dialect: object) -> datetime | None:
        return value.replace(tzinfo=UTC) if value is not None else None


class Base(DeclarativeBase):
    pass


class Task(Base):
    __tablename__ = "tasks"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime)
    deadline: Mapped[datetime | None] = mapped_column(UTCDateTime)
    inferred_deadline: Mapped[datetime | None] = mapped_column(UTCDateTime)
    done: Mapped[bool] = mapped_column(default=False)
    manual_priority: Mapped[Priority | None] = mapped_column(Enum(Priority, native_enum=False))


def make_engine(path: str | Path | None = None) -> Engine:
    default_path = Path(__file__).resolve().parents[1] / "todo.sqlite3"
    database_path = Path(path or os.getenv("TODO_DB_PATH", default_path)).expanduser().resolve()
    return create_engine(URL.create("sqlite+pysqlite", database=str(database_path)))
