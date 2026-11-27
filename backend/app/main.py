from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
import os
from pathlib import Path
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from fastapi import Depends, FastAPI, HTTPException, Response, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select, text
from sqlalchemy.orm import Session, sessionmaker

from .database import Base, Task, make_engine
from .priority import Priority, rules
from .schemas import TaskCreate, TaskPatch, TaskRead
from .tasks import new_task, task_view, update_task

Sort = Literal["score", "deadline", "created_at"]
DEFAULT_TIMEZONE = "Europe/Moscow"
DEFAULT_ORIGINS = "http://localhost:5173,http://127.0.0.1:5173"


def utc_now() -> datetime:
    return datetime.now(UTC)


def require_task(session: Session, task_id: int) -> Task:
    task = session.get(Task, task_id)
    if task is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Задача не найдена.")
    return task


def order_tasks(tasks: list[TaskRead], sort: Sort) -> list[TaskRead]:
    newest_first = sorted(tasks, key=lambda task: (task.created_at, task.id), reverse=True)
    if sort == "score":
        return sorted(newest_first, key=lambda task: task.score, reverse=True)
    if sort == "deadline":
        return sorted(newest_first, key=lambda task: task.effective_deadline or datetime.max.replace(tzinfo=UTC))
    return newest_first


def create_app(
    *,
    database_path: str | Path | None = None,
    clock: Callable[[], datetime] = utc_now,
    timezone_name: str | None = None,
) -> FastAPI:
    engine = make_engine(database_path)
    sessions = sessionmaker(engine, expire_on_commit=False)
    timezone = ZoneInfo(timezone_name or os.getenv("TODO_TIMEZONE", DEFAULT_TIMEZONE))

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        Base.metadata.create_all(engine)
        try:
            yield
        finally:
            engine.dispose()

    def get_session() -> Iterator[Session]:
        with sessions() as session:
            yield session

    def local_now() -> datetime:
        return clock().astimezone(timezone)

    app = FastAPI(title="Приоритеты", lifespan=lifespan)
    origins = os.getenv("TODO_CORS_ORIGINS", DEFAULT_ORIGINS)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[origin.strip() for origin in origins.split(",") if origin.strip()],
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Content-Type"],
    )

    @app.post("/api/tasks", status_code=status.HTTP_201_CREATED)
    def create_task(data: TaskCreate, session: Annotated[Session, Depends(get_session)]) -> TaskRead:
        now = local_now()
        task = new_task(data, now)
        session.add(task)
        session.commit()
        return task_view(task, now)

    @app.get("/api/tasks")
    def list_tasks(
        session: Annotated[Session, Depends(get_session)],
        done: bool | None = None,
        priority: Priority | None = None,
        sort: Sort = "score",
    ) -> list[TaskRead]:
        now = local_now()
        query = select(Task)
        if done is not None:
            query = query.where(Task.done == done)
        tasks = [task_view(task, now) for task in session.scalars(query)]
        if priority is not None:
            tasks = [task for task in tasks if task.priority == priority]
        return order_tasks(tasks, sort)

    @app.patch("/api/tasks/{task_id}")
    def patch_task(
        task_id: int, data: TaskPatch, session: Annotated[Session, Depends(get_session)]
    ) -> TaskRead:
        # Keep the text and its inferred deadline consistent across concurrent partial edits.
        session.execute(text("BEGIN IMMEDIATE"))
        task = require_task(session, task_id)
        now = local_now()
        update_task(task, data, now)
        session.commit()
        return task_view(task, now)

    @app.delete("/api/tasks/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
    def delete_task(task_id: int, session: Annotated[Session, Depends(get_session)]) -> Response:
        session.execute(text("BEGIN IMMEDIATE"))
        session.delete(require_task(session, task_id))
        session.commit()
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    @app.post("/api/tasks/{task_id}/recalculate")
    def recalculate_task(task_id: int, session: Annotated[Session, Depends(get_session)]) -> TaskRead:
        return task_view(require_task(session, task_id), local_now())

    @app.get("/api/priority/rules")
    def priority_rules() -> dict[str, object]:
        return rules()

    return app


app = create_app()
