"""Ticket constants — shipped verbatim from the order text (Chinese literals)."""
from __future__ import annotations

# 敏感需求类型（订单原文逐字）：可见范围强制 staff_only，仅运营主管可改
SENSITIVE_TYPES = ["融资", "并购", "人事"]

# 可见范围字典
VISIBILITY_DICTIONARY = ["staff_only", "all_members"]

# 需求类型字典（敏感类为其子集）
DEMAND_TYPE_DICTIONARY = ["融资", "并购", "人事", "采购", "服务", "场地", "设备", "其他"]

# 复核队列回写状态（订单原文逐字）
QUEUE_STATUS_ACCEPTED = "采纳"
QUEUE_STATUS_ACCEPTED_WITH_EDITS = "修改后采纳"
QUEUE_STATUS_REJECTED = "驳回"

ACTIONS = ["approve", "reject", "request_changes"]

VALID_UNTIL_DAYS = 60
DIFF_RATIO_DECIMALS = 2
MAX_QUEUE_LIMIT = 100
