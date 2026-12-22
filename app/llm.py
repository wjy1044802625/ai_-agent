from collections.abc import Iterator

from openai import OpenAI

from app.config import Settings


def build_client(settings: Settings) -> OpenAI:
    if not settings.openai_api_key:
        raise SystemExit("OPENAI_API_KEY 未配置，请先在 .env 里填写")
    return OpenAI(
        api_key=settings.openai_api_key,
        base_url=settings.openai_base_url or None,
    )


def stream_chat(messages, client: OpenAI, model: str) -> Iterator[tuple[str, str]]:
    """流式调用，yield ("delta", 文本片段) 和 ("finish", finish_reason)。"""
    stream = client.chat.completions.create(
        model=model,
        messages=messages,
        stream=True,
    )
    for chunk in stream:
        if not chunk.choices:
            continue
        choice = chunk.choices[0]
        if choice.delta and choice.delta.content:
            yield ("delta", choice.delta.content)
        if choice.finish_reason:
            yield ("finish", choice.finish_reason)
