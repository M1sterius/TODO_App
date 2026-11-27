from datetime import UTC, datetime

from .database import Task
from .priority import PrioritySource, assess, infer_deadline
from .schemas import SignalRead, TaskCreate, TaskPatch, TaskRead


def local_deadline(deadline: datetime | None, now: datetime) -> datetime | None:
    if deadline is None:
        return None
    return deadline if deadline.tzinfo is not None else deadline.replace(tzinfo=now.tzinfo)


def new_task(data: TaskCreate, now: datetime) -> Task:
    return Task(
        title=data.title,
        description=data.description or None,
        created_at=now,
        deadline=local_deadline(data.deadline, now),
        inferred_deadline=infer_deadline(data.title, data.description, reference=now),
        done=False,
        manual_priority=data.priority,
    )


def update_task(task: Task, data: TaskPatch, now: datetime) -> None:
    old_text = (task.title, task.description)

    if data.title is not None:
        task.title = data.title
    if "description" in data.model_fields_set:
        task.description = data.description or None
    if (task.title, task.description) != old_text:
        task.inferred_deadline = infer_deadline(task.title, task.description, reference=now)

    if "deadline" in data.model_fields_set:
        task.deadline = local_deadline(data.deadline, now)
    if data.done is not None:
        task.done = data.done
    if data.priority_source == PrioritySource.AUTO:
        task.manual_priority = None
    elif data.priority is not None:
        task.manual_priority = data.priority


def task_view(task: Task, now: datetime) -> TaskRead:
    effective_deadline = task.deadline or task.inferred_deadline
    result = assess(
        task.title,
        task.description,
        now=now,
        deadline=effective_deadline,
        manual_priority=task.manual_priority,
    )

    return TaskRead(
        id=task.id,
        title=task.title,
        description=task.description,
        created_at=task.created_at.astimezone(UTC),
        deadline=task.deadline.astimezone(UTC) if task.deadline else None,
        effective_deadline=effective_deadline.astimezone(UTC) if effective_deadline else None,
        done=task.done,
        priority=result.priority,
        priority_source=result.source,
        priority_explanation=[SignalRead.model_validate(signal) for signal in result.signals],
        score=result.score,
    )

