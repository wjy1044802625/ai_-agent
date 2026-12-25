from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    openai_api_key: str = ""
    openai_base_url: str = ""
    llm_model: str = "gpt-4o-mini"
    request_timeout: float = 10.0
    max_retries: int = 3

    model_config = {"env_file": ".env"}
