from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    DATABASE_URL: str = "postgresql+asyncpg://studypilot:studypilot@localhost:5432/studypilot"
    APP_NAME: str = "StudyPilot"
    DEBUG: bool = False
    ENABLE_SCHEDULER: bool = False
    deepseek_api_key: str = ""
    deepseek_base_url: str = ""
    doubao_api_key: str = ""
    doubao_base_url: str = "https://ark.cn-beijing.volces.com/api/v3"
    doubao_vision_model: str = "doubao-1.5-vision-pro-250328"

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8", "extra": "ignore"}


class SmtpSettings(BaseSettings):
    SMTP_HOST: str = "smtp.qq.com"
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    NOTIFICATION_EMAIL: str = ""

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8", "extra": "ignore"}


settings = Settings()
smtp_settings = SmtpSettings()
