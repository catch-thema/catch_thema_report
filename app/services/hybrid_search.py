from __future__ import annotations

from app.services.rag_service import RAGService
from app.services.bm25_service import BM25Service
from app.services.keyword_dict import StockMovementKeywords
from typing import List, Dict, Any, Optional
from datetime import datetime


class HybridSearchService:
    """하이브리드 검색 서비스: Dense (벡터) + BM25 (키워드) + 메타데이터 필터"""
    
    def __init__(self, rag_service: RAGService, bm25_service: BM25Service):
        self.rag_service = rag_service
        self.bm25_service = bm25_service
        
    def search(
        self,
        query: str,
        ticker: Optional[str] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        tags: Optional[Dict[str, Any]] = None,
        k: int = 50,
        movement_type: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        하이브리드 검색: Dense + BM25 + 태그 필터
        
        Args:
            query: 검색 쿼리
            ticker: 종목명 필터 (필수)
            start_date: 시작 날짜
            end_date: 종료 날짜
            tags: 추가 메타데이터 필터
            k: 반환할 결과 수
            movement_type: 상승/하락 타입 ("up" 또는 "down") - 키워드 확장용
            
        Returns:
            검색 결과 리스트 (final_score 포함)
        """
        # 종목명 필수 체크
        if not ticker:
            raise ValueError("종목명(ticker)은 필수입니다.")
        
        # 1. Dense 검색 (ChromaDB) - 종목명 필터 적용
        dense_results = self.rag_service.search(
            query=query,
            stock_name=ticker,  # 종목명 필터 적용
            start_date=start_date,
            end_date=end_date,
            n_results=k * 2,  # 더 많이 가져와서 재랭킹
            filter_metadata=tags
        )
        
        # 종목명이 없는 결과 제거 (안전장치)
        dense_results = [
            r for r in dense_results 
            if r.get("metadata", {}).get("stock_name") and 
               ticker in r.get("metadata", {}).get("stock_name", "")
        ]
        
        # 2. BM25 검색 - 키워드 확장 + 종목명 필터
        bm25_query = query
        if movement_type:
            # 상승/하락 키워드 사전으로 쿼리 확장
            bm25_query = StockMovementKeywords.expand_query(query, movement_type)
        
        bm25_results = self.bm25_service.search(
            query=bm25_query,
            top_k=k * 2,
            stock_name=ticker  # 종목명 필터 적용
        )
        
        # 3. 점수 정규화 및 결합
        combined = self._combine_results(
            dense_results, bm25_results, query, tags, ticker
        )
        
        # 4. 최종 필터링: 종목명이 반드시 있어야 함
        filtered_combined = [
            r for r in combined
            if r.get("metadata", {}).get("stock_name") and
               ticker in r.get("metadata", {}).get("stock_name", "")
        ]
        
        # 5. 상위 k개 반환
        return sorted(
            filtered_combined, 
            key=lambda x: x.get("final_score", 0.0), 
            reverse=True
        )[:k]
    
    def _combine_results(
        self,
        dense_results: List[Dict],
        bm25_results: List[Dict],
        query: str,
        tags: Optional[Dict],
        ticker: Optional[str] = None
    ) -> List[Dict]:
        """
        결과 결합 및 점수 계산
        
        Args:
            dense_results: 벡터 검색 결과
            bm25_results: BM25 검색 결과
            query: 검색 쿼리
            tags: 태그 필터
            ticker: 종목명 (필터링용)
            
        Returns:
            결합된 결과 리스트
        """
        # doc_id 기준으로 매핑
        dense_map = {}
        for r in dense_results:
            doc_id = r.get("metadata", {}).get("article_url") or r.get("metadata", {}).get("doc_id")
            if doc_id:
                dense_map[doc_id] = r
        
        bm25_map = {r["doc_id"]: r for r in bm25_results}
        
        all_doc_ids = set(dense_map.keys()) | set(bm25_map.keys())
        
        combined = []
        for doc_id in all_doc_ids:
            dense = dense_map.get(doc_id, {})
            bm25 = bm25_map.get(doc_id, {})
            
            # 종목명 재확인 (안전장치)
            metadata = dense.get("metadata", {})
            if ticker and metadata.get("stock_name"):
                if ticker not in metadata.get("stock_name", ""):
                    continue  # 종목명 불일치 시 제외
            
            # 점수 정규화
            # Dense: distance를 score로 변환 (distance가 작을수록 좋음)
            dense_distance = dense.get("distance", 1.0)
            dense_score = max(0.0, 1.0 - dense_distance) if dense_distance else 0.0
            
            # BM25: score 정규화 (0~1 범위로)
            bm25_score_raw = bm25.get("score", 0.0)
            # BM25 점수는 보통 0~10 범위이므로 정규화
            bm25_score = min(1.0, bm25_score_raw / 10.0) if bm25_score_raw > 0 else 0.0
            
            # 태그 부스트
            tag_boost = self._calculate_tag_boost(metadata, tags)
            
            # 최종 점수 (가중 평균)
            final_score = (
                0.55 * dense_score +
                0.35 * bm25_score +
                0.10 * tag_boost
            )
            
            # 결과 구성
            result = {
                "content": dense.get("content", ""),
                "metadata": metadata,
                "distance": dense.get("distance"),
                "dense_score": dense_score,
                "bm25_score": bm25_score,
                "tag_boost": tag_boost,
                "final_score": final_score,
                "doc_id": doc_id
            }
            
            combined.append(result)
        
        return combined
    
    def _calculate_tag_boost(self, metadata: Dict, tags: Optional[Dict]) -> float:
        """
        태그 일치도 계산
        
        Args:
            metadata: chunk 메타데이터
            tags: 태그 필터
        
        Returns:
            부스트 점수 (0.0 ~ 1.0)
        """
        if not tags:
            return 0.0
        
        boost = 0.0
        
        # ticker 일치
        if tags.get("ticker") and metadata.get("stock_name") == tags["ticker"]:
            boost += 1.0
        elif tags.get("ticker") and tags["ticker"] in str(metadata.get("stock_name", "")):
            boost += 0.5
        
        # sector 일치
        if tags.get("sector") and metadata.get("sector") == tags["sector"]:
            boost += 0.3
        
        # event_type 일치
        if tags.get("event_type") and metadata.get("event_type") == tags["event_type"]:
            boost += 0.5
        
        # direction 일치
        if tags.get("direction") and metadata.get("direction") == tags["direction"]:
            boost += 0.3
        
        return min(boost, 1.0)

