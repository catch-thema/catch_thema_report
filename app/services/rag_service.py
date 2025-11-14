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
    
    def check_data_exists(self, stock_name: str, published_at_kst: str) -> bool:
        """
        특정 종목명과 발행일시에 대한 데이터가 ChromaDB에 존재하는지 확인
        
        Args:
            stock_name: 종목명
            published_at_kst: 발행일시 (ISO 형식 문자열, 날짜만 사용)
        
        Returns:
            데이터 존재 여부 (True/False)
        """
        try:
            # 날짜 부분만 추출 (YYYY-MM-DD)
            date_only = published_at_kst.split("T")[0] if "T" in published_at_kst else published_at_kst.split(" ")[0]
            
            # ChromaDB는 날짜 범위 검색이 제대로 작동하지 않을 수 있으므로
            # 종목명만으로 검색한 후, 메모리에서 날짜 필터링
            where = {
                "stock_name": stock_name
            }
            
            # ChromaDB에서 종목명으로 검색 (충분히 많은 결과 가져오기)
            results = self.collection.query(
                query_texts=[stock_name],
                n_results=100,  # 충분히 많은 결과 가져오기
                where=where
            )
            
            if not results["ids"] or len(results["ids"][0]) == 0:
                return False
            
            # 메타데이터에서 날짜 필터링
            metadatas = results.get("metadatas", [])
            if not metadatas or len(metadatas) == 0:
                return False
            
            # 각 chunk의 published_at이 해당 날짜인지 확인
            for metadata in metadatas[0]:
                if "published_at" in metadata:
                    published_at_str = metadata["published_at"]
                    # 날짜 부분만 비교 (YYYY-MM-DD)
                    if isinstance(published_at_str, str):
                        chunk_date = published_at_str.split("T")[0] if "T" in published_at_str else published_at_str.split(" ")[0]
                        if chunk_date == date_only:
                            return True
            
            return False
            
        except Exception as e:
            print(f"Error checking data existence: {e}")
            import traceback
            traceback.print_exc()
            return False
    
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
    
    def add_chunks(self, chunks: List[Dict[str, Any]], batch_size: int = 100) -> int:
        """
        chunk들을 ChromaDB에 추가
        
        Args:
            chunks: chunk 리스트 (각 chunk는 "content"와 "metadata"를 포함해야 함)
            batch_size: 배치 크기 (한 번에 추가할 chunk 수)
        
        Returns:
            추가된 chunk 수
        """
        if not chunks:
            return 0
        
        total_added = 0
        
        # 배치 단위로 처리
        for i in range(0, len(chunks), batch_size):
            batch = chunks[i:i + batch_size]
            
            # ChromaDB에 추가할 데이터 준비
            ids = []
            documents = []
            metadatas = []
            seen_ids = set()  # 배치 내 중복 체크용
            
            for idx, chunk in enumerate(batch):
                # ID 생성 (article_url, stock_name, chunk_index 조합으로 고유성 보장)
                article_url = chunk.get("metadata", {}).get("url", "") or chunk.get("article_url", "")
                chunk_index = chunk.get("chunk_index", idx)
                stock_name = chunk.get("stock_name", "") or chunk.get("metadata", {}).get("stock_name", "") or "unknown"
                global_idx = i + idx  # 전체 인덱스로 고유성 보장
                
                # 같은 URL이 여러 종목에 나타날 수 있으므로 stock_name 포함
                # 또한 전체 인덱스를 포함하여 완전한 고유성 보장
                if article_url:
                    # URL에 특수문자가 많으므로 안전하게 처리
                    chunk_id = f"{article_url}_{stock_name}_{chunk_index}_{global_idx}"
                else:
                    chunk_id = f"chunk_{global_idx}_{stock_name}_{chunk_index}"
                
                # 배치 내 중복 체크 (혹시 모를 경우를 대비)
                original_id = chunk_id
                counter = 0
                while chunk_id in seen_ids:
                    counter += 1
                    chunk_id = f"{original_id}_dup{counter}"
                
                seen_ids.add(chunk_id)
                ids.append(chunk_id)
                documents.append(chunk.get("content", ""))
                
                # 메타데이터 준비 (ChromaDB는 문자열만 허용)
                metadata = {}
                if "metadata" in chunk:
                    metadata.update(chunk["metadata"])
                
                # 최상위 레벨의 메타데이터도 추가
                for key in ["article_title", "article_url", "article_source", "published_at", "published_at_kst", "stock_name"]:
                    if key in chunk and chunk[key] is not None:
                        metadata[key] = str(chunk[key])
                
                # ChromaDB 메타데이터 필터링을 위해 필요한 필드들
                if "stock_name" in chunk:
                    metadata["stock_name"] = str(chunk["stock_name"])
                if "published_at" in chunk and chunk["published_at"]:
                    metadata["published_at"] = str(chunk["published_at"])
                
                metadatas.append(metadata)
            
            # ChromaDB에 추가
            try:
                self.collection.add(
                    ids=ids,
                    documents=documents,
                    metadatas=metadatas
                )
                total_added += len(batch)
                print(f"Added {len(batch)} chunks (total: {total_added}/{len(chunks)})")
            except Exception as e:
                print(f"Error adding batch {i//batch_size + 1}: {e}")
                # 개별적으로 재시도
                for j, chunk in enumerate(batch):
                    try:
                        self.collection.add(
                            ids=[ids[j]],
                            documents=[documents[j]],
                            metadatas=[metadatas[j]]
                        )
                        total_added += 1
                    except Exception as e2:
                        print(f"Error adding chunk {i + j}: {e2}")
        
        return total_added

