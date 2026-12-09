"""Web Push: notifications that arrive even when the dashboard tab is closed."""
import json
import logging

from pywebpush import WebPushException, webpush
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from . import config
from .models import PushSubscription

log = logging.getLogger("dashboard.push")


def enabled() -> bool:
    return bool(config.VAPID_PUBLIC_KEY and config.VAPID_PRIVATE_KEY)


def send(db: Session, title: str, body: str) -> int:
    """Send to every subscribed device. Returns how many were accepted."""
    if not enabled():
        return 0
    sent = 0
    payload = json.dumps({"title": title[:200], "body": body[:500]})
    for sub in db.scalars(select(PushSubscription)).all():
        try:
            webpush(
                subscription_info={"endpoint": sub.endpoint,
                                   "keys": {"p256dh": sub.p256dh, "auth": sub.auth}},
                data=payload,
                vapid_private_key=config.VAPID_PRIVATE_KEY,
                vapid_claims={"sub": config.VAPID_SUBJECT},
                ttl=86400,
                timeout=10,
            )
            sent += 1
        except WebPushException as exc:
            status = getattr(exc.response, "status_code", None)
            if status in (404, 410):  # the browser dropped this subscription
                db.execute(delete(PushSubscription).where(PushSubscription.id == sub.id))
                db.commit()
            else:
                log.warning("Push failed (status %s)", status)
        except Exception:
            log.exception("Push failed")
    return sent
