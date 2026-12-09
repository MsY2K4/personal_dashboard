"""One generic CRUD router, reused by every resource."""
from typing import Callable

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Collection


def get_or_404(db: Session, model, item_id: int):
    item = db.get(model, item_id)
    if item is None:
        raise HTTPException(404, "Not found")
    return item


def check_collection(db: Session, data: dict, kind: str | None) -> None:
    cid = data.get("collection_id")
    if cid is None:
        return
    collection = db.get(Collection, cid)
    if collection is None or collection.kind != kind:
        raise HTTPException(422, "That collection does not exist for this type of item")


def crud_router(*, prefix: str, model, create_schema, patch_schema, serialize: Callable,
                kind: str | None = None, order_by=(), before_save: Callable | None = None,
                after_save: Callable | None = None) -> APIRouter:
    router = APIRouter(prefix=prefix, tags=[prefix.strip("/")])

    @router.get("")
    def list_items(db: Session = Depends(get_db)):
        query = select(model).order_by(*order_by, model.id.desc())
        return [serialize(x) for x in db.scalars(query)]

    @router.post("", status_code=201)
    def create_item(payload: create_schema, db: Session = Depends(get_db)):
        data = payload.model_dump()
        check_collection(db, data, kind)
        if before_save:
            data = before_save(data, None)
        item = model(**data)
        db.add(item)
        db.flush()
        if after_save:
            after_save(db, item)
        db.commit()
        return serialize(item)

    @router.patch("/{item_id}")
    def update_item(item_id: int, payload: patch_schema, db: Session = Depends(get_db)):
        item = get_or_404(db, model, item_id)
        data = payload.model_dump(exclude_unset=True)
        check_collection(db, data, kind)
        if before_save:
            data = before_save(data, item)
        for key, value in data.items():
            setattr(item, key, value)
        if after_save:
            after_save(db, item)
        db.commit()
        return serialize(item)

    @router.delete("/{item_id}", status_code=204)
    def delete_item(item_id: int, db: Session = Depends(get_db)):
        db.delete(get_or_404(db, model, item_id))
        db.commit()

    return router
