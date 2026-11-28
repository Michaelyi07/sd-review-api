"""Request/response schemas and validation (422 before any state change)."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, field_validator, model_validator

from .constants import ACTIONS, DEMAND_TYPE_DICTIONARY, VISIBILITY_DICTIONARY


class ReviewRequest(BaseModel):
    action: Literal["approve", "reject", "request_changes"]
    fields: dict | None = None
    visibility: str | None = None
    reason: str | None = None

    @field_validator("visibility")
    @classmethod
    def _visibility_in_dictionary(cls, v: str | None) -> str | None:
        if v is not None and v not in VISIBILITY_DICTIONARY:
            raise ValueError(f"visibility must be one of {VISIBILITY_DICTIONARY}")
        return v

    @model_validator(mode="after")
    def _action_rules(self) -> "ReviewRequest":
        if self.action == "reject":
            # 订单原文：「reject 必填原因」——缺失或纯空白视为未填
            if self.reason is None or not self.reason.strip():
                raise ValueError("reject requires a non-blank reason")
        if self.action == "approve" and self.fields is None:
            raise ValueError("approve requires the reviewed fields")
        return self

    def validate_dictionary_values(self) -> None:
        """approve 时校验字典值（demand_type 取字典）。"""
        if self.fields:
            dt_value = self.fields.get("demand_type")
            if dt_value is not None and dt_value not in DEMAND_TYPE_DICTIONARY:
                raise ValueError(f"demand_type must be one of {DEMAND_TYPE_DICTIONARY}")
