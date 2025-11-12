from __future__ import annotations

from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional
from pathlib import Path

import chromadb
from chromadb.config import Settings
from chromadb.utils import embedding_functions
from openai import OpenAI

from app.config import settings
from app.services.news_chunker import NewsChunker


class RAGService:
    """RAG (Retrieval-Augmented Generation) 서비스"""
    
    def __init__(
        self,
        collection_name: str = "news_chunks",
        persist_directory: Optional[str] = None,
        embedding_model: str = "text-embedding-3-small"
    ):
        """
        Args:
            collection_name: ChromaDB 컬렉션 이름
            persist_directory: 벡터 DB 저장 디렉토리 (None이면 메모리)
            embedding_model: OpenAI 임베딩 모델명
        """
        self.collection_name = collection_name
        self.persist_directory = persist_directory or str(Path(__file__).parent.parent.parent / "data" / "chroma_db")
        
        # OpenAI 임베딩 함수 설정
        self.openai_client = OpenAI(api_key=settings.OPENAI_API_KEY)
        self.embedding_model = embedding_model
        
        # ChromaDB 클라이언트 초기화
        self.client = chromadb.PersistentClient(
            path=self.persist_directory,
            settings=Settings(anonymized_telemetry=False)
        )
        
        # OpenAI 임베딩 함수
        self.embedding_function = embedding_functions.OpenAIEmbeddingFunction(
            api_key=settings.OPENAI_API_KEY,
            model_name=embedding_model
        )
        
        # 컬렉션 가져오기 또는 생성
        try:
            self.collection = self.client.get_collection(
                name=collection_name,
                embedding_function=self.embedding_function
            )
        except Exception:
            self.collection = self.client.create_collection(
                name=collection_name,
                embedding_function=self.embedding_function,
                metadata={"hnsw:space": "cosine"}
            )
        
        self.chunker = NewsChunker(chunk_size=500, chunk_overlap=50)
    
    def search(
        self,
        query: str,
        stock_name: Optional[str] = None,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        n_results: int = 5,
        filter_metadata: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """
        RAG 검색 수행
        
        Args:
            query: 검색 쿼리
            stock_name: 종목명 필터 (선택)
            start_date: 시작 날짜 필터 (선택)
            end_date: 종료 날짜 필터 (선택)
            n_results: 반환할 결과 수
            filter_metadata: 추가 메타데이터 필터
        
        Returns:
            검색 결과 chunk 리스트
        """
        # 메타데이터 필터 구성
        where = {}
        if filter_metadata:
            where.update(filter_metadata)
        
        if stock_name:
            where["stock_name"] = stock_name
        
        if start_date:
            where["published_at"] = {"$gte": start_date.isoformat()}
        
        if end_date:
            if "published_at" in where:
                where["published_at"]["$lte"] = end_date.isoformat()
            else:
                where["published_at"] = {"$lte": end_date.isoformat()}
        
        # ChromaDB 검색
        try:
            results = self.collection.query(
                query_texts=[query],
                n_results=n_results,
                where=where if where else None
            )
        except Exception as e:
            print(f"Search error: {e}")
            # 필터가 너무 엄격하면 필터 없이 재시도
            results = self.collection.query(
                query_texts=[query],
                n_results=n_results
            )
        
        # 결과 포맷팅
        formatted_results = []
        if results["ids"] and len(results["ids"][0]) > 0:
            for i in range(len(results["ids"][0])):
                result = {
                    "content": results["documents"][0][i],
                    "metadata": results["metadatas"][0][i],
                    "distance": results["distances"][0][i] if "distances" in results else None,
                }
                formatted_results.append(result)
        
        return formatted_results
    
    def search_by_stock_and_date(
        self,
        stock_name: str,
        target_date: datetime,
        n_results: int = 10
    ) -> List[Dict[str, Any]]:
        """
        특정 종목과 날짜에 대한 뉴스 검색
        
        Args:
            stock_name: 종목명
            target_date: 목표 날짜
            n_results: 반환할 결과 수
        
        Returns:
            검색 결과 chunk 리스트
        """
        # 날짜 범위: 하루 전 ~ 해당 날짜
        start_date = target_date - timedelta(days=1)
        end_date = target_date
        
        query = f"{stock_name} 주가 상승 하락 원인 이유"
        
        return self.search(
            query=query,
            stock_name=stock_name,
            start_date=start_date,
            end_date=end_date,
            n_results=n_results
        )
    
    def get_collection_stats(self) -> Dict[str, Any]:
        """컬렉션 통계 정보"""
        count = self.collection.count()
        return {
            "collection_name": self.collection_name,
            "total_chunks": count,
            "persist_directory": self.persist_directory
        }
    
    def get_all_chunks(self, limit: Optional[int] = None) -> List[Dict[str, Any]]:
        """
        모든 chunk 조회 (BM25 인덱스 구축용)
        
        Args:
            limit: 최대 조회 개수 (None이면 전체)
            
        Returns:
            chunk 리스트
        """
        try:
            # ChromaDB에서 모든 데이터 가져오기
            results = self.collection.get(
                limit=limit
            )
            
            chunks = []
            if results and results.get("ids"):
                for i in range(len(results["ids"])):
                    chunk = {
                        "id": results["ids"][i],
                        "content": results["documents"][i] if results.get("documents") else "",
                        "metadata": results["metadatas"][i] if results.get("metadatas") else {}
                    }
                    chunks.append(chunk)
            
            return chunks
        except Exception as e:
            print(f"Error getting all chunks: {e}")
            return []

