"""Run with:  python -m pytest -q   (uses a temporary SQLite file, never your real data)."""
import os
from datetime import date, datetime, timedelta

import pytest

os.environ.update(
    DATABASE_URL=os.getenv("TEST_DATABASE_URL", "sqlite:///./test_dashboard.db"),
    APP_PASSWORD="test-password", SECRET_KEY="x" * 48, CRON_SECRET="cron-secret",
    SCHEDULER_ENABLED="false", DIGEST_HOUR="", VAPID_PUBLIC_KEY="", VAPID_PRIVATE_KEY="", GEMINI_API_KEY="", GEMINI_MODEL="", GEMINI_THINKING="",
)

from fastapi.testclient import TestClient  # noqa: E402

from app import auth, models, scheduler  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.timeutil import next_date, today, utcnow  # noqa: E402

HEADERS = {"X-Requested-With": "dashboard"}


@pytest.fixture
def anon():
    Base.metadata.drop_all(engine)
    auth._failures.clear()
    scheduler.wake()
    with TestClient(app, headers=HEADERS) as client:
        yield client


@pytest.fixture
def client(anon):
    assert anon.post("/api/login", json={"password": "test-password"}).status_code == 204
    return anon


def make(client, path, **data):
    response = client.post(f"/api/{path}", json=data)
    assert response.status_code == 201, response.text
    return response.json()


def test_login_required_and_wrong_password(anon):
    assert anon.get("/api/tasks").status_code == 401
    assert anon.get("/api/export").status_code == 401
    assert anon.post("/api/login", json={"password": "nope"}).status_code == 401
    anon.cookies.set(auth.COOKIE, "9999999999.forged")
    assert anon.get("/api/tasks").status_code == 401


def test_csrf_header_required(client):
    response = client.post("/api/tasks", json={"title": "x"}, headers={"X-Requested-With": ""})
    assert response.status_code == 403


def test_collections_group_items_and_survive_deletion(client):
    work = make(client, "collections", kind="task", name="Work")
    ideas = make(client, "collections", kind="note", name="Ideas")
    task = make(client, "tasks", title="Report", collection_id=work["id"])
    assert client.post("/api/tasks", json={"title": "x", "collection_id": ideas["id"]}).status_code == 422
    assert client.delete(f"/api/collections/{work['id']}").status_code == 204
    kept = client.get("/api/tasks").json()
    assert kept[0]["id"] == task["id"] and kept[0]["collection_id"] is None


def test_validation(client):
    assert client.post("/api/tasks", json={"title": "   "}).status_code == 422
    assert client.post("/api/links", json={"title": "x", "url": "javascript:alert(1)"}).status_code == 422
    task = make(client, "tasks", title="a")
    assert client.patch(f"/api/tasks/{task['id']}", json={"title": None}).status_code == 422
    assert client.patch(f"/api/tasks/{task['id']}", json={"due_date": None}).status_code == 200
    assert client.patch("/api/tasks/999", json={"done": True}).status_code == 404


def test_repeating_task_creates_exactly_one_next(client):
    task = make(client, "tasks", title="Water plants", repeat="weekly", due_date=today().isoformat())
    url = f"/api/tasks/{task['id']}"
    for done in (True, False, True):
        assert client.patch(url, json={"done": done}).status_code == 200
    tasks = client.get("/api/tasks").json()
    assert len(tasks) == 2
    assert [t["due_date"] for t in tasks if not t["done"]] == [(today() + timedelta(days=7)).isoformat()]


def test_month_end_does_not_drift():
    february = next_date(date(2027, 1, 31), "monthly", 31)
    assert february == date(2027, 2, 28)
    assert next_date(february, "monthly", 31) == date(2027, 3, 31)


def test_today_overview(client):
    make(client, "tasks", title="late", due_date=(today() - timedelta(days=1)).isoformat())
    make(client, "tasks", title="now", due_date=today().isoformat())
    make(client, "tasks", title="someday")
    make(client, "notes", title="idea", pinned=True)
    data = client.get("/api/today").json()
    assert [t["title"] for t in data["overdue"]] == ["late"]
    assert [t["title"] for t in data["due_today"]] == ["now"]
    assert [t["title"] for t in data["someday"]] == ["someday"]
    assert data["pinned_notes"][0]["title"] == "idea"


def _make_due(reminder_id):
    with SessionLocal() as db:
        db.get(models.Reminder, reminder_id).remind_at = utcnow() - timedelta(minutes=1)
        db.commit()
    scheduler.wake()


def test_reminders_fire_once_and_repeat(client):
    later = (datetime.now() + timedelta(days=1)).isoformat(timespec="minutes")
    once = make(client, "reminders", title="Call", remind_at=later)
    daily = make(client, "reminders", title="Stretch", remind_at=later, repeat="daily")
    assert scheduler.tick() == 0
    assert client.get("/api/notifications").json() == []
    _make_due(once["id"])
    _make_due(daily["id"])
    assert scheduler.tick() == 2
    assert scheduler.dispatch_due() == 0
    assert len(client.get("/api/notifications").json()) == 2
    state = {r["title"]: r for r in client.get("/api/reminders").json()}
    assert state["Call"]["active"] is False
    assert state["Stretch"]["active"] is True
    snoozed = client.post(f"/api/reminders/{once['id']}/snooze", json={"minutes": 60}).json()
    assert snoozed["active"] is True
    client.post("/api/notifications/read")
    assert all(n["read"] for n in client.get("/api/notifications").json())


def test_daily_digest_sent_once(client, monkeypatch):
    monkeypatch.setattr(scheduler.config, "DIGEST_HOUR", 0)
    make(client, "tasks", title="now", due_date=today().isoformat())
    scheduler.dispatch_due()
    scheduler.dispatch_due()
    assert [n["title"] for n in client.get("/api/notifications").json()] == ["Your day"]


def test_cron_needs_secret(anon):
    assert anon.get("/api/cron/dispatch?key=wrong").status_code == 403
    assert anon.get("/api/cron/dispatch?key=cron-secret").json() == {"fired": 0}


def test_habits_search_export(client):
    habit = make(client, "habits", name="Read")
    for offset in (0, 1, 2):
        client.post(f"/api/habits/{habit['id']}/toggle/{today() - timedelta(days=offset)}")
    assert client.get("/api/habits").json()[0]["streak"] == 3
    make(client, "notes", title="Graph idea", content="100% worth it")
    assert [r["type"] for r in client.get("/api/search?q=GRAPH").json()] == ["note"]
    assert client.get("/api/search?q=%25").json()[0]["title"] == "Graph idea"
    assert client.get("/api/search?q=_").json() == []
    assert len(client.get("/api/export").json()["habit_logs"]) == 3
    assert client.delete(f"/api/habits/{habit['id']}").status_code == 204


def test_push_rejects_unknown_hosts(client):
    keys = {"p256dh": "a", "auth": "b"}
    bad = client.post("/api/push/subscribe", json={"endpoint": "https://127.0.0.1/x", "keys": keys})
    good = client.post("/api/push/subscribe",
                       json={"endpoint": "https://fcm.googleapis.com/fcm/send/abc", "keys": keys})
    assert (bad.status_code, good.status_code) == (422, 204)
