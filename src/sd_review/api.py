"""FastAPI app factory: GET /api/sd/review-queue + POST /api/sd/items/{id}/review."""
from __future__ import annotations

import datetime as dt

from fastapi import FastAPI, Header, HTTPException, Query
from pydantic import BaseModel

import sqlalchemy

from . import stubs
from .db import make_session_factory
from .models import SdItem
from .schemas import ReviewRequest
from .service import review_item


STAFF_ROLES = ("ops_director", "member_manager")


def _principal(x_actor_id: str, x_actor_role: str) -> dict:
    """S2-IAM 桩：身份解析（对接点见 README）。member=会员；staff=内部员工。"""
    return {"actor_id": x_actor_id, "role": x_actor_role, "is_staff": x_actor_role in STAFF_ROLES}


def build_app():
    app = FastAPI(title="sd-review", version="1.0.0")
    session_factory = make_session_factory()

    @app.get("/health")
    def health():
        return {"ok": True}

    @app.get("/api/sd/review-queue")
    def review_queue(
        x_actor_id: str = Header(default="actor-demo-0001"),
        x_actor_role: str = Header(default="member_manager"),
        site_id: str | None = Query(default=None),
    ):
        """复核队列：pending_review 条目，带 AI 抽取结果、候选重复、提交时间与审核时限。
        AI 抽取结果仅在复核队列内可见（复核通过前不得对外展示）。"""
        if x_actor_role not in ("ops_director", "member_manager"):
            raise HTTPException(status_code=403, detail="review queue is staff-only")
        session = session_factory()
        try:
            rows = session.query(SdItem).filter(
                SdItem.status == "pending_review", SdItem.deleted_at.is_(None),
                SdItem.site_id == site_id if site_id else sqlalchemy.true(),
            ).order_by(SdItem.submitted_at.asc()).all()
            return {
                "items": [
                    {
                        "id": str(r.id),
                        "title": r.title,
                        "demand_type": r.demand_type,
                        "status": r.status,
                        "visibility": r.visibility,
                        "ai_extract": r.ai_extract,
                        "candidate_duplicates": r.candidate_duplicates,
                        "submitted_at": r.submitted_at.isoformat() if r.submitted_at else None,
                        "review_deadline": r.review_deadline.isoformat() if r.review_deadline else None,
                    }
                    for r in rows
                ]
            }
        finally:
            session.close()

    @app.post("/api/sd/items/{item_id}/review")
    def review(item_id: str, body: ReviewRequest,
               x_actor_id: str = Header(default="actor-demo-0001"),
               x_actor_role: str = Header(default="member_manager")):
        session = session_factory()
        try:
            item = session.get(SdItem, __import__("uuid").UUID(item_id))
            if item is None or item.deleted_at is not None:
                raise HTTPException(status_code=404, detail="item not found")
            try:
                body.validate_dictionary_values()
            except ValueError as exc:
                raise HTTPException(status_code=422, detail=str(exc))
            try:
                result, code = review_item(
                    session, item=item, action=body.action,
                    actor=x_actor_id, role=x_actor_role,
                    fields=body.fields, visibility=body.visibility, reason=body.reason,
                )
            except ValueError as exc:
                raise HTTPException(status_code=422, detail=str(exc))
            if code == 403:
                raise HTTPException(status_code=403,
                                    detail="sensitive demand type: only ops_director may change visibility")
            if code == 422:
                raise HTTPException(status_code=422, detail="invalid review request")
            return result
        finally:
            session.close()

    @app.get("/api/sd/items/{item_id}")
    def public_item(item_id: str,
                    x_actor_id: str = Header(default="guest"),
                    x_actor_role: str = Header(default="member")):
        """对外条目视图：仅 published 且通过可见范围过滤（staff_only 需内部角色）；
        AI 抽取结果在复核通过前不得对外展示（不返回 ai_extract）。"""
        session = session_factory()
        try:
            principal = _principal(x_actor_id, x_actor_role)
            item = session.get(SdItem, __import__("uuid").UUID(item_id))
            if item is None or item.deleted_at is not None or item.status != "published":
                raise HTTPException(status_code=404, detail="item not found")
            if item.visibility == "staff_only" and not principal["is_staff"]:
                raise HTTPException(status_code=403, detail="staff_only visibility")
            return {
                "id": str(item.id),
                "title": item.title,
                "demand_type": item.demand_type,
                "status": item.status,
                "visibility": item.visibility,
                "final_fields": item.final_fields,
                "published_at": item.published_at.isoformat() if item.published_at else None,
                "valid_until": item.valid_until.isoformat() if item.valid_until else None,
            }
        finally:
            session.close()

    return app
