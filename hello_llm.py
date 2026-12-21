from openai import OpenAI
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    openai_api_key: str = ""
    openai_base_url: str = ""
    llm_model: str = "gpt-4o-mini"

    model_config = {"env_file": ".env"}


def main():
    settings = Settings()
    if not settings.openai_api_key:
        raise SystemExit("OPENAI_API_KEY 未配置，请先在 .env 里填写")

    client = OpenAI(
        api_key=settings.openai_api_key,
        base_url=settings.openai_base_url or None,
    )
    response = client.chat.completions.create(
        model=settings.llm_model,
        messages=[
            {"role": "system", "content": "你是一个简洁的助手。"},
            {"role": "user", "content": "用一句话介绍你自己。"},
        ],
    )
    print(response.choices[0].message.content)
    print(f"[model={response.model}] [total_tokens={response.usage.total_tokens}]")


if __name__ == "__main__":
    main()
