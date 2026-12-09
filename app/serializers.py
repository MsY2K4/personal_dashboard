from datetime import datetime

from sqlalchemy import inspect

from .timeutil import to_local

_HIDDEN = {"anchor_day", "spawned_next"}


def row(item) -> dict:
    """Model -> dict. Datetimes are converted from UTC to local time."""
    out = {}
    for column in inspect(item).mapper.column_attrs:
        if column.key in _HIDDEN:
            continue
        value = getattr(item, column.key)
        if isinstance(value, datetime):
            value = to_local(value).isoformat(timespec="seconds")
        elif hasattr(value, "isoformat"):
            value = value.isoformat()
        out[column.key] = value
    return out
