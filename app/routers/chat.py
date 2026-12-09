"""Chat with Gemini. Replies are streamed to the browser as one JSON object per line."""
import json
import logging

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .. import config, gemini, models, schemas
from ..db import SessionLocal, get_db
from ..serializers import row
from ..timeutil import utcnow
from .crud import get_or_404

router = APIRouter()
log = logging.getLogger("dashboard.chat")
HISTORY = 30  # messages of context sent with each request


def _messages(db: Session, chat_id: int):
    query = select(models.ChatMessage).where(models.ChatMessage.chat_id == chat_id)
    return db.scalars(query.order_by(models.ChatMessage.id)).all()


@router.get("/chat/status")
def status():
    return {"enabled": bool(config.GEMINI_API_KEY), "model": config.GEMINI_MODEL}


@router.get("/chats")
def list_chats(db: Session = Depends(get_db)):
    query = select(models.Chat).order_by(models.Chat.updated_at.desc(), models.Chat.id.desc())
    return [row(c) for c in db.scalars(query.limit(30))]


@router.get("/chats/{chat_id}/messages")
def list_messages(chat_id: int, db: Session = Depends(get_db)):
    get_or_404(db, models.Chat, chat_id)
    return [row(m) for m in _messages(db, chat_id)]


@router.delete("/chats/{chat_id}", status_code=204)
def delete_chat(chat_id: int, db: Session = Depends(get_db)):
    chat = get_or_404(db, models.Chat, chat_id)
    db.execute(delete(models.ChatMessage).where(models.ChatMessage.chat_id == chat_id))
    db.delete(chat)
    db.commit()


def _save(chat_id: int | None, question: str, answer: str) -> int | None:
    with SessionLocal() as db:
        if chat_id is None:
            chat = models.Chat(title=" ".join(question.split())[:60])
            db.add(chat)
            db.flush()
        else:
            chat = db.get(models.Chat, chat_id)
            if chat is None:  # deleted while the reply was being written
                return None
            chat.updated_at = utcnow()
        db.add(models.ChatMessage(chat_id=chat.id, role="user", content=question))
        db.add(models.ChatMessage(chat_id=chat.id, role="model", content=answer))
        db.commit()
        return chat.id


@router.post("/chat/send")
def send(payload: schemas.ChatIn):
    if not config.GEMINI_API_KEY:
        raise HTTPException(503, "Add GEMINI_API_KEY to .env and restart")
    history: list[tuple[str, str]] = []
    if payload.chat_id is not None:
        with SessionLocal() as db:
            get_or_404(db, models.Chat, payload.chat_id)
            history = [(m.role, m.content) for m in _messages(db, payload.chat_id)][-HISTORY:]
    history.append(("user", payload.message))

    def events():
        answer, error = "", None
        try:
            for piece in gemini.stream_reply(history):
                answer += piece
                yield json.dumps({"delta": piece}) + "\n"
        except gemini.GeminiError as exc:
            error = str(exc)
        except Exception:
            log.exception("Chat failed")
            error = "Something went wrong. See the server window for details."
        if error:
            yield json.dumps({"error": error}) + "\n"
        if answer:  # a failed request with no answer is not stored
            chat_id = _save(payload.chat_id, payload.message, answer)
            if chat_id:
                yield json.dumps({"chat_id": chat_id}) + "\n"

    return StreamingResponse(events(), media_type="application/x-ndjson")
