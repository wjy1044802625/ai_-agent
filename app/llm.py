import time
from collections.abc import Callable, Iterator

from openai import OpenAI

from app.config import Settings
from app.retry import with_retry


def build_client(settings: Settings) -> OpenAI:
    if not settings.openai_api_key:
        raise SystemExit("OPENAI_API_KEY 未配置，请先在 .env 里填写")
    return OpenAI(
        api_key=settings.openai_api_key,
        base_url=settings.openai_base_url or None,
        timeout=settings.request_timeout,
        max_retries=0,
    )


def chat_complete(messages, client: OpenAI, model: str, max_attempts: int = 3) -> str:
    call = with_retry(
        lambda: client.chat.completions.create(model=model, messages=messages),
        max_attempts=max_attempts,
    )
    response = call()
    return response.choices[0].message.content or ""


def stream_chat(messages, client: OpenAI, model: str, max_attempts: int = 3) -> Iterator[tuple[str, str]]:
    """流式调用，yield ("delta", 文本片段) 和 ("finish", finish_reason)。

    重试只覆盖连接建立阶段；已经开始输出后断连不重试(会重复内容)，异常向上抛。
    """
    create = with_retry(
        lambda: client.chat.completions.create(model=model, messages=messages, stream=True),
        max_attempts=max_attempts,
    )
    stream = create()
    for chunk in stream:
        if not chunk.choices:
            continue
        choice = chunk.choices[0]
        if choice.delta and choice.delta.content:
            yield ("delta", choice.delta.content)
        if choice.finish_reason:
            yield ("finish", choice.finish_reason)
