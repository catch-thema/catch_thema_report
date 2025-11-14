from pydantic import BaseModel
from typing import Literal


class HealthResponse(BaseModel):
    status: str
    env: str


class AnalyzeStockMovementRequest(BaseModel):
    stock_name: str
    date: str
    movement_type: Literal["up", "down"]  # "up" 또는 "down"


class ChatQuestionRequest(BaseModel):
    question: str  # 사용자의 질문
