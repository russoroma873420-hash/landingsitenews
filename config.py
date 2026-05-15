import os
from dotenv import load_dotenv
from pydantic_settings import BaseSettings

load_dotenv()


class Settings(BaseSettings):
    BOT_TOKEN: str = os.getenv("BOT_TOKEN", "")
    WEBHOOK_URL: str = os.getenv("WEBHOOK_URL", "")
    SERVER_HOST: str = os.getenv("SERVER_HOST", "0.0.0.0")
    SERVER_PORT: int = int(os.getenv("SERVER_PORT", "8000"))
    MODE: str = os.getenv("MODE", "polling")

    OPENROUTER_API_KEY: str = os.getenv("OPENROUTER_API_KEY", "")
    OPENROUTER_MODEL: str = os.getenv("OPENROUTER_MODEL", "deepseek/deepseek-chat")

    DATABASE_PATH: str = os.getenv("DATABASE_PATH", "products.db")

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()

if not settings.BOT_TOKEN:
    raise ValueError("❌ BOT_TOKEN не найден в .env файле!")
