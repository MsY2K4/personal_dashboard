"""Habits, today's overview, search, notifications, push, export."""
from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.orm import Session

from .. import config, models, push, scheduler, schemas
from ..db import get_db
from ..serializers import row
from ..timeutil import to_utc, today
from .crud import get_or_404

router = APIRouter()


# ---------- Habits ----------
def habit_dict(habit: models.Habit, days: set[date]) -> dict:
    now = today()
    cursor = now if now in days else now - timedelta(days=1)  # today isn't over yet
    streak = 0
    while cursor in days:
        streak, cursor = streak + 1, cursor - timedelta(days=1)
    week = [now - timedelta(days=i) for i in range(6, -1, -1)]
    return {**row(habit), "streak": streak, "done_today": now in days,
            "week": [{"day": d.isoformat(), "done": d in days} for d in week]}


def list_habits_data(db: Session) -> list[dict]:
    logs: dict[int, set[date]] = {}
    for log in db.scalars(select(models.HabitLog)):
        logs.setdefault(log.habit_id, set()).add(log.day)
    return [habit_dict(h, logs.get(h.id, set()))
            for h in db.scalars(select(models.Habit).order_by(models.Habit.id))]


@router.get("/habits")
def list_habits(db: Session = Depends(get_db)):
    return list_habits_data(db)


@router.post("/habits", status_code=201)
def create_habit(payload: schemas.HabitIn, db: Session = Depends(get_db)):
    habit = models.Habit(name=payload.name)
    db.add(habit)
    db.commit()
    return habit_dict(habit, set())


@router.patch("/habits/{habit_id}")
def rename_habit(habit_id: int, payload: schemas.HabitPatch, db: Session = Depends(get_db)):
    habit = get_or_404(db, models.Habit, habit_id)
    if payload.name:
        habit.name = payload.name
    db.commit()
    return row(habit)


@router.delete("/habits/{habit_id}", status_code=204)
def delete_habit(habit_id: int, db: Session = Depends(get_db)):
    habit = get_or_404(db, models.Habit, habit_id)
    db.execute(delete(models.HabitLog).where(models.HabitLog.habit_id == habit_id))
    db.delete(habit)
    db.commit()


@router.post("/habits/{habit_id}/toggle/{day}")
def toggle_habit(habit_id: int, day: date, db: Session = Depends(get_db)):
    get_or_404(db, models.Habit, habit_id)
    if day > today():
        raise HTTPException(422, "Cannot check off a future day")
    log = db.scalar(select(models.HabitLog).where(models.HabitLog.habit_id == habit_id,
                                                  models.HabitLog.day == day))
    if log:
        db.delete(log)
    else:
        db.add(models.HabitLog(habit_id=habit_id, day=day))
    db.commit()
    return {"done": log is None}


# ---------- Today ----------
@router.get("/today")
def overview(db: Session = Depends(get_db)):
    now = today()
    week_end = now + timedelta(days=7)
    Task, Reminder = models.Task, models.Reminder

    def tasks(*where):
        query = select(Task).where(*where).order_by(Task.priority, Task.due_date, Task.id)
        return [row(t) for t in db.scalars(query)]

    next_reminders = db.scalars(
        select(Reminder).where(Reminder.active,
                               Reminder.remind_at < to_utc(datetime.combine(week_end, time.min)))
        .order_by(Reminder.remind_at))
    return {
        "date": now.isoformat(),
        "overdue": tasks(Task.done.is_(False), Task.due_date < now),
        "due_today": tasks(Task.done.is_(False), Task.due_date == now),
        "upcoming": tasks(Task.done.is_(False), Task.due_date > now, Task.due_date <= week_end),
        "someday": tasks(Task.done.is_(False), Task.due_date.is_(None)),
        "completed_today": tasks(Task.done, Task.completed_at >= to_utc(datetime.combine(now, time.min))),
        "reminders": [row(r) for r in next_reminders],
        "habits": list_habits_data(db),
        "goals": [row(g) for g in db.scalars(
            select(models.Goal).where(models.Goal.progress < 100)
            .order_by(models.Goal.target_date.is_(None), models.Goal.target_date))],
        "pinned_notes": [row(n) for n in db.scalars(
            select(models.Note).where(models.Note.pinned, models.Note.archived.is_(False))
            .order_by(models.Note.updated_at.desc()))],
    }


# ---------- Search ----------
@router.get("/search")
def search(q: str = "", db: Session = Depends(get_db)):
    term = q.strip().lower()[:100]
    if not term:
        return []
    results = []
    targets = [
        ("task", models.Task, (models.Task.title, models.Task.description)),
        ("note", models.Note, (models.Note.title, models.Note.content, models.Note.tags)),
        ("goal", models.Goal, (models.Goal.title, models.Goal.description)),
        ("reminder", models.Reminder, (models.Reminder.title, models.Reminder.message)),
        ("link", models.Link, (models.Link.title, models.Link.url)),
    ]
    for kind, model, columns in targets:
        # autoescape: "%" and "_" typed by the user are matched literally
        where = or_(*[func.lower(c).contains(term, autoescape=True) for c in columns])
        results += [{"type": kind, **row(x)} for x in db.scalars(select(model).where(where).limit(20))]
    return results


# ---------- Notifications ----------
@router.get("/notifications")
def notifications(db: Session = Depends(get_db)):
    cached = scheduler.inbox_cache
    if cached is None:
        query = select(models.Notification).order_by(models.Notification.id.desc()).limit(30)
        cached = scheduler.inbox_cache = [row(n) for n in db.scalars(query)]
    return cached


@router.post("/notifications/read", status_code=204)
def mark_read(db: Session = Depends(get_db)):
    db.execute(update(models.Notification).values(read=True))
    db.commit()
    scheduler.inbox_cache = None


@router.get("/push/key")
def push_key():
    return {"enabled": push.enabled(), "publicKey": config.VAPID_PUBLIC_KEY}


@router.post("/push/subscribe", status_code=204)
def subscribe(payload: schemas.PushIn, db: Session = Depends(get_db)):
    sub = db.scalar(select(models.PushSubscription)
                    .where(models.PushSubscription.endpoint == payload.endpoint))
    if sub is None:
        sub = models.PushSubscription(endpoint=payload.endpoint)
        db.add(sub)
    sub.p256dh, sub.auth = payload.keys.p256dh, payload.keys.auth
    db.commit()


@router.post("/push/test")
def test_push(db: Session = Depends(get_db)):
    return {"sent": push.send(db, "Test notification", "Notifications work 🎉")}


# ---------- Backup ----------
@router.get("/export")
def export(db: Session = Depends(get_db)):
    tables = (models.Collection, models.Task, models.Note, models.Goal, models.Link,
              models.Reminder, models.Habit, models.HabitLog, models.Chat, models.ChatMessage)
    return {m.__tablename__: [row(x) for x in db.scalars(select(m))] for m in tables}
