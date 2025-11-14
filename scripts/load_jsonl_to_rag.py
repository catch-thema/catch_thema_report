#!/usr/bin/env python3
"""
JSONL 파일을 RAG에 로드하는 스크립트

사용법:
    python scripts/load_jsonl_to_rag.py data/chroma_db/asiae_0hop_news.jsonl
"""

import sys
import json
from pathlib import Path

# 프로젝트 루트를 Python 경로에 추가
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from app.services.rag_service import RAGService
from app.services.news_chunker import NewsChunker


def load_jsonl_to_rag(jsonl_path: str, collection_name: str = "news_chunks"):
    """
    JSONL 파일을 읽어서 RAG에 로드
    
    Args:
        jsonl_path: JSONL 파일 경로
        collection_name: ChromaDB 컬렉션 이름
    """
    jsonl_file = Path(jsonl_path)
    
    if not jsonl_file.exists():
        print(f"Error: 파일을 찾을 수 없습니다: {jsonl_path}")
        return
    
    print(f"JSONL 파일 로드 중: {jsonl_path}")
    
    # RAG 서비스 초기화
    rag_service = RAGService(collection_name=collection_name)
    chunker = NewsChunker(chunk_size=500, chunk_overlap=50)
    
    # JSONL 파일 읽기
    articles = []
    with open(jsonl_file, 'r', encoding='utf-8') as f:
        for line_num, line in enumerate(f, 1):
            try:
                data = json.loads(line.strip())
                
                # article 정보 추출
                article = data.get("article", {})
                if not article:
                    print(f"Warning: 라인 {line_num}에 article 정보가 없습니다.")
                    continue
                
                # stock_name은 최상위 레벨 또는 article에서 가져오기
                stock_name = data.get("stock_name") or article.get("stock_name")
                
                # article 딕셔너리 구성
                article_dict = {
                    "title": article.get("title", ""),
                    "url": article.get("url", ""),
                    "source": article.get("source", ""),
                    "snippet": article.get("snippet", ""),
                    "published_at": article.get("published_at") or data.get("published_at_kst"),
                    "stock_name": stock_name,
                }
                
                articles.append(article_dict)
                
            except json.JSONDecodeError as e:
                print(f"Warning: 라인 {line_num} JSON 파싱 오류: {e}")
                continue
    
    print(f"총 {len(articles)}개의 기사를 로드했습니다.")
    
    # 기사들을 chunk로 분할
    print("기사를 chunk로 분할 중...")
    all_chunks = chunker.chunk_multiple_articles(articles)
    
    print(f"총 {len(all_chunks)}개의 chunk가 생성되었습니다.")
    
    # RAG에 추가
    print("RAG에 chunk 추가 중...")
    added_count = rag_service.add_chunks(all_chunks, batch_size=100)
    
    print(f"\n완료! {added_count}개의 chunk가 RAG에 추가되었습니다.")
    
    # 통계 출력
    stats = rag_service.get_collection_stats()
    print(f"\n컬렉션 통계:")
    print(f"  - 컬렉션 이름: {stats['collection_name']}")
    print(f"  - 총 chunk 수: {stats['total_chunks']}")
    print(f"  - 저장 디렉토리: {stats['persist_directory']}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("사용법: python scripts/load_jsonl_to_rag.py <jsonl_file_path> [collection_name]")
        print("예시: python scripts/load_jsonl_to_rag.py data/chroma_db/asiae_0hop_news.jsonl")
        sys.exit(1)
    
    jsonl_path = sys.argv[1]
    collection_name = sys.argv[2] if len(sys.argv) > 2 else "news_chunks"
    
    load_jsonl_to_rag(jsonl_path, collection_name)

