"""LogEntry: 日志抽取结果的 schema。prompt v1 的 JSON Schema 与它同源。"""

from typing import Literal

from pydantic import BaseModel, ConfigDict


class LogEntry(BaseModel):
    model_config = ConfigDict(extra="forbid")

    timestamp: str
    level: Literal["INFO", "WARN", "ERROR"]
    service: str
    message: str
    error_type: str | None = None
    user_id: str | None = None


def parse_log(raw: str) -> LogEntry:
    """校验模型原始返回；失败抛 ValidationError（带 loc/msg/type 明细）。"""
    return LogEntry.model_validate_json(raw)
