"""Fires due reminders and the optional daily digest."""
import asyncio
import logging
from datetime import datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from . import config, push
from .db import SessionLocal
from .models import AppState, Notification, Reminder, Task
from .timeutil import next_date, to_local, to_utc, today, utcnow

log = logging.getLogger("dashboard.scheduler")

# Free cloud databases (e.g. Neon) bill for the time they are awake, so we do not query
# every tick: we remember when something is next due and stay quiet until then.
MAX_QUIET = timedelta(hours=1)
_next_check: datetime | None = None
_generation = 0
inbox_cache: list | None = None  # served by GET /api/notifications without a database query


def wake() -> None:
    """Call after reminders change, so the next tick looks at the database again."""
    global _next_check, _generation, inbox_cache
    _next_check = None
    inbox_cache = None
    _generation += 1


def tick() -> int:
    """Run dispatch_due() only if something can be due."""
    if _next_check and utcnow() < _next_check:
        return 0
    return dispatch_due()


def _plan_next(db, generation: int) -> None:
    global _next_check, inbox_cache
    now = utcnow()
    candidates = [now + MAX_QUIET]
    next_reminder = db.scalar(select(func.min(Reminder.remind_at)).where(Reminder.active))
    if next_reminder:
        candidates.append(next_reminder)
    if config.DIGEST_HOUR is not None:
        local = to_local(now)
        digest = local.replace(hour=config.DIGEST_HOUR, minute=0, second=0, microsecond=0)
        if digest <= local:
            digest += timedelta(days=1)
        candidates.append(to_utc(digest))
    if generation == _generation:  # nothing changed while we were working
        _next_check = min(candidates)
        inbox_cache = None  # refresh at least once an hour


def advance(remind_at: datetime, repeat: str, anchor_day: int | None, now: datetime) -> datetime:
    """Next future occurrence, keeping the same local clock time."""
    local = to_local(remind_at)
    day = local.date()
    while True:
        day = next_date(day, repeat, anchor_day)
        candidate = to_utc(datetime.combine(day, local.time()))
        if candidate > now:
            return candidate


def dispatch_due() -> int:
    global inbox_cache
    fired, generation = 0, _generation
    with SessionLocal() as db:
        now = utcnow()
        due = db.scalars(select(Reminder).where(Reminder.active, Reminder.remind_at <= now)).all()
        for r in due:
            changes = ({"active": False} if r.repeat == "none"
                       else {"remind_at": advance(r.remind_at, r.repeat, r.anchor_day, now)})
            # Claim the row first: two workers or a cron ping cannot both fire it.
            claimed = db.execute(
                update(Reminder)
                .where(Reminder.id == r.id, Reminder.active, Reminder.remind_at == r.remind_at)
                .values(**changes)
                .execution_options(synchronize_session=False)
            ).rowcount
            if not claimed:
                db.rollback()
                continue
            title, body = r.title, r.message
            db.add(Notification(title=title, body=body))
            db.commit()
            inbox_cache = None
            push.send(db, f"⏰ {title}", body)
            fired += 1
        _daily_digest(db)
        _plan_next(db, generation)
    return fired


def _daily_digest(db) -> None:
    if config.DIGEST_HOUR is None or datetime.now(config.TIMEZONE).hour < config.DIGEST_HOUR:
        return
    day = today()
    state = db.get(AppState, "last_digest")
    if state and state.value == day.isoformat():
        return
    if state:
        state.value = day.isoformat()
    else:
        db.add(AppState(key="last_digest", value=day.isoformat()))
    count = db.scalar(select(func.count()).select_from(Task)
                      .where(Task.done.is_(False), Task.due_date <= day))
    try:
        if count:
            body = f"{count} task(s) due today or overdue."
            db.add(Notification(title="Your day", body=body))
            db.commit()
            wake()
            push.send(db, "📋 Your day", body)
        else:
            db.commit()
    except IntegrityError:
        db.rollback()


async def run_forever() -> None:
    while True:
        try:
            await asyncio.to_thread(tick)
        except Exception:
            log.exception("Scheduler tick failed")
        await asyncio.sleep(config.SCHEDULER_INTERVAL)
