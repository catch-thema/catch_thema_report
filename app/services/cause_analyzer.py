from __future__ import annotations

from openai import OpenAI
from app.config import settings
from typing import List, Dict, Any
from datetime import datetime
import json


client = OpenAI(api_key=settings.OPENAI_API_KEY)


def analyze_three_causes_with_events(
    explicit_cause_chunks: List[Dict[str, Any]],  # 검색 (1) 결과
    event_chunks: List[Dict[str, Any]],           # 검색 (2) 결과
    ticker: str,
    date: datetime,
    movement_type: str = "up"  # "up" or "down"
) -> Dict[str, Any]:
    """
    2가지 종류의 chunk를 받아서 3개의 원인을 도출하고 각각에 확률 부여
    
    Args:
        explicit_cause_chunks: 명시적 원인 키워드가 포함된 chunk들
        event_chunks: 단순 event(사실)만 담긴 chunk들
        ticker: 종목명
        date: 목표 날짜
        
    Returns:
        3개의 원인과 각각의 확률을 포함한 딕셔너리
    """
    # chunk 정리 (중복 제거)
    seen_urls = set()
    explicit_texts = []
    for chunk in explicit_cause_chunks[:30]:  # 상위 30개만
        url = chunk.get("metadata", {}).get("article_url", "")
        if url and url not in seen_urls:
            seen_urls.add(url)
            content = chunk.get("content", "")
            metadata = chunk.get("metadata", {})
            explicit_texts.append({
                "content": content[:500],  # chunk 내용
                "title": metadata.get("article_title", ""),
                "url": url,
                "published_at": metadata.get("published_at", "")
            })
    
    event_texts = []
    for chunk in event_chunks[:30]:  # 상위 30개만
        url = chunk.get("metadata", {}).get("article_url", "")
        if url and url not in seen_urls:  # explicit과 중복 제거
            seen_urls.add(url)
            content = chunk.get("content", "")
            metadata = chunk.get("metadata", {})
            event_texts.append({
                "content": content[:500],
                "title": metadata.get("article_title", ""),
                "url": url,
                "published_at": metadata.get("published_at", "")
            })
    
    movement_text = "상승" if movement_type == "up" else "하락"
    
    prompt = f"""역할: 금융 애널리스트

목표: {ticker}의 주가가 {date.date()}에 {movement_text}한 원인을 분석하세요.

입력 데이터:

[1] 명시적 원인 언급 뉴스 (원인, 상승, 이유 등이 직접 언급된 뉴스):
{json.dumps(explicit_texts, ensure_ascii=False, indent=2) if explicit_texts else "[]"}

[2] 단순 Event 뉴스 (해당 날짜에 발생한 사실만 담긴 뉴스):
{json.dumps(event_texts, ensure_ascii=False, indent=2) if event_texts else "[]"}

지침:
1. 위 두 종류의 뉴스를 종합적으로 분석하여 {ticker} 주가 {movement_text}의 원인을 정확히 3개 도출하세요.
2. 명시적 원인 뉴스에서 직접적으로 언급된 원인도 포함하고, 단순 event 뉴스에서 추론 가능한 원인도 포함하세요.
3. 각 원인에 대해 해당 원인이 주가 {movement_text}에 기여했을 확률(0~100%)을 부여하세요.
4. 3개 원인의 확률 합은 100%가 되도록 조정하세요.
5. 각 원인에 대해 근거가 되는 뉴스 인용과 URL을 포함하세요.
6. 원인이 3개 미만이면 "정보 부족"으로 표시하되, 가능한 원인은 모두 포함하세요.

출력 형식 (JSON):
{{
  "ticker": "{ticker}",
  "date": "{date.date()}",
  "causes": [
    {{
      "cause_number": 1,
      "description": "원인 설명 (한국어, 1-2문장)",
      "probability": 45,  // 0~100 정수
      "event_type": "earnings|order|guidance|price_target|supply_chain|macro|regulation|product|other",
      "evidence": [
        {{
          "quote": "근거 인용문",
          "source_url": "뉴스 URL",
          "source_title": "뉴스 제목",
          "is_explicit": true  // 명시적 원인 뉴스인지, event 뉴스인지
        }}
      ],
      "confidence": "High|Medium|Low"
    }},
    {{
      "cause_number": 2,
      "description": "...",
      "probability": 35,
      "event_type": "...",
      "evidence": [...],
      "confidence": "..."
    }},
    {{
      "cause_number": 3,
      "description": "...",
      "probability": 20,
      "event_type": "...",
      "evidence": [...],
      "confidence": "..."
    }}
  ],
  "summary": "3개 원인을 종합한 요약 (한국어, 2-3문장)",
  "total_confidence": "High|Medium|Low"
}}
"""

    try:
        response = client.chat.completions.create(
            model="gpt-4o",
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object"},
            temperature=0.3
        )
        
        result = json.loads(response.choices[0].message.content)
        
        # 기본값 설정 및 검증
        if "causes" not in result:
            result["causes"] = []
        
        # 확률 합이 100%가 되도록 정규화
        if result["causes"]:
            total_prob = sum(c.get("probability", 0) for c in result["causes"])
            if total_prob > 0:
                for cause in result["causes"]:
                    cause["probability"] = round(cause.get("probability", 0) * 100 / total_prob)
            else:
                # 확률이 모두 0이면 균등 분배
                prob_per_cause = 100 // len(result["causes"])
                remainder = 100 % len(result["causes"])
                for i, cause in enumerate(result["causes"]):
                    cause["probability"] = prob_per_cause + (1 if i < remainder else 0)
        
        # 최대 3개만 유지
        result["causes"] = result["causes"][:3]
        
        return result
        
    except Exception as e:
        print(f"Error analyzing causes: {e}")
        return {
            "ticker": ticker,
            "date": date.date().isoformat(),
            "causes": [],
            "summary": "원인 분석 중 오류가 발생했습니다.",
            "total_confidence": "Low"
        }

