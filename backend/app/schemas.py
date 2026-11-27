from datetime import datetime
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, StringConstraints, field_validator, model_validator

from .priority import Priority, PrioritySource

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, max_length=5000)]


class TaskFields(BaseModel):
    model_config = ConfigDict(extra="forbid")

    description: Description | None = None
    deadline: datetime | None = None
    priority_source: PrioritySource | None = None
    priority: Priority | None = None

    @field_validator("deadline", mode="before")
    @classmethod
    def deadline_must_be_iso_datetime(cls, value: object) -> object:
        if value is not None and not isinstance(value, datetime):
            if not isinstance(value, str) or len(value) < 16 or value[10:11] not in {"T", "t", " "}:
                raise ValueError("Укажите дедлайн в формате ISO 8601 с датой и временем.")
        return value

    @model_validator(mode="after")
    def validate_priority(self) -> Self:
        if self.priority_source == PrioritySource.MANUAL and self.priority is None:
            raise ValueError("Выберите ручной приоритет.")
        if self.priority_source == PrioritySource.AUTO and self.priority is not None:
            raise ValueError("Для автоматического режима уберите ручной приоритет.")
        return self


class TaskCreate(TaskFields):
    title: Title


class TaskPatch(TaskFields):
    title: Title | None = None
    done: bool | None = None

    @model_validator(mode="after")
    def validate_changed_fields(self) -> Self:
        if not self.model_fields_set:
            raise ValueError("Передайте хотя бы одно поле для изменения.")
        for field in ("title", "done"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"Поле {field} не может быть null.")
        return self


class SignalRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    rule: str
    points: int
    detail: str


class TaskRead(BaseModel):
    id: int
    title: str
    description: str | None
    created_at: datetime
    deadline: datetime | None
    effective_deadline: datetime | None
    done: bool
    priority: Priority
    priority_source: PrioritySource
    priority_explanation: list[SignalRead]
    score: int
