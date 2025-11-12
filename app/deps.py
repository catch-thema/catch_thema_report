from typing import Generator

from app.config import settings


def get_settings() -> Generator:
    yield settings

