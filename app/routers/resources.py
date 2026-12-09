"""Tasks, notes, goals, links, reminders, collections."""
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .. import models, schemas
from ..db import get_db
from ..serializers import row
from ..timeutil import next_date, to_local, to_utc, today, utcnow
from .crud import crud_router, get_or_404


def task_before_save(data: dict, task: models.Task | None) -> dict:
    if "done" in data:
        was_done = bool(task and task.done)
        if data["done"] and not was_done:
            data["completed_at"] = utcnow()
        elif not data["done"]:
            data["completed_at"] = None
    due = data.get("due_date", task.due_date if task else None)
    repeat = data.get("repeat", task.repeat if task else "none")
    if repeat != "none" and due is None:
        data["due_date"] = due = today()
    if "due_date" in data or task is None:
        data["anchor_day"] = due.day if due else None
    return data


def task_after_save(db: Session, task: models.Task) -> None:
    """Completing a repeating task creates the next one (only once)."""
    if not (task.done and task.repeat != "none" and not task.spawned_next):
        return
    due = next_date(task.due_date, task.repeat, task.anchor_day)
    while due < today():
        due = next_date(due, task.repeat, task.anchor_day)
    db.add(models.Task(
        title=task.title, description=task.description, priority=task.priority,
        due_date=due, repeat=task.repeat, anchor_day=task.anchor_day,
        collection_id=task.collection_id,
    ))
    task.spawned_next = True


def reminder_before_save(data: dict, reminder: models.Reminder | None) -> dict:
    if "remind_at" in data:
        data["anchor_day"] = data["remind_at"].day
        data["remind_at"] = to_utc(data["remind_at"])
    active = data.get("active", reminder.active if reminder else True)
    when = data.get("remind_at", reminder.remind_at if reminder else None)
    # Re-activating (or editing into) a past time would fire immediately by surprise.
    if reminder is not None and active and when <= utcnow() and ("active" in data or "remind_at" in data):
        raise HTTPException(422, "Pick a time in the future")
    return data


collections = crud_router(
    prefix="/collections", model=models.Collection, serialize=row,
    create_schema=schemas.CollectionIn, patch_schema=schemas.CollectionPatch,
    order_by=(models.Collection.name,),
)
tasks = crud_router(
    prefix="/tasks", model=models.Task, serialize=row, kind="task",
    create_schema=schemas.TaskIn, patch_schema=schemas.TaskPatch,
    before_save=task_before_save, after_save=task_after_save,
    order_by=(models.Task.done, models.Task.due_date.is_(None), models.Task.due_date, models.Task.priority),
)
notes = crud_router(
    prefix="/notes", model=models.Note, serialize=row, kind="note",
    create_schema=schemas.NoteIn, patch_schema=schemas.NotePatch,
    order_by=(models.Note.pinned.desc(), models.Note.updated_at.desc()),
)
goals = crud_router(
    prefix="/goals", model=models.Goal, serialize=row, kind="goal",
    create_schema=schemas.GoalIn, patch_schema=schemas.GoalPatch,
    order_by=(models.Goal.target_date.is_(None), models.Goal.target_date),
)
links = crud_router(
    prefix="/links", model=models.Link, serialize=row, kind="link",
    create_schema=schemas.LinkIn, patch_schema=schemas.LinkPatch,
    order_by=(models.Link.title,),
)
reminders = crud_router(
    prefix="/reminders", model=models.Reminder, serialize=row,
    create_schema=schemas.ReminderIn, patch_schema=schemas.ReminderPatch,
    before_save=reminder_before_save,
    order_by=(models.Reminder.active.desc(), models.Reminder.remind_at),
)


@reminders.post("/{item_id}/snooze")
def snooze(item_id: int, payload: schemas.SnoozeIn, db: Session = Depends(get_db)):
    """Remind me again later. Repeating reminders get a one-off copy so the series is unchanged."""
    reminder = get_or_404(db, models.Reminder, item_id)
    when = utcnow() + timedelta(minutes=payload.minutes)
    if reminder.repeat != "none":
        reminder = models.Reminder(title=reminder.title, message=reminder.message,
                                   remind_at=when, anchor_day=to_local(when).day)
        db.add(reminder)
    else:
        reminder.remind_at, reminder.active = when, True
    db.commit()
    return row(reminder)


all_routers: list[APIRouter] = [collections, tasks, notes, goals, links, reminders]
