from __future__ import annotations

from typing import List


class StockMovementKeywords:
    """주식 상승/하락 관련 키워드 사전"""
    
    UP_KEYWORDS = [
        # 직접적 상승 표현
        "상승", "급등", "급등세", "상승세", "뛰었다", "올랐다", "오르다",
        "상승률", "상승폭", "강세", "강세세", "상승 모멘텀",
        
        # 원인 키워드
        "실적", "실적 호조", "실적 개선", "실적 상승", "실적 증가",
        "수주", "대형 수주", "수주 물량", "신규 수주",
        "목표가", "목표가 상향", "목표가 인상", "투자의견 상향",
        "공급", "공급 부족", "공급 과소", "수급 불균형",
        "긍정", "긍정적", "호재", "호재성", "긍정적 전망",
        "증가", "증가세", "증가율", "성장", "성장세",
        "기대", "기대감", "기대 효과", "기대주",
        "상승 요인", "상승 동력", "상승 모멘텀",
        
        # 이벤트 키워드
        "실적 발표", "실적 공시", "실적 발표일",
        "신제품", "신규 사업", "신규 계약",
        "인수합병", "M&A", "합병",
        "배당", "배당금", "배당 인상",
        "주가 상승", "주가 급등", "주가 상승세"
    ]
    
    DOWN_KEYWORDS = [
        # 직접적 하락 표현
        "하락", "급락", "급락세", "하락세", "떨어졌다", "내렸다", "내리다",
        "하락률", "하락폭", "약세", "약세세", "하락 모멘텀",
        
        # 원인 키워드
        "실적 부진", "실적 악화", "실적 하락", "실적 감소",
        "손실", "적자", "적자 전환", "손실 확대",
        "목표가 하향", "목표가 인하", "투자의견 하향",
        "공급 과다", "공급 과잉", "공급 증가",
        "부정", "부정적", "악재", "악재성", "부정적 전망",
        "감소", "감소세", "감소율", "축소", "축소세",
        "우려", "우려감", "우려 요인", "리스크",
        "하락 요인", "하락 압력", "하락 모멘텀",
        
        # 이벤트 키워드
        "실적 부진", "실적 악화 공시",
        "리콜", "제품 결함", "품질 문제",
        "규제", "규제 강화", "규제 리스크",
        "배당 삭감", "배당 중단",
        "주가 하락", "주가 급락", "주가 하락세"
    ]
    
    @classmethod
    def get_keywords(cls, movement_type: str) -> List[str]:
        """상승/하락 타입에 따른 키워드 반환"""
        if movement_type == "up":
            return cls.UP_KEYWORDS
        elif movement_type == "down":
            return cls.DOWN_KEYWORDS
        else:
            return cls.UP_KEYWORDS + cls.DOWN_KEYWORDS
    
    @classmethod
    def expand_query(cls, base_query: str, movement_type: str) -> str:
        """쿼리에 키워드 사전 추가"""
        keywords = cls.get_keywords(movement_type)
        # 상위 10개 키워드만 추가 (너무 많으면 노이즈)
        top_keywords = keywords[:10]
        expanded = f"{base_query} {' '.join(top_keywords)}"
        return expanded

