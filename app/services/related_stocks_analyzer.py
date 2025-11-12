from __future__ import annotations

from openai import OpenAI
from app.config import settings
from typing import List, Dict, Any
import json


client = OpenAI(api_key=settings.OPENAI_API_KEY)


def analyze_related_stocks(
    stock_name: str,
    movement_type: str,  # "up" or "down"
    causes: List[Dict[str, Any]]
) -> Dict[str, Any]:
    """
    주식의 상승/하락이 영향을 줄 수 있는 종목 3개 이하를 선정하고 이유를 분석합니다.
    
    Args:
        stock_name: 종목명
        movement_type: "up" 또는 "down"
        causes: 기존 원인 분석 결과의 causes 리스트
        
    Returns:
        {
            "related_stocks": [
                {
                    "stock_name": "종목명",
                    "reason": "영향을 받는 이유",
                    "impact_type": "positive|negative|neutral"
                }
            ]
        }
    """
    # 원인 요약 생성
    causes_summary = "\n".join([
        f"{i+1}. {cause.get('description', '')} (확률: {cause.get('probability', 0)}%)"
        for i, cause in enumerate(causes[:3])
    ])
    
    movement_text = "상승" if movement_type == "up" else "하락"
    
    prompt = f"""역할: 금융 애널리스트

목표: {stock_name}이 {movement_text}했을 때, 이 {movement_text}이 영향을 줄 수 있는 다른 종목 3개 이하를 선정하고 그 이유를 분석하세요.

입력 정보:
- 종목명: {stock_name}
- {movement_text} 원인:
{causes_summary}

지침:
1. {stock_name}의 {movement_text} 원인을 분석하여, 이 {movement_text}이 직접적으로 영향을 줄 수 있는 종목만 선정하세요.
2. 영향 관계는 다음을 고려하세요:
   - 공급망 관계 (상위/하위 공급업체)
   - 동일 섹터/업종 (경쟁사 또는 동종업계)
   - 협력 관계 (파트너사, 합작사)
   - 대체재/보완재 관계
   - 직접적인 비즈니스 연관성
3. 최대 3개 이하의 종목만 선정하세요.
4. 각 종목에 대해 구체적인 이유를 명시하세요.
5. 영향의 방향(긍정적/부정적/중립적)을 판단하세요.

출력 형식 (JSON):
{{
  "related_stocks": [
    {{
      "stock_name": "종목명",
      "reason": "영향을 받는 구체적인 이유 (한국어, 2-3문장)",
      "impact_type": "positive|negative|neutral"
    }}
  ]
}}

주의:
- JSON 형식으로만 출력하세요.
- 종목명은 정확한 회사명을 사용하세요.
- 최대 3개 이하만 선정하세요.
- 추측이나 불확실한 관계는 제외하세요.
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
        if "related_stocks" not in result:
            result["related_stocks"] = []
        
        # 최대 3개만 유지
        result["related_stocks"] = result["related_stocks"][:3]
        
        return result
        
    except Exception as e:
        print(f"Error analyzing related stocks: {e}")
        return {
            "related_stocks": []
        }

