"""Service 层：日志抽取业务（prompt + 调模型 + schema 校验），不依赖 HTTP，可被接口和脚本复用。"""

import time

from openai import OpenAI
from pydantic import ValidationError

from app.prompts import EXTRACT_PROMPT_V1
from app.retry import with_retry
from app.schemas import LogEntry, parse_log


class ExtractionError(Exception):
    """模型返回能解析但不合 LogEntry schema；errors 来自 ValidationError.errors()（周四修复要用）。"""

    def __init__(self, errors: list[dict]):
        self.errors = errors
        super().__init__("model output does not match LogEntry schema")


def extract_log(raw: str, client: OpenAI, model: str, max_attempts: int = 3) -> LogEntry:
    call = with_retry(
        lambda: client.chat.completions.create(
            model=model,
            temperature=0,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": EXTRACT_PROMPT_V1},
                {"role": "user", "content": raw},
            ],
        ),
        max_attempts=max_attempts,
    )
    resp = call()
    content = resp.choices[0].message.content or ""
    try:
        return parse_log(content)
    except ValidationError as err:
        raise ExtractionError(err.errors()) from err
