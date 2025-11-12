from pydantic_settings import BaseSettings, SettingsConfigDict
from dotenv import load_dotenv
from pathlib import Path

# 프로젝트 루트 절대경로에서 .env 강제 로드
PROJECT_ROOT = Path(__file__).resolve().parents[1]
ENV_PATH = PROJECT_ROOT / ".env"
load_dotenv(dotenv_path=str(ENV_PATH), override=False)


class Settings(BaseSettings):
    OPENAI_API_KEY: str = ""
    DATABASE_URL: str = ""
    EXTERNAL_MOVERS_URL: str = "https://api.example.com/movers"
    APP_ENV: str = "dev"
    USE_MOCK_MOVERS: bool = True
    # 네이버 검색 API
    NAVER_CLIENT_ID: str = ""
    NAVER_CLIENT_SECRET: str = ""

    # pydantic v2 style config
    model_config = SettingsConfigDict(
        env_file=str(ENV_PATH),
        extra="ignore",          # 알 수 없는(여분) 키는 무시
        case_sensitive=False,     # 대소문자 구분 없이 읽기
    )


settings = Settings()

