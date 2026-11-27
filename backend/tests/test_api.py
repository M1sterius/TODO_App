from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from app.main import create_app


@dataclass
class Clock:
    now: datetime = datetime(2026, 11, 23, 7, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now


@pytest.fixture
def api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[tuple[TestClient, Clock]]:
    monkeypatch.delenv("TODO_CORS_ORIGINS", raising=False)
    clock = Clock()
    application = create_app(database_path=tmp_path / "test.sqlite3", clock=clock, timezone_name="Europe/Moscow")
    with TestClient(application) as client:
        yield client, clock


def test_create_computes_and_explains_priority(api: tuple[TestClient, Clock]) -> None:
    client, _ = api
    response = client.post("/api/tasks", json={"title": "Срочно оплатить счёт", "description": "Сегодня"})
    assert response.status_code == 201
    task = response.json()
    assert task["priority"] == "critical"
    assert task["priority_source"] == "auto"
    assert task["score"] == 88
    assert task["deadline"] is None and task["effective_deadline"].startswith("2026-11-23")
    assert sum(item["points"] for item in task["priority_explanation"]) == 88


def test_age_updates_filter_and_score_sort(api: tuple[TestClient, Clock]) -> None:
    client, clock = api
    soon = client.post("/api/tasks", json={"title": "Отправить пакет", "description": "Через 3 дня"}).json()
    client.post("/api/tasks", json={"title": "Срочно оплатить счёт"})
    assert soon["priority"] == "medium"
    assert [item["id"] for item in client.get("/api/tasks", params={"sort": "score"}).json()][-1] == soon["id"]

    clock.now += timedelta(days=4)
    filtered = client.get("/api/tasks", params={"priority": "high", "sort": "score"}).json()
    assert [item["score"] for item in filtered] == [80, 58]
    assert filtered[0]["effective_deadline"] == soon["effective_deadline"]

    task = client.patch(f"/api/tasks/{soon['id']}", json={"done": True}).json()
    assert task["effective_deadline"] == soon["effective_deadline"]
    assert client.get("/api/tasks", params={"done": True}).json()[0]["id"] == soon["id"]


def test_manual_override_survives_edits_and_recalculation(api: tuple[TestClient, Clock]) -> None:
    client, _ = api
    task = client.post("/api/tasks", json={"title": "Купить хлеб", "priority": "low"}).json()
    url = f"/api/tasks/{task['id']}"
    edited = client.patch(url, json={"title": "Срочно оплатить счёт сегодня"}).json()
    assert edited["score"] == 88
    assert edited["priority"] == "low" and edited["priority_source"] == "manual"
    assert client.post(f"{url}/recalculate").json()["priority"] == "low"
    automatic = client.patch(url, json={"priority_source": "auto"}).json()
    assert automatic["priority"] == "critical" and automatic["priority_source"] == "auto"
    assert client.delete(url).status_code == 204
    assert client.delete(url).status_code == 404
    assert client.post(f"{url}/recalculate").status_code == 404


def test_explicit_deadline_overrides_text_and_can_be_cleared(api: tuple[TestClient, Clock]) -> None:
    client, _ = api
    task = client.post(
        "/api/tasks", json={"title": "Сдать через 3 дня", "deadline": "2026-11-23T18:00"},
    ).json()
    assert task["deadline"] == task["effective_deadline"] == "2026-11-23T15:00:00Z"
    updated = client.patch(f"/api/tasks/{task['id']}", json={"deadline": None}).json()
    assert updated["deadline"] is None and updated["effective_deadline"].startswith("2026-11-26")


def test_deadline_sort_validation_and_cors(api: tuple[TestClient, Clock]) -> None:
    client, _ = api
    titles = ["Купить хлеб", "Сдать завтра", "Проверить сегодня"]
    for title in titles:
        assert client.post("/api/tasks", json={"title": title}).status_code == 201
    deadline_order = client.get("/api/tasks", params={"sort": "deadline"}).json()
    assert [task["title"] for task in deadline_order] == list(reversed(titles))
    assert client.get("/api/tasks", params={"sort": "wrong"}).status_code == 422
    assert client.post("/api/tasks", json={"title": "    "}).status_code == 422
    assert client.post("/api/tasks", json={"title": "Тест", "deadline": 12345}).status_code == 422
    assert client.post("/api/tasks", json={"title": "Тест", "priority_source": "manual"}).status_code == 422
    assert client.patch("/api/tasks/1", json={"title": None}).status_code == 422
    assert client.patch("/api/tasks/1", json={}).status_code == 422
    assert client.get("/api/priority/rules").json()["style"]["caps"] == 3
    cors = client.options("/api/tasks", headers={
        "Origin": "http://localhost:5173",
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type",
    })
    assert cors.status_code == 200
    assert cors.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_text_edit_reanchors_relative_deadline(api: tuple[TestClient, Clock]) -> None:
    client, clock = api
    task = client.post("/api/tasks", json={"title": "Собрать данные через 3 дня"}).json()
    assert task["effective_deadline"].startswith("2026-11-26")
    url = f"/api/tasks/{task['id']}"

    clock.now += timedelta(days=2)
    assert client.post(f"{url}/recalculate").json()["effective_deadline"] == task["effective_deadline"]
    changed = client.patch(url, json={"title": "Собрать данные завтра до 18:00"}).json()
    assert changed["effective_deadline"] == "2026-11-26T15:00:00Z"
    cleared = client.patch(url, json={"title": "Собрать данные"}).json()
    assert cleared["effective_deadline"] is None
