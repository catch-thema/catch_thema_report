from __future__ import annotations

from rank_bm25 import BM25Okapi
from typing import List, Dict, Any, Optional
import re


class BM25Service:
    """BM25 기반 키워드 검색 서비스"""
    
    def __init__(self):
        self.bm25_index: Optional[BM25Okapi] = None
        self.doc_ids: List[str] = []
        self.corpus: List[List[str]] = []
        self.chunk_metadata: List[Dict[str, Any]] = []  # 메타데이터 저장 (종목명 필터링용)
        
    def build_index(self, chunks: List[Dict[str, Any]]):
        """
        ChromaDB chunk들로부터 BM25 인덱스 구축
        
        Args:
            chunks: chunk 리스트 (각 chunk는 "content"와 "id" 또는 "metadata"를 포함)
        """
        self.corpus = []
        self.doc_ids = []
        self.chunk_metadata = []  # 초기화
        
        for chunk in chunks:
            content = chunk.get("content", "")
            if not content:
                continue
            
            # 토크나이징
            tokenized = self._tokenize(content)
            if not tokenized:
                continue
            
            self.corpus.append(tokenized)
            
            # doc_id 추출
            doc_id = chunk.get("id") or chunk.get("metadata", {}).get("doc_id")
            if not doc_id:
                # metadata에서 article_url 기반으로 생성
                url = chunk.get("metadata", {}).get("article_url", "")
                chunk_idx = chunk.get("metadata", {}).get("chunk_index", 0)
                doc_id = f"{url}_{chunk_idx}" if url else f"chunk_{len(self.doc_ids)}"
            
            self.doc_ids.append(doc_id)
            # 메타데이터 저장 (종목명 필터링용)
            self.chunk_metadata.append(chunk.get("metadata", {}))
        
        if self.corpus:
            self.bm25_index = BM25Okapi(self.corpus)
    
    def search(
        self, 
        query: str, 
        top_k: int = 50,
        stock_name: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        BM25 검색 수행 (종목명 필터 지원)
        
        Args:
            query: 검색 쿼리
            top_k: 반환할 상위 k개 결과
            stock_name: 종목명 필터 (None이면 필터링 안 함)
            
        Returns:
            검색 결과 리스트 (doc_id, score 포함)
        """
        if not self.bm25_index or not self.corpus:
            return []
        
        tokenized_query = self._tokenize(query)
        if not tokenized_query:
            return []
        
        scores = self.bm25_index.get_scores(tokenized_query)
        
        # 종목명 필터링 적용
        filtered_results = []
        for i, score in enumerate(scores):
            if score <= 0:
                continue
            
            # 종목명 필터 체크
            if stock_name:
                metadata = self.chunk_metadata[i] if i < len(self.chunk_metadata) else {}
                chunk_stock_name = metadata.get("stock_name", "")
                
                # 종목명이 정확히 일치하거나 포함되어야 함
                if not chunk_stock_name or stock_name not in chunk_stock_name:
                    continue  # 종목명이 없거나 일치하지 않으면 제외
            
            filtered_results.append({
                "doc_id": self.doc_ids[i],
                "score": float(score),
                "index": i
            })
        
        # 점수 순으로 정렬하고 상위 k개 반환
        filtered_results.sort(key=lambda x: x["score"], reverse=True)
        
        return [
            {
                "doc_id": r["doc_id"],
                "score": r["score"]
            }
            for r in filtered_results[:top_k]
        ]
    
    def _tokenize(self, text: str) -> List[str]:
        """
        한국어 토크나이징 (간단 버전)
        
        Args:
            text: 토크나이징할 텍스트
            
        Returns:
            토큰 리스트
        """
        if not text:
            return []
        
        # 소문자 변환
        text_lower = text.lower()
        
        # 단어 추출 (한글, 영문, 숫자)
        words = re.findall(r'\b\w+\b', text_lower)
        
        # 빈 문자열 제거
        return [w for w in words if w.strip()]

