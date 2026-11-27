"""Add Russian examples without overwriting existing tasks."""

from datetime import datetime, timedelta
import os
from zoneinfo import ZoneInfo

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.database import Base, Task, make_engine
from app.main import DEFAULT_TIMEZONE
from app.schemas import TaskCreate
from app.tasks import new_task


def main() -> None:
    now = datetime.now(ZoneInfo(os.getenv("TODO_TIMEZONE", DEFAULT_TIMEZONE)))
    examples = [
        TaskCreate(title="СРОЧНО! Оплатить счёт", deadline=now - timedelta(days=1)),
        TaskCreate(title="Отправить отчёт прямо сейчас", description="Дедлайн сегодня."),
        TaskCreate(title="Подготовиться к собеседованию", description="Завтра до 18:00."),
        TaskCreate(title="Повторить билеты к экзамену", description="Письменная часть через 3 дня."),
        TaskCreate(title="Записаться к врачу", deadline=now + timedelta(days=6)),
        TaskCreate(title="Разобрать рабочие материалы"),
        TaskCreate(title="Оформить возврат", description="Закончить до пятницы."),
        TaskCreate(title="Посмотреть подборку книг", description="Не срочно, можно потом."),
        TaskCreate(title="Купить хлеб"),
    ]
    engine = make_engine()
    Base.metadata.create_all(engine)
    try:
        with Session(engine) as session:
            session.execute(text("BEGIN IMMEDIATE"))
            existing = set(session.scalars(select(Task.title)))
            added = [new_task(example, now) for example in examples if example.title not in existing]
            session.add_all(added)
            session.commit()
    finally:
        engine.dispose()
    print(f"Добавлено задач: {len(added)} из {len(examples)}.")


if __name__ == "__main__":
    main()
