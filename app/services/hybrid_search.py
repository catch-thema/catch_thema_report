from __future__ import annotations

from app.services.rag_service import RAGService
from app.services.bm25_service import BM25Service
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
        k: int = 50
    ) -> List[Dict[str, Any]]:
        """
        하이브리드 검색: Dense + BM25 + 태그 필터
        
        Args:
            query: 검색 쿼리
            ticker: 종목명 필터
            start_date: 시작 날짜
            end_date: 종료 날짜
            tags: 추가 메타데이터 필터
            k: 반환할 결과 수
            
        Returns:
            검색 결과 리스트 (final_score 포함)
        """
        # 1. Dense 검색 (ChromaDB)
        dense_results = self.rag_service.search(
            query=query,
            stock_name=ticker,
            start_date=start_date,
            end_date=end_date,
            n_results=k * 2,  # 더 많이 가져와서 재랭킹
            filter_metadata=tags
        )
        
        # 2. BM25 검색
        bm25_results = self.bm25_service.search(query, top_k=k * 2)
        
        # 3. 점수 정규화 및 결합
        combined = self._combine_results(
            dense_results, bm25_results, query, tags
        )
        
        # 4. 상위 k개 반환
        return sorted(combined, key=lambda x: x.get("final_score", 0.0), reverse=True)[:k]
    
    def _combine_results(
        self,
        dense_results: List[Dict],
        bm25_results: List[Dict],
        query: str,
        tags: Optional[Dict]
    ) -> List[Dict]:
        """
        결과 결합 및 점수 계산
        
        Args:
            dense_results: 벡터 검색 결과
            bm25_results: BM25 검색 결과
            query: 검색 쿼리
            tags: 태그 필터
            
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
            
            # 점수 정규화
            # Dense: distance를 score로 변환 (distance가 작을수록 좋음)
            dense_distance = dense.get("distance", 1.0)
            dense_score = max(0.0, 1.0 - dense_distance) if dense_distance else 0.0
            
            # BM25: score 정규화 (0~1 범위로)
            bm25_score_raw = bm25.get("score", 0.0)
            # BM25 점수는 보통 0~10 범위이므로 정규화
            bm25_score = min(1.0, bm25_score_raw / 10.0) if bm25_score_raw > 0 else 0.0
            
            # 태그 부스트
            tag_boost = self._calculate_tag_boost(dense.get("metadata", {}), tags)
            
            # 최종 점수 (가중 평균)
            final_score = (
                0.55 * dense_score +
                0.35 * bm25_score +
                0.10 * tag_boost
            )
            
            # 결과 구성
            result = {
                "content": dense.get("content", ""),
                "metadata": dense.get("metadata", {}),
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

