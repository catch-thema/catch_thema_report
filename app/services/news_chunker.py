from __future__ import annotations

from datetime import datetime
from typing import List, Dict, Any, Optional
import re


class NewsChunker:
    """뉴스 텍스트를 chunk로 분할하는 클래스"""
    
    def __init__(
        self,
        chunk_size: int = 500,
        chunk_overlap: int = 50,
        min_chunk_size: int = 100
    ):
        """
        Args:
            chunk_size: 각 chunk의 최대 문자 수
            chunk_overlap: chunk 간 겹치는 문자 수
            min_chunk_size: 최소 chunk 크기 (이보다 작으면 이전 chunk에 병합)
        """
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.min_chunk_size = min_chunk_size
    
    def _split_text_by_sentences(self, text: str) -> List[str]:
        """텍스트를 문장 단위로 분할"""
        # 한국어 문장 종결 부호로 분할
        sentences = re.split(r'[.!?。！？]\s+', text)
        # 빈 문장 제거
        return [s.strip() for s in sentences if s.strip()]
    
    def chunk_news_article(
        self,
        article: Dict[str, Any],
        content: str
    ) -> List[Dict[str, Any]]:
        """
        뉴스 기사를 chunk로 분할
        
        Args:
            article: 뉴스 기사 메타데이터 (title, url, published_at 등)
            content: 기사 본문 텍스트
        
        Returns:
            chunk 리스트 (각 chunk에 날짜 정보 포함)
        """
        chunks = []
        
        # 제목과 본문 결합
        full_text = f"{article.get('title', '')}\n\n{content}"
        
        # 문장 단위로 분할
        sentences = self._split_text_by_sentences(full_text)
        
        if not sentences:
            # 문장 분할 실패 시 단순 분할
            return self._chunk_by_size(article, full_text)
        
        current_chunk = []
        current_length = 0
        
        for sentence in sentences:
            sentence_length = len(sentence)
            
            # 현재 chunk에 추가했을 때 크기 초과 여부 확인
            if current_length + sentence_length > self.chunk_size and current_chunk:
                # 현재 chunk 저장
                chunk_text = " ".join(current_chunk)
                chunks.append(self._create_chunk_dict(article, chunk_text, len(chunks)))
                
                # overlap을 위해 마지막 몇 문장 유지
                overlap_sentences = []
                overlap_length = 0
                for s in reversed(current_chunk):
                    if overlap_length + len(s) <= self.chunk_overlap:
                        overlap_sentences.insert(0, s)
                        overlap_length += len(s)
                    else:
                        break
                
                current_chunk = overlap_sentences
                current_length = overlap_length
            
            current_chunk.append(sentence)
            current_length += sentence_length + 1  # 공백 포함
        
        # 마지막 chunk 처리
        if current_chunk:
            chunk_text = " ".join(current_chunk)
            # 최소 크기 미만이면 이전 chunk에 병합
            if len(chunk_text) < self.min_chunk_size and chunks:
                # 이전 chunk에 병합
                prev_chunk = chunks[-1]
                prev_chunk["content"] += " " + chunk_text
                prev_chunk["chunk_index"] = len(chunks) - 1
            else:
                chunks.append(self._create_chunk_dict(article, chunk_text, len(chunks)))
        
        return chunks
    
    def _chunk_by_size(
        self,
        article: Dict[str, Any],
        text: str
    ) -> List[Dict[str, Any]]:
        """크기 기반 단순 분할 (fallback)"""
        chunks = []
        start = 0
        
        while start < len(text):
            end = start + self.chunk_size
            chunk_text = text[start:end]
            
            # 다음 chunk와의 overlap을 위해 끝부분 조정
            if end < len(text):
                # 문장 중간에서 끊기지 않도록 조정
                last_period = chunk_text.rfind('.')
                last_exclamation = chunk_text.rfind('!')
                last_question = chunk_text.rfind('?')
                last_break = max(last_period, last_exclamation, last_question)
                
                if last_break > self.chunk_size - 100:  # 너무 앞에서 끊기지 않도록
                    chunk_text = chunk_text[:last_break + 1]
                    end = start + len(chunk_text)
            
            chunks.append(self._create_chunk_dict(article, chunk_text, len(chunks)))
            
            # overlap을 고려한 다음 시작 위치
            start = end - self.chunk_overlap
        
        return chunks
    
    def _create_chunk_dict(
        self,
        article: Dict[str, Any],
        content: str,
        chunk_index: int
    ) -> Dict[str, Any]:
        """chunk 딕셔너리 생성 (날짜 정보 포함)"""
        # published_at 파싱
        published_at = article.get("published_at")
        if isinstance(published_at, str):
            try:
                published_at = datetime.fromisoformat(published_at.replace("Z", "+00:00"))
            except Exception:
                published_at = None
        
        return {
            "content": content.strip(),
            "chunk_index": chunk_index,
            "article_title": article.get("title", ""),
            "article_url": article.get("url", ""),
            "article_source": article.get("source", ""),
            "published_at": published_at.isoformat() if published_at else None,
            "published_at_kst": published_at.isoformat() if published_at else None,
            "stock_name": article.get("stock_name"),
            "metadata": {
                "url": article.get("url", ""),
                "source": article.get("source", ""),
                "title": article.get("title", ""),
                "chunk_index": chunk_index,
                "total_chunks": None,  # 나중에 설정 가능
            }
        }
    
    def chunk_multiple_articles(
        self,
        articles: List[Dict[str, Any]],
        get_content_func: Optional[callable] = None
    ) -> List[Dict[str, Any]]:
        """
        여러 기사를 chunk로 분할
        
        Args:
            articles: 기사 리스트
            get_content_func: 기사 본문을 가져오는 함수 (url을 받아서 텍스트 반환)
        
        Returns:
            모든 chunk 리스트
        """
        all_chunks = []
        
        for article in articles:
            # 본문 가져오기
            if get_content_func:
                try:
                    content = get_content_func(article.get("url", ""))
                except Exception:
                    content = article.get("snippet", "") or article.get("content", "")
            else:
                content = article.get("content", "") or article.get("snippet", "")
            
            chunks = self.chunk_news_article(article, content)
            
            # total_chunks 설정
            for chunk in chunks:
                chunk["metadata"]["total_chunks"] = len(chunks)
            
            all_chunks.extend(chunks)
        
        return all_chunks

